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

JOUR = M.date('2026-12-02')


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
        cls.packs = {f: G.fabriquer(f) for f in ('allegee', 'standard', 'full')}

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
        entrees = {}
        for formule, octets in packs.items():
            e = entree(formule, octets, **valeurs.pop('version_' + formule, {}))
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
            M.accepter(self.publier(version_standard={'script_min': '9.0.0'}))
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
        os.makedirs(M.CONFIANCE + '.tmp')   # écriture impossible
        with self.assertRaises(M.Refus) as e:
            M.accepter(self.publier())
        self.assertIn('stockage plein', str(e.exception))

    def test_etat_illisible_traite_comme_appareil_neuf(self):
        with open(M.CONFIANCE, 'w') as sortie:
            sortie.write('{coupé')
        self.assertEqual(M.lire_confiance()['numero'], 0)


class Pack(Base):
    def test_parcours_complet(self):
        self.publier(numero=2)
        archive, pack, contenu = M.obtenir_pack('allegee', '2.0.0')
        self.assertEqual(pack['fichier'], 'af3-allegee-2.0.0.zip')
        self.assertIsNone(d.verifier_pack(archive, 'allegee', '2.0.0', '2.0.0'))
        self.assertEqual(Faux.demandes, ['/derniere.json', '/af3-allegee-2.0.0.zip'])

    def test_archive_modifiee_refusee(self):
        self.publier()
        Faux.reponses['/af3-standard-2.0.0.zip'] = self.packs['full']
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack('standard', '2.0.0')
        self.assertIn('ne correspond pas', str(e.exception))

    def test_archive_incomplete_refusee(self):
        self.publier()
        Faux.reponses['/af3-standard-2.0.0.zip'] = self.packs['standard'][:-100]
        with self.assertRaises(M.Refus):
            M.obtenir_pack('standard', '2.0.0')

    def test_archive_absente(self):
        self.publier()
        del Faux.reponses['/af3-standard-2.0.0.zip']
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack('standard', '2.0.0')
        self.assertIn('404', str(e.exception))

    def test_pack_signe_mais_d_une_autre_formule(self):
        """Signé et à la bonne empreinte, mais le manifeste interne dit Full : refusé pour la Standard."""
        self.publier(packs={'standard': self.packs['full']})
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack('standard', '2.0.0')
        self.assertIn('autre formule', str(e.exception))

    def test_pack_signe_mais_version_differente_du_manifeste(self):
        self.publier(packs={'standard': self.packs['standard']}, version_standard={'version': '2.0.1'})
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack('standard', '2.0.0')
        self.assertIn('version du pack', str(e.exception))

    def test_pack_demandant_un_script_plus_recent(self):
        self.publier(version_standard={'script_min': '2.0.1'}, script={'version': '2.0.1'})
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack('standard', '2.0.0')
        self.assertIn("d'abord la mise à jour de DaRk-PrOphEt", str(e.exception))
        self.assertEqual(Faux.demandes, ['/derniere.json'])   # le pack n'est même pas téléchargé

    def test_dependance_bloquee_puis_debloquee_a_la_date_de_fin(self):
        d.installe = lambda a: a == C.SKIN
        d.rpc = lambda m, p=None: {'addon': {'version': '3.6.2'}}
        self.publier(bloques=[{'id': C.SKIN, 'versions': ['3.6.2'], 'jusqu_au': '2026-12-20', 'raison': 'menus vides'}])
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack('standard', '2.0.0')
        self.assertIn('Arctic Fuse 3 3.6.2 pose problème', str(e.exception))
        M.aujourd_hui = lambda: M.date('2026-12-21')
        self.assertIsNotNone(M.obtenir_pack('standard', '2.0.0'))

    def test_blocage_jamais_plus_de_120_jours(self):
        d.installe = lambda a: a == C.SKIN
        d.rpc = lambda m, p=None: {'addon': {'version': '3.6.2'}}
        self.publier(bloques=[{'id': C.SKIN, 'versions': ['3.6.2'], 'jusqu_au': '2027-11-30'}])
        M.aujourd_hui = lambda: M.date('2027-04-01')   # émis le 01/12/2026 + 121 jours
        self.assertIsNotNone(M.obtenir_pack('standard', '2.0.0'))

    def test_reseau_coupe(self):
        C.PACKS_URL = 'http://127.0.0.1:9/'   # port fermé
        with self.assertRaises(M.Refus) as e:
            M.obtenir_pack('standard', '2.0.0')
        self.assertIn('Vérifie la connexion', str(e.exception))


class Disponible(Base):
    def marqueur(self, version):
        with open(C.MARQUEUR_PACK, 'w') as sortie:
            json.dump({'formule': 'standard', 'version_pack': version}, sortie)

    def test_nouvelle_version_signalee_sans_reseau(self):
        M.accepter(self.publier(version_standard={'version': '2.0.1'}, packs={'standard': self.packs['standard']}))
        self.marqueur('2.0.0')
        Faux.demandes[:] = []
        self.assertEqual(M.disponible(d.FORMULES['standard']), ('2.0.1', '2.0.0'))
        self.assertEqual(Faux.demandes, [])
        self.marqueur('2.0.1')
        self.assertIsNone(M.disponible(d.FORMULES['standard']))
        self.assertIsNone(M.disponible(d.FORMULES['allegee']))   # rien publié pour elle ici
        self.assertIsNone(M.disponible(None))

    def test_version_derniere_connue_distincte_de_l_installee(self):
        M.accepter(self.publier(numero=4))
        self.marqueur('2.0.0')
        self.assertIsNone(M.disponible(d.FORMULES['full']))
        self.assertEqual(M.lire_confiance()['numero'], 4)


    def test_script_trop_ancien_sans_question(self):
        """Interface annoncée qui demande un script plus récent : un message, aucune question, aucun téléchargement."""
        from dp import installation as I
        M.accepter(self.publier(version_standard={'version': '2.0.1', 'script_min': '2.0.1'}, packs={'standard': self.packs['standard']}, script={'version': '2.0.1'}))
        self.marqueur('2.0.0')
        messages, appels = [], []
        vrais = (I.formules.retenue, I.version_script, I.installer, I.kodi.dialog)
        I.formules.retenue = lambda: d.FORMULES['standard']
        I.version_script = lambda: '2.0.0'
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
        self.assertIn('2.0.1 minimum, tu as la 2.0.0', messages[0])


class Ouverture(Base):
    def test_duree_bornee_et_indicateur(self):
        """Serveur qui ne répond pas : l'assistant n'attend pas plus que la limite, l'indicateur est fermé."""
        lent = threading.Event()
        vrai = M._verifier_a_l_ouverture
        M._verifier_a_l_ouverture = lambda *a: lent.wait(5)
        try:
            debut = time.time()
            M.verifier_a_l_ouverture(d.FORMULES['standard'], '2.0.0', limite=0.3)
            self.assertLess(time.time() - debut, 2)
        finally:
            M._verifier_a_l_ouverture = vrai
            lent.set()
        self.assertEqual(xbmc.commandes, ['ActivateWindow(busydialognocancel)', 'Dialog.Close(busydialognocancel)'])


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
        V.programmer(d.FORMULES['allegee'])    # vérifié il y a une heure : rien
        self.assertEqual(xbmc.commandes, [])

    def lancer(self, reports=0, version='2.0.0', occupe=False):
        vrai = M.occupe
        M.occupe = lambda: occupe
        notifications = []
        sys.modules['xbmcgui'].Dialog = lambda: types.SimpleNamespace(notification=lambda *a: notifications.append(a[1]))
        try:
            M.verifier_en_arriere_plan(reports, version, d.FORMULES['standard'])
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
        self.lancer(reports=M.REPORTS_MAX, occupe=True)
        self.assertEqual(xbmc.commandes, [])
        self.assertEqual(Faux.demandes, [])        # aucune requête réseau pendant une lecture

    def test_notification_une_seule_fois_sans_rien_telecharger(self):
        self.publier(version_standard={'version': '2.0.1'}, packs={'standard': self.packs['standard']})
        with open(C.MARQUEUR_PACK, 'w') as sortie:
            json.dump({'version_pack': '2.0.0'}, sortie)
        self.assertEqual(self.lancer(), ["Nouvelle interface 2.0.1 disponible : ouvre DaRk-PrOphEt pour l'installer"])
        self.assertEqual(Faux.demandes, ['/derniere.json'])
        self.assertEqual(self.lancer(), [])        # pas de répétition
        etat = V.lire_verification()
        self.assertEqual(etat['version_script'], '2.0.0')
        self.assertGreaterEqual(etat['reussie'], etat['tentative'])

    def test_ordre_script_puis_interface(self):
        self.publier(version_standard={'version': '2.0.1', 'script_min': '2.0.1'}, packs={'standard': self.packs['standard']}, script={'version': '2.0.1'})
        with open(C.MARQUEUR_PACK, 'w') as sortie:
            json.dump({'version_pack': '2.0.0'}, sortie)
        self.assertEqual(self.lancer(), ["Nouvelle interface 2.0.1 : Kodi doit d'abord mettre DaRk-PrOphEt à jour"])
        self.assertEqual(self.lancer(), [])
        # Kodi a mis le script à jour : la même interface est maintenant proposée, une fois.
        self.assertEqual(self.lancer(version='2.0.1'), ["Nouvelle interface 2.0.1 disponible : ouvre DaRk-PrOphEt pour l'installer"])
        self.assertEqual(self.lancer(version='2.0.1'), [])

    def test_panne_reseau_une_seule_tentative_notee(self):
        C.PACKS_URL = 'http://127.0.0.1:9/'
        self.assertEqual(self.lancer(), [])
        etat = V.lire_verification()
        self.assertIn('tentative', etat)
        self.assertNotIn('reussie', etat)
        self.assertEqual(xbmc.commandes, [])       # aucune nouvelle tentative programmée
        self.assertFalse(V.due(etat, etat['tentative'] + 3600, '2.0.0'))

    def test_signature_invalide_rien_n_est_propose(self):
        self.publier(version_standard={'version': '2.0.1'}, packs={'standard': self.packs['standard']}, noms=('test-inconnue',))
        with open(C.MARQUEUR_PACK, 'w') as sortie:
            json.dump({'version_pack': '2.0.0'}, sortie)
        self.assertEqual(self.lancer(), [])
        self.assertIsNone(M.disponible(d.FORMULES['standard']))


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
