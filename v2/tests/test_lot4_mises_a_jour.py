# -*- coding: utf-8 -*-
"""Lot 4 : métadonnées signées, protection contre les retours arrière, pack versionné vérifié, vérification
hebdomadaire en arrière-plan. Sans Kodi (un petit serveur local joue GitHub) :
    python3 -I v2/tests/test_lot4_mises_a_jour.py"""
import base64
import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kodi_factice import SANDBOX, SOURCE, d, xbmc   # noqa: E402
import cles_test as T   # noqa: E402
from dp import constantes as C, mises_a_jour as M, verification as V   # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(SOURCE), 'generateur'))
import generer as G   # noqa: E402
VP = G.VERSION_PACK   # version de l'interface fabriquée par le générateur

JOUR = M.date('2026-12-02')
PACKS = os.path.join(os.path.dirname(SOURCE), 'packs')


class Faux(BaseHTTPRequestHandler):
    reponses, demandes = {}, []

    def log_message(self, *a):
        pass

    def do_GET(self):
        Faux.demandes.append(self.path)
        r = self.reponses.get(self.path)
        if r is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Length', str(len(r)))
        self.end_headers()
        self.wfile.write(r)


def entree(formule, octets, version='2.0.0', script_min='2.0.0'):
    return {'version': version, 'fichier': 'af3-%s-%s.zip' % (formule, version), 'sha256': hashlib.sha256(octets).hexdigest(),
            'taille': len(octets), 'script_min': script_min}


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.serveur = HTTPServer(('127.0.0.1', 0), Faux)
        threading.Thread(target=cls.serveur.serve_forever, daemon=True).start()
        # Ce que la 2.0.1 publie : l'interface unique sous la clé « full », les packs 2.0.0 gardés pour les scripts 2.0.0.
        cls.packs = {f: open(os.path.join(PACKS, 'af3-%s-2.0.0.zip' % f), 'rb').read() for f in ('allegee', 'standard')}
        cls.packs['full'] = G.fabriquer('unique')
        cls.full_200 = open(os.path.join(PACKS, 'af3-full-2.0.0.zip'), 'rb').read()

    @classmethod
    def tearDownClass(cls):
        cls.serveur.shutdown()
        cls.serveur.server_close()

    def setUp(self):
        self.vrais = {'PACKS_URL': C.PACKS_URL, 'CLES_PUBLIQUES': C.CLES_PUBLIQUES, 'NUMERO_MIN': C.NUMERO_MIN,
                      'CONFIANCE': M.CONFIANCE, 'VERIFICATION': V.VERIFICATION, 'MARQUEUR_PACK': C.MARQUEUR_PACK,
                      'aujourd_hui': M.aujourd_hui, 'installe': d.installe, 'rpc': d.rpc}
        C.PACKS_URL = 'http://127.0.0.1:%d/' % self.serveur.server_address[1]
        C.CLES_PUBLIQUES = T.CLES
        C.NUMERO_MIN = 0   # mécanismes testés à partir du n° 1 ; le plancher de la 2.0.1 l'est à part
        dossier = tempfile.mkdtemp(dir=SANDBOX)
        M.CONFIANCE, V.VERIFICATION = os.path.join(dossier, 'confiance.json'), os.path.join(dossier, 'verification.json')
        C.MARQUEUR_PACK = os.path.join(dossier, 'marqueur.json')
        M.aujourd_hui = lambda: JOUR
        Faux.reponses, Faux.demandes = {}, []
        xbmc.commandes[:] = []

    def tearDown(self):
        v = self.vrais
        C.PACKS_URL, C.CLES_PUBLIQUES, C.NUMERO_MIN, C.MARQUEUR_PACK = (v['PACKS_URL'], v['CLES_PUBLIQUES'], v['NUMERO_MIN'],
                                                                       v['MARQUEUR_PACK'])
        M.CONFIANCE, M.aujourd_hui, V.VERIFICATION = v['CONFIANCE'], v['aujourd_hui'], v['VERIFICATION']
        d.installe, d.rpc = v['installe'], v['rpc']

    def publier(self, numero=1, packs=None, noms=('test-principale',), **valeurs):
        """Publie sur le faux GitHub : packs (formule -> octets) et métadonnées signées."""
        packs = self.packs if packs is None else packs
        valeurs.setdefault('script', {'version': '2.0.1'})
        entrees = {}
        for formule, octets in packs.items():
            defaut = {'version': '2.0.1', 'script_min': '2.0.1'} if formule == 'full' else {}
            e = entree(formule, octets, **dict(defaut, **valeurs.pop('version_' + formule, {})))
            Faux.reponses['/' + e['fichier']] = octets
            entrees[formule] = e
        fichier = T.signer(T.charge(numero=numero, packs=entrees, **valeurs), noms)
        Faux.reponses['/derniere.json'] = fichier
        return fichier


class Metadonnees(Base):
    def test_acceptee_et_retenue(self):
        contenu = M.accepter(self.publier(numero=3))
        self.assertEqual(contenu['numero'], 3)
        etat = M.lire_confiance()
        self.assertEqual(etat['numero'], 3)
        self.assertFalse(os.path.exists(M.CONFIANCE + '.tmp'))

    def test_retour_arriere_refuse(self):
        M.accepter(self.publier(numero=5))
        with self.assertRaises(M.Refus) as e:
            M.accepter(self.publier(numero=4))
        self.assertIn('plus ancienne', str(e.exception))
        self.assertEqual(M.lire_confiance()['numero'], 5)

    def test_meme_numero_meme_contenu_reessai_possible(self):
        fichier = self.publier(numero=5)
        M.accepter(fichier)
        self.assertEqual(M.accepter(fichier)['numero'], 5)

    def test_meme_numero_autre_contenu_refuse(self):
        M.accepter(self.publier(numero=5))
        with self.assertRaises(M.Refus) as e:
            M.accepter(self.publier(numero=5, emis='2026-11-30'))
        self.assertIn('contenu différent', str(e.exception))

    def test_publication_d_avant_le_script_encore_en_cache(self):
        """Script 2.0.1 (NUMERO_MIN 3) arrivé avant le derniere.json n° 3 (cache de GitHub) : refus explicite, rien
        de retenu ; le n° 3 est accepté dès qu'il est servi."""
        C.NUMERO_MIN = 3
        with self.assertRaises(M.Refus) as e:
            M.accepter(self.publier(numero=2))
        self.assertIn('pas encore à jour', str(e.exception))
        self.assertEqual(M.lire_confiance()['numero'], 0)
        self.assertEqual(M.accepter(self.publier(numero=3))['numero'], 3)

    def test_numero_minimal_du_script_meme_sur_appareil_neuf(self):
        C.NUMERO_MIN = 10
        with self.assertRaises(M.Refus):
            M.accepter(self.publier(numero=9))
        self.assertEqual(M.lire_confiance()['numero'], 0)
        self.assertEqual(M.accepter(self.publier(numero=10))['numero'], 10)
        C.NUMERO_MIN = 0

    def test_expirees_refusees_sans_rien_retenir(self):
        with self.assertRaises(M.Refus) as e:
            M.accepter(self.publier(numero=2, emis='2025-11-01', expire='2026-12-01'))
        self.assertIn("Kodi reste utilisable", str(e.exception))
        self.assertEqual(M.lire_confiance()['numero'], 0)

    def test_pack_demandant_un_script_non_publie_refuse(self):
        with self.assertRaises(M.Refus) as e:
            M.accepter(self.publier(version_full={'script_min': '9.0.0'}))
        self.assertIn("pas publié", str(e.exception))
        self.assertEqual(M.lire_confiance()['numero'], 0)

    def test_signature_invalide_ou_cle_de_test_hors_liste(self):
        C.CLES_PUBLIQUES = {}
        with self.assertRaises(M.Refus):
            M.accepter(self.publier())
        C.CLES_PUBLIQUES = T.CLES
        with self.assertRaises(M.Refus):
            M.accepter(self.publier(noms=('test-inconnue',)))

    def test_contenu_mal_forme_refuse_meme_signe(self):
        bon = entree('standard', self.packs['standard'])
        cas = {
            'numéro nul': {'numero': 0},
            'numéro en texte': {'numero': '3'},
            'dates inversées': {'emis': '2026-12-01', 'expire': '2026-11-01'},
            'validité trop longue': {'emis': '2026-12-01', 'expire': '2028-12-01'},
            'date illisible': {'emis': '01/12/2026'},
            'sans pack': {'packs': {}},
            'formule inconnue': {'packs': {'extra': bon}},
            'nom de fichier inattendu': {'packs': {'standard': dict(bon, fichier='../../x.zip')}},
            'nom sans version': {'packs': {'standard': dict(bon, fichier='af3-standard.zip')}},
            'empreinte invalide': {'packs': {'standard': dict(bon, sha256='0' * 63)}},
            'taille démesurée': {'packs': {'standard': dict(bon, taille=C.PACK_MAX_TELECHARGE + 1)}},
            'taille en texte': {'packs': {'standard': dict(bon, taille='12')}},
            'version illisible': {'packs': {'standard': dict(bon, version='2.0', fichier='af3-standard-2.0.zip')}},
            'blocage mal formé': {'bloques': [{'id': 'x', 'versions': '3.6.2', 'jusqu_au': '2027-01-01'}]},
            'révocations mal formées': {'cles_revoquees': 'test-principale'},
            'script illisible': {'script': {'version': 'dev'}},
        }
        for nom, valeurs in cas.items():
            with self.subTest(cas=nom):
                with self.assertRaises(M.Refus):
                    M.accepter(T.signer(T.charge(**dict({'packs': {'standard': bon}}, **valeurs))))
        self.assertEqual(M.lire_confiance()['numero'], 0)

    def test_revocation_porte_sur_la_cle_pas_sur_son_nom(self):
        """Clé principale volée et révoquée ; sa remplaçante reprend le même nom : elle est acceptée, l'ancienne non."""
        M.accepter(self.publier(numero=1, noms=('test-secours',), cles_revoquees=['test-principale']))
        remplacante = dict(T.CLES, **{'test-principale': ('principale', T.PUBLIQUES_HEX['test-inconnue'])})
        charge = base64.b64decode(json.loads(self.publier(numero=2))['charge'])
        fichier = T.signer(charge, ('test-inconnue',), ('test-principale',))
        self.assertEqual(M.accepter(fichier, cles=remplacante)['numero'], 2)
        with self.assertRaises(M.Refus):   # l'ancienne clé, même sous son nom d'origine
            M.accepter(self.publier(numero=3))

    def test_numero_invraisemblable_refuse(self):
        M.accepter(self.publier(numero=5))
        with self.assertRaises(M.Refus) as e:
            M.accepter(self.publier(numero=5 + M.SAUT_MAX + 1))
        self.assertIn('invraisemblable', str(e.exception))
        self.assertEqual(M.accepter(self.publier(numero=5 + M.SAUT_MAX))['numero'], 5 + M.SAUT_MAX)
        with self.assertRaises(M.Refus):   # plus de 4300 chiffres : illisible, refusé sans planter
            M.accepter(T.signer(T.charge().replace(b'"numero":1', b'"numero":' + b'9' * 5000)))

    def test_recuperation_apres_plusieurs_sauts_malveillants(self):
        """Clé principale volée : plusieurs sauts de 1 000 acceptés un à un ; la clé de secours repasse au-dessus en
        une fois, révoque la principale, et les appareils suivent de nouveau les publications légitimes."""
        M.accepter(self.publier(numero=5))
        for n in (1005, 2005, 3005):
            M.accepter(self.publier(numero=n))
        with self.assertRaises(M.Refus):
            M.accepter(self.publier(numero=10 ** 6))                    # la principale seule : plafonnée
        M.accepter(self.publier(numero=10 ** 6, noms=('test-secours',), cles_revoquees=['test-principale']))
        self.assertEqual(M.lire_confiance()['numero'], 10 ** 6)
        with self.assertRaises(M.Refus):
            M.accepter(self.publier(numero=10 ** 6 + 1))                # la principale volée est révoquée
        self.assertEqual(M.accepter(self.publier(numero=10 ** 6 + 1, noms=('test-secours',)))['numero'], 10 ** 6 + 1)

    def test_principale_ne_peut_pas_revoquer_la_secours_et_revocation_durable(self):
        M.accepter(self.publier(numero=1, cles_revoquees=['test-secours']))          # ignorée
        self.assertEqual(M.accepter(self.publier(numero=2, noms=('test-secours',)))['numero'], 2)
        M.accepter(self.publier(numero=3, noms=('test-secours',), cles_revoquees=['test-principale']))
        M.accepter(self.publier(numero=4, noms=('test-secours',)))                    # publication sans révocation
        self.assertEqual(M.lire_confiance()['revoquees'], [T.PUBLIQUES_HEX['test-principale']])
        with self.assertRaises(M.Refus):
            M.accepter(self.publier(numero=5))

    def test_revocation_par_la_cle_de_secours_seulement(self):
        # Signée par la principale : la révocation (ici de la secours) est ignorée.
        M.accepter(self.publier(numero=1, cles_revoquees=['test-secours']))
        self.assertEqual(M.lire_confiance()['revoquees'], [])
        # Signée par la secours : la principale est révoquée, durablement.
        M.accepter(self.publier(numero=2, noms=('test-secours',), cles_revoquees=['test-principale', 'test-secours']))
        self.assertEqual(M.lire_confiance()['revoquees'], [T.PUBLIQUES_HEX['test-principale']])
        with self.assertRaises(M.Refus):
            M.accepter(self.publier(numero=3))
        self.assertEqual(M.accepter(self.publier(numero=3, noms=('test-secours',)))['numero'], 3)

    def test_stockage_plein_refus_propre(self):
        from unittest import mock
        fichier = self.publier()
        with mock.patch.object(os, 'replace', mock.Mock(side_effect=OSError(28, 'No space left on device'))):   # écriture impossible
            with self.assertRaises(M.Refus) as e:
                M.accepter(fichier)
        self.assertIn('stockage plein', str(e.exception))

    def test_etat_illisible_traite_comme_appareil_neuf(self):
        with open(M.CONFIANCE, 'w') as sortie:
            sortie.write('{coupé')
        self.assertEqual(M.lire_confiance()['numero'], 0)


class Pack(Base):
    """Pack de l'interface tel que le générateur le fabrique (version VP), publié avec le script de même version."""
    def publier(self, **valeurs):
        valeurs.setdefault('script', {'version': VP})
        valeurs['version_full'] = dict({'version': VP, 'script_min': VP}, **valeurs.get('version_full', {}))
        return super().publier(**valeurs)

    def test_parcours_complet(self):
        self.publier(numero=2)
        archive, pack, contenu = M.obtenir_pack(VP)
        self.assertEqual(pack['fichier'], 'af3-full-%s.zip' % VP)
        self.assertIsNone(d.verifier_pack(archive, 'unique', VP, VP))
        self.assertEqual(Faux.demandes, ['/derniere.json', '/af3-full-%s.zip' % VP])

    def test_archive_modifiee_refusee(self):
        self.publier()
        Faux.reponses['/af3-full-%s.zip' % VP] = self.packs['standard']
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack(VP)
        self.assertIn('ne correspond pas', str(e.exception))

    def test_archive_incomplete_refusee(self):
        self.publier()
        Faux.reponses['/af3-full-%s.zip' % VP] = self.packs['full'][:-100]
        with self.assertRaises(M.Refus):
            M.obtenir_pack(VP)

    def test_archive_absente(self):
        self.publier()
        del Faux.reponses['/af3-full-%s.zip' % VP]
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack(VP)
        self.assertIn('404', str(e.exception))

    def test_pack_full_2_0_0_signe_refuse_par_la_version_unique(self):
        """Signé et à la bonne empreinte, mais le manifeste interne dit Full (2.0.0) : jamais posé comme interface
        unique (anciennes métadonnées, ou publication fautive)."""
        self.publier(packs={'full': self.full_200}, version_full={'version': '2.0.0', 'script_min': '2.0.0'})
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack(VP)
        self.assertIn('autre formule', str(e.exception))

    def test_pack_signe_mais_version_differente_du_manifeste(self):
        self.publier(version_full={'version': '9.0.0'})
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack(VP)
        self.assertIn('version du pack', str(e.exception))

    def test_pack_demandant_un_script_plus_recent(self):
        self.publier(version_full={'script_min': '9.0.0'}, script={'version': '9.0.0'})
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack(VP)
        self.assertIn("d'abord la mise à jour de DaRk-PrOphEt", str(e.exception))
        self.assertEqual(Faux.demandes, ['/derniere.json'])   # le pack n'est même pas téléchargé

    def test_dependance_bloquee_puis_debloquee_a_la_date_de_fin(self):
        d.installe = lambda a: a == C.SKIN
        d.rpc = lambda m, p=None: {'addon': {'version': '3.6.2'}}
        self.publier(bloques=[{'id': C.SKIN, 'versions': ['3.6.2'], 'jusqu_au': '2026-12-20', 'raison': 'menus vides'}])
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack(VP)
        self.assertIn('Arctic Fuse 3 3.6.2 pose problème', str(e.exception))
        M.aujourd_hui = lambda: M.date('2026-12-21')
        self.assertIsNotNone(M.obtenir_pack(VP))

    def test_blocage_jamais_plus_de_120_jours(self):
        d.installe = lambda a: a == C.SKIN
        d.rpc = lambda m, p=None: {'addon': {'version': '3.6.2'}}
        self.publier(bloques=[{'id': C.SKIN, 'versions': ['3.6.2'], 'jusqu_au': '2027-11-30'}])
        M.aujourd_hui = lambda: M.date('2027-04-01')   # émis le 01/12/2026 + 121 jours
        self.assertIsNotNone(M.obtenir_pack(VP))

    def test_reseau_coupe(self):
        C.PACKS_URL = 'http://127.0.0.1:9/'   # port fermé
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack(VP)
        self.assertIn('Vérifie la connexion', str(e.exception))


class Disponible(Base):
    def marqueur(self, version, formule='unique'):
        with open(C.MARQUEUR_PACK, 'w') as sortie:
            json.dump({'formule': formule, 'version_pack': version}, sortie)

    def test_nouvelle_version_signalee_sans_reseau(self):
        M.accepter(self.publier(version_full={'version': '2.0.2'}))
        self.marqueur('2.0.1')
        Faux.demandes[:] = []
        self.assertEqual(M.disponible(d.UNIQUE), ('2.0.2', '2.0.1'))
        self.assertEqual(Faux.demandes, [])
        self.marqueur('2.0.2')
        self.assertIsNone(M.disponible(d.UNIQUE))
        self.assertIsNone(M.disponible(None))

    def test_passage_a_la_version_unique_signale_aux_trois_formules(self):
        M.accepter(self.publier())
        for ancienne in ('allegee', 'standard', 'full'):
            self.marqueur('2.0.0', ancienne)
            self.assertEqual(M.disponible(d.FORMULES[ancienne]), ('2.0.1', '2.0.1'), ancienne)

    def test_metadonnees_d_avant_le_plancher_ignorees(self):
        """Confiance gardée par la 2.0.0 (n° 2) : rien n'est proposé d'après elle par la 2.0.1 (NUMERO_MIN 3)."""
        M.accepter(self.publier(numero=2))
        self.marqueur('2.0.0', 'standard')
        self.assertIsNotNone(M.disponible(d.FORMULES['standard']))
        C.NUMERO_MIN = 3
        self.assertIsNone(M.disponible(d.FORMULES['standard']))

    def test_version_derniere_connue_distincte_de_l_installee(self):
        M.accepter(self.publier(numero=4))
        self.marqueur('2.0.1')
        self.assertIsNone(M.disponible(d.UNIQUE))
        self.assertEqual(M.lire_confiance()['numero'], 4)

    def test_script_trop_ancien_sans_question(self):
        """Interface annoncée qui demande un script plus récent : un message, aucune question, aucun téléchargement."""
        from dp import installation as I
        M.accepter(self.publier(version_full={'version': '2.0.2', 'script_min': '2.0.2'}, script={'version': '2.0.2'}))
        self.marqueur('2.0.1')
        messages, appels = [], []
        vrais = (I.formules.retenue, I.version_script, I.installer, I.kodi.dialog)
        I.formules.retenue = lambda: d.UNIQUE
        I.version_script = lambda: '2.0.1'
        I.installer = lambda **a: appels.append(a)
        I.kodi.dialog = lambda: types.SimpleNamespace(ok=lambda titre, texte: messages.append(texte),
                                                      yesno=lambda *a: self.fail('question posée'))
        try:
            Faux.demandes[:] = []
            I.mettre_a_jour()
        finally:
            I.formules.retenue, I.version_script, I.installer, I.kodi.dialog = vrais
        self.assertEqual(appels, [])
        self.assertEqual(Faux.demandes, [])
        self.assertIn('2.0.2 minimum, tu as la 2.0.1', messages[0])


class Fonds(Base):
    IMAGE = b'\xff\xd8 fond de test \xff\xd9'

    def publier_fond(self, octets_publies=None):
        Faux.reponses['/fonds/fond-essai.jpg'] = octets_publies or self.IMAGE
        return self.publier(fonds={'fond-essai.jpg': {'sha256': hashlib.sha256(self.IMAGE).hexdigest(), 'taille': len(self.IMAGE)}})

    def test_fond_verifie_contre_les_metadonnees(self):
        from dp import interface as I
        vrai, C.NOS_DONNEES = C.NOS_DONNEES, tempfile.mkdtemp(dir=SANDBOX)
        try:
            M.accepter(self.publier_fond())
            chemin = I.telecharger_fond('fond-essai.jpg')
            with open(chemin, 'rb') as source:
                self.assertEqual(source.read(), self.IMAGE)
            os.remove(chemin)
            M.accepter(self.publier_fond(b'\xff\xd8 image remplacee \xff\xd9'))   # fichier changé sur le serveur
            self.assertIsNone(I.telecharger_fond('fond-essai.jpg'))
            self.assertIsNone(I.telecharger_fond('pas-publie.jpg'))
            self.assertFalse(os.path.exists(chemin))
        finally:
            C.NOS_DONNEES = vrai

    def test_liste_des_fonds_mal_formee_refusee(self):
        for fonds in ({'../x.jpg': {'sha256': '0' * 64, 'taille': 3}}, {'a.jpg': {'sha256': 'z', 'taille': 3}},
                      {'a.jpg': {'sha256': '0' * 64, 'taille': 10 ** 9}}, ['a.jpg']):
            with self.assertRaises(M.Refus):
                M.accepter(self.publier(fonds=fonds))


class Ouverture(Base):
    def test_ecritures_simultanees_du_meme_fichier(self):
        """Vérification lancée à l'ouverture et installation choisie aussitôt : deux écritures en même temps."""
        cible = os.path.join(C.NOS_DONNEES, 'simultane.json')
        erreurs = []

        def ecrire(n):
            try:
                for i in range(200):
                    V.ecrire_json(cible, {'n': n, 'i': i})
            except OSError as e:
                erreurs.append(e)
        fils = [threading.Thread(target=ecrire, args=(n,)) for n in range(2)]
        for f in fils:
            f.start()
        for f in fils:
            f.join()
        self.assertEqual(erreurs, [])
        with open(cible) as source:
            self.assertEqual(json.load(source)['i'], 199)
        self.assertEqual([f for f in os.listdir(C.NOS_DONNEES) if f.endswith('.tmp')], [])

    def test_aucun_fichier_provisoire_laisse(self):
        """Écriture qui échoue (stockage plein) : provisoire retiré ; reste d'un arrêt brutal ancien : retiré."""
        from unittest import mock
        cible = os.path.join(C.NOS_DONNEES, 'provisoires.json')
        reste = cible + '.99-1.tmp'
        os.makedirs(C.NOS_DONNEES, exist_ok=True)
        with open(reste, 'w') as f:
            f.write('{')
        os.utime(reste, (time.time() - 7200, time.time() - 7200))
        with mock.patch.object(os, 'replace', mock.Mock(side_effect=OSError(28, 'No space left on device'))):
            with self.assertRaises(OSError):
                V.ecrire_json(cible, {'a': 1})
        self.assertEqual([f for f in os.listdir(C.NOS_DONNEES) if f.startswith('provisoires')], [])

    def test_menu_sans_attente_verification_en_parallele(self):
        """L'assistant ne fait aucune requête : il demande à Kodi de lancer la vérification à part, au plus 1×/heure."""
        Faux.demandes[:] = []
        self.assertTrue(M.lancer_a_l_ouverture(d.FORMULES['standard']))
        self.assertEqual(xbmc.commandes, ['RunScript(script.dark-prophet2,maj_ouverture)'])
        self.assertEqual(Faux.demandes, [])
        V.ecrire_json(V.VERIFICATION, {'tentative': int(time.time()) - 60})
        xbmc.commandes[:] = []
        self.assertFalse(M.lancer_a_l_ouverture(d.FORMULES['standard']))
        self.assertFalse(M.lancer_a_l_ouverture(None))
        self.assertEqual(xbmc.commandes, [])

    def test_lancee_a_l_ouverture_ne_touche_pas_a_l_alarme(self):
        self.publier()
        M.occupe, vrai = (lambda assistant_compte=True: assistant_compte), M.occupe   # l'assistant est ouvert
        try:
            M.verifier_en_arriere_plan(0, '2.0.0', d.FORMULES['standard'], ouverture=True)
        finally:
            M.occupe = vrai
        self.assertEqual(M.lire_confiance()['numero'], 1)
        self.assertEqual(xbmc.commandes, [])


class ArrierePlan(Base):
    MAINTENANT = 1_800_000_000

    def test_due(self):
        s = self.MAINTENANT
        self.assertTrue(V.due({}, s, '2.0.0'))                                   # jamais vérifié
        etat = {'version_script': '2.0.0', 'reussie': s - 3 * 86400, 'tentative': s - 3 * 86400}
        self.assertFalse(V.due(etat, s, '2.0.0'))                                # vérifié il y a 3 jours
        self.assertTrue(V.due(dict(etat, reussie=s - 8 * 86400, tentative=s - 8 * 86400), s, '2.0.0'))
        self.assertFalse(V.due(dict(etat, reussie=s - 9 * 86400, tentative=s - 3600), s, '2.0.0'))   # échec récent
        self.assertTrue(V.due(dict(etat, reussie=s - 9 * 86400, tentative=s - 2 * 86400), s, '2.0.0'))
        self.assertTrue(V.due(etat, s, '2.0.1'))                                 # script mis à jour par Kodi
        self.assertFalse(V.due(dict(etat, tentative=s - 60), s, '2.0.1'))        # … mais pas deux fois par heure
        self.assertTrue(V.due(dict(etat, reussie=s + 86400), s, '2.0.0'))        # horloge revenue en arrière

    def test_programmer_pose_une_alarme_de_dix_minutes(self):
        xbmc.getInfoLabel = lambda libelle: '2.0.0'
        V.programmer(d.FORMULES['allegee'])
        self.assertEqual(xbmc.commandes, ['AlarmClock(dark-prophet2-maj,RunScript(script.dark-prophet2,maj_auto,0),10,silent)'])
        xbmc.commandes[:] = []
        V.programmer(None)                     # rien d'installé : rien
        recente = time.time() - 3600
        V.ecrire_json(V.VERIFICATION, {'version_script': '2.0.0', 'reussie': recente, 'tentative': recente})
        V.programmer(d.FORMULES['allegee'])    # vérifié il y a une heure : alarme à l'échéance (7 jours - 1 h)
        self.assertEqual(xbmc.commandes, ['AlarmClock(dark-prophet2-maj,RunScript(script.dark-prophet2,maj_auto,0),%d,silent)'
                                          % (7 * 24 * 60 - 60)])

    def test_attente_avant_echeance(self):
        m, v = self.MAINTENANT, '2.0.0'
        self.assertEqual(V.attente({}, m, v), 0)
        self.assertEqual(V.attente({'version_script': v, 'reussie': m - 86400, 'tentative': m - 86400}, m, v), 6 * 86400)
        # échec il y a une heure, dernière réussite il y a 10 jours : due un jour après l'échec
        self.assertEqual(V.attente({'version_script': v, 'reussie': m - 10 * 86400, 'tentative': m - 3600}, m, v), 23 * 3600)
        # échec récent mais réussite il y a 2 jours : due à la semaine
        self.assertEqual(V.attente({'version_script': v, 'reussie': m - 2 * 86400, 'tentative': m - 3600}, m, v), 5 * 86400)

    def lancer(self, reports=0, version='2.0.1', occupe=False, formule='unique'):
        vrai = M.occupe
        M.occupe = lambda assistant_compte=True: occupe
        notifications = []
        sys.modules['xbmcgui'].Dialog = lambda: types.SimpleNamespace(notification=lambda *a: notifications.append(a[1]))
        try:
            M.verifier_en_arriere_plan(reports, version, d.FORMULES[formule])
        finally:
            M.occupe = vrai
        return notifications

    def test_stockage_plein_ni_exception_ni_requete(self):
        self.publier()
        V.VERIFICATION = os.path.join(SANDBOX, 'pas-de-dossier', 'fichier-bloquant')
        os.makedirs(os.path.dirname(os.path.dirname(V.VERIFICATION)), exist_ok=True)
        open(os.path.dirname(V.VERIFICATION), 'w').close()   # un fichier à la place du dossier : écriture impossible
        try:
            self.assertEqual(self.lancer(), [])
        finally:
            os.remove(os.path.dirname(V.VERIFICATION))
        self.assertEqual(Faux.demandes, [])

    def test_reportee_pendant_une_lecture_quatre_fois_au_plus(self):
        self.publier()
        self.lancer(occupe=True)
        self.assertEqual(xbmc.commandes, ['AlarmClock(dark-prophet2-maj,RunScript(script.dark-prophet2,maj_auto,1),30,silent)'])
        xbmc.commandes[:] = []
        self.lancer(reports=M.REPORTS_MAX, occupe=True)   # 4 reports : on réessaie le lendemain
        self.assertEqual(xbmc.commandes, ['AlarmClock(dark-prophet2-maj,RunScript(script.dark-prophet2,maj_auto,0),1440,silent)'])
        self.assertEqual(Faux.demandes, [])        # aucune requête réseau pendant une lecture

    def marqueur(self, version, formule='unique'):
        with open(C.MARQUEUR_PACK, 'w') as sortie:
            json.dump({'formule': formule, 'version_pack': version}, sortie)

    def test_notification_une_seule_fois_sans_rien_telecharger(self):
        self.publier(version_full={'version': '2.0.2'})
        self.marqueur('2.0.1')
        self.assertEqual(self.lancer(), ["Nouvelle interface 2.0.2 disponible : ouvre DaRk-PrOphEt pour l'installer"])
        self.assertIn('AlarmClock(dark-prophet2-maj,RunScript(script.dark-prophet2,maj_auto,0),10080,silent)', xbmc.commandes)
        self.assertEqual(Faux.demandes, ['/derniere.json'])
        self.assertEqual(self.lancer(), [])        # pas de répétition
        etat = V.lire_verification()
        self.assertEqual(etat['version_script'], '2.0.1')
        self.assertGreaterEqual(etat['reussie'], etat['tentative'])

    def test_passage_a_la_version_unique_propose_une_seule_fois_hors_lecture(self):
        self.publier()
        for ancienne in ('allegee', 'standard', 'full'):
            with self.subTest(ancienne=ancienne):
                V.ecrire_json(V.VERIFICATION, {})
                self.marqueur('2.0.0', ancienne)
                Faux.demandes[:] = []
                self.assertEqual(self.lancer(formule=ancienne, occupe=True), [])   # pendant une lecture : rien
                self.assertEqual(Faux.demandes, [])
                self.assertEqual(self.lancer(formule=ancienne),
                                 ['Version unique 2.0.1 disponible : ouvre DaRk-PrOphEt pour y passer quand tu veux'])
                self.assertEqual(self.lancer(formule=ancienne), [])            # une seule fois
        self.assertEqual(Faux.demandes[-1], '/derniere.json')   # rien d'autre n'est téléchargé

    def test_ordre_script_puis_interface(self):
        self.publier(version_full={'version': '2.0.2', 'script_min': '2.0.2'}, script={'version': '2.0.2'})
        self.marqueur('2.0.1')
        self.assertEqual(self.lancer(), ["Nouvelle interface 2.0.2 : Kodi doit d'abord mettre DaRk-PrOphEt à jour"])
        self.assertEqual(self.lancer(), [])
        # Kodi a mis le script à jour : la même interface est maintenant proposée, une fois.
        self.assertEqual(self.lancer(version='2.0.2'), ["Nouvelle interface 2.0.2 disponible : ouvre DaRk-PrOphEt pour l'installer"])
        self.assertEqual(self.lancer(version='2.0.2'), [])

    def test_panne_reseau_une_seule_tentative_notee(self):
        C.PACKS_URL = 'http://127.0.0.1:9/'
        self.assertEqual(self.lancer(), [])
        etat = V.lire_verification()
        self.assertIn('tentative', etat)
        self.assertNotIn('reussie', etat)
        self.assertEqual(etat['resultat'], 'reseau')
        # une seule tentative, la suivante dans un jour (pas de boucle)
        self.assertEqual(xbmc.commandes, ['AlarmClock(dark-prophet2-maj,RunScript(script.dark-prophet2,maj_auto,0),1440,silent)'])
        self.assertFalse(V.due(etat, etat['tentative'] + 3600, '2.0.1'))

    def test_resultat_verification_remplace_apres_retablissement(self):
        self.assertEqual(self.lancer(), [])
        self.assertEqual(V.lire_verification()['resultat'], 'http')
        self.publier()
        self.lancer()
        self.assertEqual(V.lire_verification()['resultat'], 'ok')

    def test_signature_invalide_rien_n_est_propose(self):
        self.publier(version_full={'version': '2.0.2'}, noms=('test-inconnue',))
        self.marqueur('2.0.1')
        self.assertEqual(self.lancer(), [])
        self.assertIsNone(M.disponible(d.UNIQUE))
        self.assertEqual(V.lire_verification()['resultat'], 'signature')


class ClesDeProduction(unittest.TestCase):
    def test_aucune_cle_de_test_dans_le_script(self):
        publiques = {hexa for _, hexa in C.CLES_PUBLIQUES.values()}
        self.assertFalse(publiques & set(T.PUBLIQUES_HEX.values()))
        self.assertFalse(any(i.startswith('test') for i in C.CLES_PUBLIQUES))


if __name__ == '__main__':
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
