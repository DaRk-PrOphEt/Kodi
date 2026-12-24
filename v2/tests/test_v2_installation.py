# -*- coding: utf-8 -*-
"""Manifeste des packs, installation unique et migration depuis la 2.0.0, parcours d'installation, archives de Kodi, découpage en modules. Sans Kodi :
    python3 -I v2/tests/test_v2_installation.py"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kodi_factice import RACINE, SANDBOX, SKIN, SOURCE, d, manifeste   # noqa: E402
from dp import mises_a_jour as M   # noqa: E402

REGLAGES = 'addon_data/%s/settings.xml' % SKIN
NOEUD = 'addon_data/script.skinvariables/nodes/%s/skinvariables-shortcut-hubs.json' % SKIN
BON = {REGLAGES: b'<settings version="2"><setting id="a">1</setting></settings>', NOEUD: b'[]'}
CONTENU = {'emis': '2026-12-01', 'bloques': []}   # métadonnées signées (déjà vérifiées) vues par l'installation
AUJOURD_HUI = d.aujourd_hui


def zipper(entrees, **k):
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, 'w') as z:
        for nom, contenu in entrees.items():
            z.writestr(nom, contenu)
        if 'manifeste.json' not in entrees:
            z.writestr('manifeste.json', manifeste(entrees, **k))
    return zipfile.ZipFile(io.BytesIO(tampon.getvalue()))


class Manifeste(unittest.TestCase):
    def verifier(self, archive, formule='standard', version='2.0.0'):
        return d.verifier_pack(archive, formule, version)

    def test_pack_conforme_accepte(self):
        self.assertIsNone(self.verifier(zipper(BON)))

    def test_refus(self):
        cas = {
            'absent': zipfile.ZipFile(io.BytesIO(self._brut(BON))),
            'autre formule': zipper(BON, formule='full'),
            'script trop ancien': zipper(BON, script_min='2.1.0'),
            'fichier en trop': zipper(dict(BON, **{'manifeste.json': manifeste({REGLAGES: BON[REGLAGES]}),
                                                   NOEUD: BON[NOEUD]})),
            'fichier manquant': zipper({REGLAGES: BON[REGLAGES], 'manifeste.json': manifeste(BON)}),
            'empreinte': zipper({REGLAGES: BON[REGLAGES], NOEUD: b'[1]', 'manifeste.json': manifeste(BON)}),
            'format inconnu': zipper(dict(BON, **{'manifeste.json': json.dumps(dict(json.loads(manifeste(BON)), format=2))})),
            'format en texte': zipper(dict(BON, **{'manifeste.json': json.dumps(dict(json.loads(manifeste(BON)), format='1'))})),
            'manifeste illisible': zipper(dict(BON, **{'manifeste.json': '{pas du json'})),
            'manifeste démesuré': zipper(dict(BON, **{'manifeste.json': ' ' * (d.MANIFESTE_MAX + 1)})),
            'racine inconnue': zipper(dict(BON, **{'addon_data/plugin.video.alkoflix/settings.xml': b'<x/>'})),
            'fichier hors addon_data': zipper(dict(BON, **{'lisez-moi.txt': b'x'})),
            'accents sous deux formes': zipper(dict(BON, **{'addon_data/script.skinvariables/café.json': b'[]',
                                                             'addon_data/script.skinvariables/café.json': b'[]'})),
        }
        for nom, archive in cas.items():
            with self.subTest(cas=nom):
                self.assertIsNotNone(self.verifier(archive))

    def test_version_du_script_avec_suffixe(self):
        self.assertIsNone(d.verifier_pack(zipper(BON), 'standard', '2.0.1~beta1'))
        self.assertIsNotNone(d.verifier_pack(zipper(BON, script_min='2.1.0'), 'standard', '2.0.1~beta1'))
        self.assertIn('illisible', d.verifier_pack(zipper(BON), 'standard', 'dev'))

    def test_formule_et_version_non_verifiees_si_non_demandees(self):
        self.assertIsNone(d.verifier_pack(zipper(BON, formule='full')))

    @staticmethod
    def _brut(entrees):
        tampon = io.BytesIO()
        with zipfile.ZipFile(tampon, 'w') as z:
            for nom, contenu in entrees.items():
                z.writestr(nom, contenu)
        return tampon.getvalue()


class ServeurDeSaisie(unittest.TestCase):
    """Un seul serveur réseau dans le script : la saisie par téléphone (dp/telephone.py), chargée seulement à la
    demande depuis « Mes identifiants Catch-up TV ». Ni page JavaScript, ni chiffrement écrit à la main."""

    def test_serveur_seulement_dans_la_saisie_a_la_demande(self):
        motifs = ('http.server', 'socketserver', 'HTTPServer', 'socket.bind', '.listen(', 'serve_forever')
        trouves = []
        for dossier, _, fichiers in os.walk(SOURCE):
            if os.sep + 'tiers' in dossier:
                continue
            for nom in fichiers:
                chemin = os.path.join(dossier, nom)
                if nom.endswith(('.js', '.html')) and nom != 'telephone.js':
                    trouves.append(chemin)
                elif nom.endswith(('.py', '.xml')) and nom != 'telephone.py':
                    with open(chemin, encoding='utf-8') as source:
                        texte = source.read()
                    trouves += ['%s : %s' % (chemin, m) for m in motifs if m in texte]
                    if 'telephone' in texte and nom not in ('catchup.py', 'constantes.py'):
                        trouves.append('%s : telephone' % chemin)
        self.assertEqual(trouves, [])
        with open(os.path.join(SOURCE, 'resources', 'lib', 'dp', 'catchup.py'), encoding='utf-8') as source:
            catchup = source.read()
        # Import dans la fonction de saisie seulement : ni le service, ni le menu, ni l'ouverture du module ne le chargent.
        self.assertNotIn('from dp import telephone\n', catchup.split('def par_telephone')[0])

    def test_chiffrement_repris_tel_quel_de_la_2_0_lot_2(self):
        """Décision de l'éditeur (10/12/2026) : mots de passe par le téléphone, jamais en clair, en reprenant
        l'implémentation de la 2.0 (lot 2) sans nouvelle cryptographie. La page est figée à l'octet près."""
        import hashlib
        with open(os.path.join(SOURCE, 'resources', 'telephone.js'), 'rb') as source:
            self.assertEqual(hashlib.sha256(source.read()).hexdigest(), '8039fc53c3a52ce336b42b44d5e64c4eaba0354019dd242cdc7b1a42723f9d5d')
        with open(os.path.join(SOURCE, 'resources', 'lib', 'dp', 'telephone.py'), encoding='utf-8') as source:
            texte = source.read()
        for motif in ('Crypto', 'cryptography', 'random.', 'md5', 'sha1'):
            self.assertNotIn(motif, texte)


class Formules(unittest.TestCase):
    def test_installation_unique_extensions_de_l_ancienne_full(self):
        u = d.UNIQUE
        self.assertEqual(u.cle, 'unique')
        self.assertFalse(u.rangees_dynamiques)
        self.assertTrue(set(d.SOCLE) <= set(u.extensions))
        self.assertTrue({d.VSTREAM, d.DNS, d.INTRO, d.QRCODE} <= set(u.extensions))
        self.assertEqual(set(u.extensions), set(d.ANCIENNES['full'].extensions) | {d.QRCODE})
        self.assertEqual(d.CLE_PUBLIEE, 'full')

    def test_seules_l_interface_alkoflix_et_catchup_sont_indispensables(self):
        indispensables = [a for a in d.UNIQUE.extensions if a not in d.FACULTATIFS]
        self.assertEqual(sorted(indispensables), sorted(d.INDISPENSABLES))
        self.assertIn('repository.vstream', d.FACULTATIFS)

    def test_anciennes_formules_reconnues_pour_la_migration(self):
        self.assertEqual(list(d.ANCIENNES), ['allegee', 'standard', 'full'])
        self.assertFalse(d.ANCIENNES['allegee'].rangees_dynamiques)
        self.assertTrue(d.ANCIENNES['standard'].rangees_dynamiques and d.ANCIENNES['full'].rangees_dynamiques)
        for cle in d.ANCIENNES:
            self.assertTrue(d.a_migrer(d.FORMULES[cle]))
        self.assertFalse(d.a_migrer(d.UNIQUE))

    def test_formule_retenue(self):
        d.FICHIER_FORMULE = os.path.join(tempfile.mkdtemp(dir=SANDBOX), 'x', 'formule')
        self.assertIsNone(d.retenue())
        self.assertFalse(d.a_migrer())
        d.retenir(d.FORMULES['standard'])
        self.assertEqual(d.retenue().cle, 'standard')
        self.assertTrue(d.a_migrer())
        d.retenir(d.UNIQUE)
        self.assertEqual(d.retenue().cle, 'unique')
        with open(d.FICHIER_FORMULE, 'w') as f:
            f.write('base')                     # ancienne valeur 1.x : inconnue en 2.x
        self.assertIsNone(d.retenue())


class Parcours(unittest.TestCase):
    """installation.installer : rien n'est remplacé tant que tout n'est pas prêt."""

    def setUp(self):
        noms = ('installer_tout', 'installe', 'noter_etat_avant', 'franciser', 'regler_confort', 'relier_alkoflix',
                'franciser_bandes_annonces',
                'relier_vstream', 'obtenir_pack', 'choisir_fond', 'appliquer_ici', 'nettoyer_paquets_installes',
                'rpc', 'place_libre', 'version_script', 'FICHIER_FORMULE', 'lecture_en_cours', 'formule_du_pack')
        self.vrais = {n: getattr(d, n) for n in noms}
        self.journal, self.messages, self.questions = [], [], []
        self.oui = True
        self.mode = 0
        self.choix = []
        def selection(titre, lignes, preselect):
            self.choix.append((lignes, preselect))
            return self.mode
        d.dialog = types.SimpleNamespace(select=selection, ok=lambda *a: self.messages.append(a[-1]),
                                         yesno=lambda *a: self.questions.append(a[1]) or self.oui)
        d.FICHIER_FORMULE = os.path.join(tempfile.mkdtemp(dir=SANDBOX), 'formule')
        self.presentes = set()
        d.installe = lambda a: a in self.presentes
        d.place_libre = lambda c: 10 ** 12
        d.version_script = lambda: '2.0.2'
        d.regler_confort = lambda seulement=None: self.journal.append(('confort', None if seulement is None else tuple(seulement)))
        for nom in ('noter_etat_avant', 'franciser', 'relier_alkoflix', 'nettoyer_paquets_installes', 'franciser_bandes_annonces'):
            setattr(d, nom, (lambda n: lambda *a, **k: self.journal.append(n))(nom))
        d.relier_vstream = lambda avec: self.journal.append(('vstream', avec))
        self.absentes = []

        def installer_tout(ids):
            self.journal.append(('installer', tuple(ids)))
            self.presentes |= set(ids) - set(self.absentes)
            return list(self.absentes)
        d.installer_tout = installer_tout
        d.obtenir_pack = lambda version: self.journal.append(('pack', version)) or ('ARCHIVE', {}, CONTENU)
        d.choisir_fond = lambda redemander=True: None
        d.appliquer_ici = lambda archive, formule, version, apres=None, precedente=None, avec_jaquettes=None: self.journal.extend([('appliquer', formule.cle), ('mode', avec_jaquettes)]) or True
        d.rpc = lambda methode, params=None: {}

    def tearDown(self):
        for nom, valeur in self.vrais.items():
            setattr(d, nom, valeur)

    def test_installation_neuve(self):
        d.installer()
        self.assertIn(('pack', '2.0.2'), self.journal)
        self.assertLess(self.journal.index(('pack', '2.0.2')), [i for i, j in enumerate(self.journal) if j[0] == 'installer'][0])
        self.assertIn(('installer', d.UNIQUE.extensions), self.journal)
        self.assertIn(('appliquer', 'unique'), self.journal)
        self.assertEqual(d.retenue().cle, 'unique')
        for attendu in ('franciser', ('confort', None), 'relier_alkoflix', ('vstream', True), 'nettoyer_paquets_installes'):
            self.assertIn(attendu, self.journal)
        self.assertIn('Kodi passera en français', self.questions[0])
        self.assertNotIn('Non installé', self.messages[-1])

    def test_classique_preselectionne(self):
        d.installer()
        self.assertEqual(self.choix[0][1], 0)
        self.assertIn(('mode', False), self.journal)

    def test_jaquettes_des_installation(self):
        self.mode = 1
        d.installer()
        self.assertIn(('mode', True), self.journal)

    def test_annulation_avant_telechargement(self):
        self.mode = -1
        d.installer()
        self.assertEqual(self.journal, [])
        self.assertIsNone(d.retenue())

    def test_conserver_mode_a_la_reinstallation(self):
        d.retenir(d.UNIQUE)
        d.installer()
        self.assertFalse(self.choix)
        self.assertIn(('mode', None), self.journal)

    def test_aucun_choix_de_formule(self):
        self.assertFalse(hasattr(d, 'choisir_formule'))
        self.assertFalse(hasattr(d, 'PAR_DEFAUT'))

    def test_facultatives_indisponibles_installation_continue_et_le_dit(self):
        self.absentes = [d.VSTREAM, d.INTRO]
        d.installer()
        self.assertEqual(d.retenue().cle, 'unique')
        self.assertIn(('vstream', False), self.journal)   # pas de lecteur vStream sans vStream
        self.assertIn('vStream', self.messages[-1])
        self.assertIn("TheIntroDB", self.messages[-1])
        self.assertIn('Installer les extensions manquantes', self.messages[-1])

    def test_obligatoire_absent_rien_d_autre(self):
        d.installer_tout = lambda ids: None
        d.installer()
        self.assertEqual([j for j in self.journal if j != 'noter_etat_avant' and j[0] != 'pack'], [])
        self.assertIsNone(d.retenue())

    def test_pack_introuvable_interface_intacte(self):
        d.obtenir_pack = lambda *a: (_ for _ in ()).throw(M.Refus('Téléchargement impossible.'))
        d.installer()
        self.assertEqual(self.journal, [])   # rien : ni extensions, ni réglages, ni état d'avant
        self.assertIsNone(d.retenue())
        self.assertIn("Rien n'a été modifié", self.messages[-1])

    def test_dependance_bloquee_apres_installation_interface_intacte(self):
        contenu = dict(CONTENU, bloques=[{'id': d.SKIN, 'versions': ['3.6.2'], 'jusqu_au': '2099-01-01', 'raison': 'test'}])
        d.obtenir_pack = lambda version: ('ARCHIVE', {}, contenu)
        d.rpc = lambda m, p=None: {'addon': {'version': '3.6.2'}} if m == 'Addons.GetAddonDetails' and (p or {}).get('addonid') == d.SKIN else {}
        d.aujourd_hui = lambda: d.date('2026-12-02')
        try:
            d.installer()
        finally:
            d.aujourd_hui = AUJOURD_HUI
        self.assertFalse(any(isinstance(j, tuple) and j[0] == 'appliquer' for j in self.journal))
        self.assertIn('pose problème', self.messages[-1])

    def test_annulation_a_la_question(self):
        self.oui = False
        d.installer()
        self.assertEqual(self.journal, [])

    def migrer_depuis(self, ancienne, presentes):
        d.retenir(d.FORMULES[ancienne])
        self.presentes = set(presentes)
        d.migrer()

    def test_migration_depuis_chaque_formule(self):
        for ancienne in ('allegee', 'standard', 'full'):
            with self.subTest(ancienne=ancienne):
                self.journal[:], self.questions[:] = [], []
                avant = set(d.ANCIENNES[ancienne].extensions)
                self.migrer_depuis(ancienne, avant)
                self.assertIn('version unique', self.questions[0])
                self.assertIn(d.ANCIENNES[ancienne].libelle, self.questions[0])
                self.assertEqual(d.retenue().cle, 'unique')
                self.assertIn(('appliquer', 'unique'), self.journal)
                # Réglages de Kodi et des extensions déjà là : intacts ; seules les nouvelles sont réglées.
                for intouche in ('franciser', ('confort', None), 'relier_alkoflix'):
                    self.assertNotIn(intouche, self.journal)
                nouvelles = tuple(a for a in d.UNIQUE.extensions if a not in avant)
                self.assertIn(('confort', nouvelles), self.journal)
                self.assertEqual(('vstream', True) in self.journal, d.VSTREAM in nouvelles)

    def test_migration_composants_eteints_par_la_2_0_0(self):
        """Ex-Full passée en Standard en 2.0.0 : vStream, DNS Python et TheIntroDB installés mais éteints (AddonIsEnabled
        faux). installer_tout les rallume (Addons.SetAddonEnabled, testé dans test_extensions_facultatives)."""
        self.migrer_depuis('standard', d.ANCIENNES['standard'].extensions)
        self.assertIn(('installer', d.UNIQUE.extensions), self.journal)
        self.assertTrue({d.VSTREAM, d.DNS, d.INTRO} <= self.presentes)
        self.assertIn(('vstream', True), self.journal)

    def test_migration_jamais_sans_accord(self):
        self.oui = False
        self.migrer_depuis('standard', d.ANCIENNES['standard'].extensions)
        self.assertEqual(self.journal, [])
        self.assertEqual(d.retenue().cle, 'standard')

    def test_migration_seulement_depuis_la_2_0_0(self):
        d.retenir(d.UNIQUE)
        d.migrer()
        self.assertEqual(self.journal, [])

    def test_jamais_pendant_une_lecture(self):
        d.lecture_en_cours = lambda: True
        for faire in (lambda: self.migrer_depuis('standard', d.ANCIENNES['standard'].extensions), d.installer):
            faire()
            self.assertEqual(self.journal, [])
            self.assertEqual(self.questions, [])
            self.assertIn('lecture est en cours', self.messages[-1])
        self.assertEqual(d.retenue().cle, 'standard')

    def test_mise_a_jour_garde_les_reglages(self):
        """Interface suivante (2.0.2…) : ni francisation ni réglages complets ; seules les extensions ajoutées sont réglées."""
        import dp.mises_a_jour as M2
        disponible = M2.disponible
        M2.disponible = lambda formule: None
        try:
            d.retenir(d.UNIQUE)
            self.presentes = set(d.UNIQUE.extensions) - {d.INTRO}
            d.mettre_a_jour()
        finally:
            M2.disponible = disponible
        self.assertIn('réglages personnels ne sont pas touchés', self.questions[0])
        self.assertIn(('appliquer', 'unique'), self.journal)
        for intouche in ('franciser', ('confort', None), 'relier_alkoflix'):
            self.assertNotIn(intouche, self.journal)
        self.assertIn(('confort', (d.INTRO,)), self.journal)
        self.assertIn('franciser_bandes_annonces', self.journal)   # 2.0.2 : langue des bandes-annonces si jamais choisie

    def test_extension_eteinte_rallumee_garde_ses_reglages(self):
        """vStream installé mais éteint (2.0.0 passée de Full en Standard, ou éteint par l'utilisateur) : rallumé,
        relié à TMDb Helper, mais ses propres réglages ne sont pas réécrits."""
        d.rpc = lambda m, p=None: {'addon': {'enabled': False}} if m == 'Addons.GetAddonDetails' and (p or {}).get('addonid') == d.VSTREAM else {}
        self.migrer_depuis('full', set(d.ANCIENNES['full'].extensions) - {d.VSTREAM})
        self.assertIn(d.VSTREAM, self.presentes)
        self.assertIn(('vstream', True), self.journal)
        confort = [j for j in self.journal if j[0] == 'confort']
        self.assertEqual(len(confort), 1)
        self.assertNotIn(d.VSTREAM, confort[0][1])

    def test_reparer_quand_la_bascule_n_est_pas_notee(self):
        """Noté Standard (2.0.0), interface unique déjà en place : « Réparer » passe par le passage, réglages gardés."""
        d.retenir(d.FORMULES['standard'])
        d.formule_du_pack = lambda: d.UNIQUE
        self.presentes = set(d.UNIQUE.extensions)
        d.reparer()
        self.assertIn('version unique', self.questions[0])
        self.assertNotIn('franciser', self.journal)
        self.assertEqual(d.retenue().cle, 'unique')

    def test_reparer_une_2_0_0_la_fait_passer_a_la_version_unique(self):
        d.retenir(d.FORMULES['full'])
        self.presentes = set(d.ANCIENNES['full'].extensions)
        d.reparer()
        self.assertIn('version unique', self.questions[0])
        self.assertEqual(d.retenue().cle, 'unique')

    def test_bascule_interrompue_puis_reprise_note_la_version_unique(self):
        d.retenir(d.FORMULES['allegee'])
        racine = tempfile.mkdtemp(dir=SANDBOX)
        vrai_racine = d.ADDON_DATA
        d.ADDON_DATA = racine

        def coupure(archive, formule, version, apres=None, precedente=None, avec_jaquettes=None):
            t = d.dossier_transaction(racine)   # bascule notée puis coupure : transaction en attente
            os.makedirs(t)
            d.noter_etape(t, 'terminee')
            raise d.PackNonApplique('La mise en place des réglages a été interrompue.')
        d.appliquer_ici = coupure
        try:
            with self.assertRaises(d.PackNonApplique):
                d.migrer()
            self.assertEqual(d.retenue().cle, 'allegee')     # pas encore : la bascule n'est pas finie
            xbmc_habillage, sys.modules['xbmc'].habillage = sys.modules['xbmc'].habillage, 'skin.estuary'
            d.reprendre_au_demarrage()                       # Kodi redémarre : le service termine la bascule
            sys.modules['xbmc'].habillage = xbmc_habillage
            self.assertEqual(d.retenue().cle, 'unique')
            self.assertFalse(os.path.exists(d.FICHIER_FORMULE + '.visee'))
        finally:
            d.ADDON_DATA = vrai_racine

    def test_visee_2_0_0_conclue_apres_la_mise_a_jour_du_script(self):
        """Transaction 2.0.0 (vers la Standard) interrompue, puis Kodi met le script à jour : la reprise conclut la
        Standard, puis le passage à la version unique est proposé."""
        d.retenir(d.FORMULES['allegee'])
        with open(d.FICHIER_FORMULE + '.visee', 'w') as f:
            f.write('standard')
        d.conclure(reussie=True)
        self.assertEqual(d.retenue().cle, 'standard')
        self.assertTrue(d.a_migrer())

    def test_echec_avant_bascule_oublie_la_visee(self):
        d.retenir(d.FORMULES['allegee'])
        d.appliquer_ici = lambda *a, **k: (_ for _ in ()).throw(d.PackNonApplique('préparation impossible'))
        with self.assertRaises(d.PackNonApplique):
            d.migrer()
        self.assertEqual(d.retenue().cle, 'allegee')
        self.assertFalse(os.path.exists(d.FICHIER_FORMULE + '.visee'))

    def test_completer_n_installe_que_les_manquantes(self):
        d.retenir(d.UNIQUE)
        self.presentes = set(d.UNIQUE.extensions) - {d.VSTREAM, d.QRCODE}
        d.completer()
        self.assertEqual(self.journal, [('installer', (d.VSTREAM, d.QRCODE)), ('confort', (d.VSTREAM, d.QRCODE)),
                                        ('vstream', True)])
        self.assertIn("C'est installé", self.messages[-1])

    def test_completer_extension_toujours_indisponible(self):
        d.retenir(d.UNIQUE)
        self.presentes = set(d.UNIQUE.extensions) - {d.INTRO}
        self.absentes = [d.INTRO]
        d.completer()
        self.assertIn('Toujours pas installé', self.messages[-1])
        self.assertNotIn(('vstream', True), self.journal)

    def test_completer_rien_ne_manque(self):
        d.retenir(d.UNIQUE)
        self.presentes = set(d.UNIQUE.extensions)
        d.completer()
        self.assertEqual(self.journal, [])
        self.assertIn('sont installées', self.messages[-1])


class Coupure(BaseException):
    """Arrêt brutal (courant coupé) : rien ne peut l'intercepter dans le code testé."""


class MigrationInterrompue(unittest.TestCase):
    """Passage 2.0.0 -> version unique coupé après chaque étape, puis redémarrage (reprise) et contrôle de cohérence.
    Les vrais packs 2.0.0 publiés et le pack du générateur."""
    ETAPES = ('obtenir_pack', 'installer_tout', 'choisir_fond', 'regler_confort', 'relier_vstream', 'viser',
              'appliquer_ici', 'conclure', 'nettoyer_paquets_installes')

    def setUp(self):
        sys.path.insert(0, os.path.join(os.path.dirname(SOURCE), 'generateur'))
        import generer
        self.packs = {'unique': generer.fabriquer('unique')}
        for f in ('allegee', 'standard', 'full'):
            with open(os.path.join(RACINE, 'packs', 'af3-%s-2.0.0.zip' % f), 'rb') as source:
                self.packs[f] = source.read()
        self.noms = ('installer_tout', 'obtenir_pack', 'choisir_fond', 'franciser', 'regler_confort', 'relier_alkoflix',
                     'franciser_bandes_annonces',
                     'relier_vstream', 'nettoyer_paquets_installes', 'rpc', 'installe', 'changer_habillage', 'place_libre',
                     'version_script', 'ADDON_DATA', 'SAUVEGARDE', 'FICHIER_FORMULE', 'MARQUEUR_PACK', 'noter_etat_avant',
                     'viser', 'appliquer_ici', 'conclure', 'NOS_DONNEES')
        self.vrais = {n: getattr(d, n) for n in self.noms}
        d.dialog = types.SimpleNamespace(ok=lambda *a: None, yesno=lambda *a: True)
        self.monde()

    def tearDown(self):
        for nom, valeur in self.vrais.items():
            setattr(d, nom, valeur)
        sys.modules['xbmc'].habillage = SKIN

    def monde(self, ancienne='standard'):
        racine = tempfile.mkdtemp(dir=SANDBOX)
        d.ADDON_DATA, d.NOS_DONNEES = racine, os.path.join(racine, 'script.dark-prophet2')
        d.SAUVEGARDE = os.path.join(d.NOS_DONNEES, 'sauvegarde')
        d.FICHIER_FORMULE = os.path.join(d.NOS_DONNEES, 'formule')
        d.MARQUEUR_PACK = os.path.join(racine, 'script.skinvariables', 'nodes', SKIN, 'dark-prophet2.json')
        self.perso = os.path.join(racine, 'plugin.video.catchuptvandmore', 'settings.xml')
        os.makedirs(os.path.dirname(self.perso))
        with open(self.perso, 'w') as f:
            f.write('<settings><setting id="tf1plus.login">a@exemple.invalid</setting></settings>')
        d.rpc, d.changer_habillage = (lambda methode, params=None: {}), (lambda skin: True)
        # Extensions de l'ancienne formule seulement ; la migration ajoute celles de l'ancienne Full.
        presentes = set(d.ANCIENNES[ancienne].extensions)
        d.installe = lambda a: a in presentes
        d.place_libre, d.version_script = lambda c: 10 ** 12, lambda: '2.0.3'
        for nom in ('franciser', 'regler_confort', 'relier_alkoflix', 'relier_vstream', 'noter_etat_avant',
                    'nettoyer_paquets_installes', 'franciser_bandes_annonces'):
            setattr(d, nom, lambda *a, **k: True)
        d.installer_tout = lambda ids: presentes.update(ids) or []
        d.choisir_fond = lambda redemander=True: None
        # Installation 2.0.0 d'origine : son pack, tel que publié, appliqué par le même code de transaction.
        d.appliquer_ici(zipfile.ZipFile(io.BytesIO(self.packs[ancienne])), d.FORMULES[ancienne], '2.0.0')
        d.retenir(d.FORMULES[ancienne])
        d.obtenir_pack = lambda version: (zipfile.ZipFile(io.BytesIO(self.packs['unique'])), {'version': '2.0.3'}, CONTENU)

    def test_installation_sur_202_conserve_les_autres_reglages(self):
        with zipfile.ZipFile(os.path.join(RACINE, 'packs', 'af3-full-2.0.2.zip')) as z:
            d.appliquer_ici(z, d.UNIQUE, '2.0.2')
        d.retenir(d.UNIQUE)
        fichier = os.path.join(d.ADDON_DATA, SKIN, 'settings.xml')
        with open(fichier, 'rb') as source:
            avant = source.read()
        with open(fichier, 'wb') as sortie:
            sortie.write(avant.replace(b'</settings>', b'<setting id="perso" type="string">A &amp; B</setting></settings>'))
        d.installer(garder_reglages=True)
        self.assertEqual(M.version_installee(), (2, 0, 3))
        with open(fichier, 'rb') as source:
            apres = source.read()
        self.assertIn(b'ff648feb', apres)
        self.assertIn(b'A &amp; B', apres)

    def test_contraste_ancien_pack_garde_la_couleur_et_migre_les_menus(self):
        fichier = os.path.join(d.ADDON_DATA, SKIN, 'settings.xml')
        with open(fichier, 'wb') as sortie:
            sortie.write(b'<settings><setting id="focuscolor.name" type="string">ff223344</setting></settings>')
        d.migrer()
        self.assertEqual(M.version_installee(), (2, 0, 3))
        with open(fichier, 'rb') as source:
            apres = source.read()
        self.assertIn(b'ff223344', apres)
        self.assertIn(b'id="homeswitcher.disablesearch" type="bool">true', apres)

    def test_contraste_xml_illisible_annule_avant_bascule(self):
        fichier = os.path.join(d.ADDON_DATA, SKIN, 'settings.xml')
        with open(fichier, 'wb') as sortie:
            sortie.write(b'<settings><setting')
        with self.assertRaises(d.PackNonApplique):
            d.migrer()
        with open(fichier, 'rb') as source:
            self.assertEqual(source.read(), b'<settings><setting')
        self.assertEqual(M.version_installee(), (2, 0, 0))
        self.assertFalse(d.transaction_en_attente(d.ADDON_DATA))

    def test_etat_2_0_0_coherent_avant_migration(self):
        for ancienne in ('allegee', 'standard', 'full'):
            with self.subTest(ancienne=ancienne):
                self.monde(ancienne)
                self.assertEqual(d.diagnostic(), [])   # pas de « Réparer » : le passage est proposé à part
                self.assertEqual(d.formule_du_pack().cle, ancienne)

    def test_coupure_apres_chaque_etape(self):
        for etape in self.ETAPES:
            with self.subTest(etape=etape):
                for nom in self.noms:
                    if nom not in ('ADDON_DATA', 'SAUVEGARDE', 'FICHIER_FORMULE', 'MARQUEUR_PACK', 'NOS_DONNEES'):
                        setattr(d, nom, self.vrais[nom])
                self.monde()
                vraie = getattr(d, etape)

                def coupe(*a, vraie=vraie, **k):
                    vraie(*a, **k)
                    raise Coupure()
                setattr(d, etape, coupe)
                with self.assertRaises(Coupure):
                    d.migrer()
                setattr(d, etape, vraie)
                sys.modules['xbmc'].habillage = 'skin.estuary'   # redémarrage : le service reprend
                if d.transaction_en_attente(d.ADDON_DATA):
                    d.reprendre_au_demarrage()
                sys.modules['xbmc'].habillage = SKIN
                ecarts = d.diagnostic()
                if ecarts:
                    d.reparer()                                   # proposé par le menu
                    self.assertEqual(d.diagnostic(), [], (etape, ecarts))
                if d.a_migrer():
                    d.migrer()                                    # toujours proposé tant que ce n'est pas fait
                self.assertEqual((d.retenue().cle, d.formule_du_pack().cle), ('unique', 'unique'), etape)
                with open(self.perso) as f:
                    self.assertIn('a@exemple.invalid', f.read())  # données personnelles jamais touchées

    def test_reinitialiser_sans_sauvegarde_ne_laisse_pas_de_marqueur(self):
        d.migrer()
        shutil.rmtree(d.SAUVEGARDE, ignore_errors=True)
        d.reinitialiser()
        self.assertFalse(os.path.exists(d.MARQUEUR_PACK))
        self.assertEqual(d.diagnostic(), [])


class Trakt(unittest.TestCase):
    """Les réglages de synchronisation de TMDb Helper ne sont posés que si l'utilisateur n'a rien choisi."""
    def setUp(self):
        self.vrais = {n: getattr(d, n) for n in ('installe', 'rpc')}
        self.reglages = {'sync_provider_watched': 'script.module.tmdbhelper.sync.trakt'}
        reglages = self.reglages

        class Addon(object):
            def __init__(self, addon_id):
                self.id = addon_id

            def getSetting(self, cle):
                return reglages.get(cle, '') if self.id == d.TMDBHELPER else ''

            def setSetting(self, cle, valeur):
                if self.id == d.TMDBHELPER:
                    reglages[cle] = valeur
        sys.modules['xbmcaddon'].Addon = Addon
        d.installe, d.rpc = (lambda a: a == d.TMDBHELPER), (lambda *a, **k: {})

    def tearDown(self):
        for n, v in self.vrais.items():
            setattr(d, n, v)
        del sys.modules['xbmcaddon'].Addon

    def test_choix_de_l_utilisateur_garde(self):
        d.regler_confort()
        self.assertEqual(self.reglages['sync_provider_watched'], 'script.module.tmdbhelper.sync.trakt')
        self.assertEqual(self.reglages['sync_provider_watchlist'], 'never')   # vide : la fenêtre ne s'ouvrira pas
        self.assertEqual(self.reglages['only_resolve_strm'], 'true')



class LangueDesBandesAnnonces(unittest.TestCase):
    """2.0.2 : YouTube (fr, FR) et TMDb Helper (fr-FR) ; au passage, seulement si la valeur est encore celle d'origine."""

    def setUp(self):
        self.vrais = {n: getattr(d, n) for n in ('installe',)}
        self.valeurs = {d.YOUTUBE: {'youtube.language': 'en-US', 'youtube.region': 'US', 'kodion.video.quality': '2'},
                        d.TMDBHELPER: {'language': '18'}}
        valeurs = self.valeurs

        class Addon(object):
            def __init__(self, addon_id):
                self.id = addon_id

            def getSetting(self, cle):
                return valeurs.get(self.id, {}).get(cle, '')

            def setSetting(self, cle, valeur):
                valeurs.setdefault(self.id, {})[cle] = valeur
        sys.modules['xbmcaddon'].Addon = Addon
        d.installe = lambda a: a in (d.YOUTUBE, d.TMDBHELPER)

    def tearDown(self):
        for n, v in self.vrais.items():
            setattr(d, n, v)
        del sys.modules['xbmcaddon'].Addon

    def test_passage_valeurs_d_origine_remplacees_rien_d_autre(self):
        d.franciser_bandes_annonces()
        self.assertEqual(self.valeurs[d.YOUTUBE], {'youtube.language': 'fr', 'youtube.region': 'FR', 'kodion.video.quality': '2'})
        self.assertEqual(self.valeurs[d.TMDBHELPER], {'language': '27'})

    def test_passage_choix_de_l_utilisateur_garde(self):
        self.valeurs[d.YOUTUBE].update({'youtube.language': 'de', 'youtube.region': 'DE'})
        self.valeurs[d.TMDBHELPER]['language'] = '26'
        d.franciser_bandes_annonces()
        self.assertEqual((self.valeurs[d.YOUTUBE]['youtube.language'], self.valeurs[d.YOUTUBE]['youtube.region']), ('de', 'DE'))
        self.assertEqual(self.valeurs[d.TMDBHELPER]['language'], '26')

    def test_installation_neuve(self):
        d.regler_confort(seulement=[d.YOUTUBE, d.TMDBHELPER])
        self.assertEqual((self.valeurs[d.YOUTUBE]['youtube.language'], self.valeurs[d.YOUTUBE]['youtube.region']), ('fr', 'FR'))
        self.assertEqual(self.valeurs[d.TMDBHELPER]['language'], '27')


class TuilesDesRangees(unittest.TestCase):
    """Source « plugin » du script : dossier refusé sans message, puis la recherche ou vStream."""

    def setUp(self):
        self.vrais = {n: getattr(d, n) for n in ('rechercher', 'vstream', 'refermer_fenetre_vide')}
        self.appels = []
        d.refermer_fenetre_vide = lambda: self.appels.append('refermer')
        d.rechercher = lambda genre='', sections='': self.appels.append(('recherche', genre, sections))
        d.vstream = lambda page='': self.appels.append(('vstream', page))

    def tearDown(self):
        for n, v in self.vrais.items():
            setattr(d, n, v)

    def test_routes(self):
        fins = []
        sys.modules['xbmcplugin'].endOfDirectory = lambda *a, **k: fins.append((a, k))
        self.assertTrue(d.tuile(7, '?action=recherche&genre=tv&sections=animation_series'))
        self.assertTrue(d.tuile(8, '?action=vstream'))
        self.assertFalse(d.tuile(9, ''))   # RunAddon (liste des extensions de Kodi) : default.py ouvre l'assistant
        self.assertEqual(self.appels, ['refermer', ('recherche', 'tv', 'animation_series'), 'refermer', ('vstream', ''), 'refermer'])
        self.assertEqual([(a[0], k['succeeded']) for a, k in fins], [(7, False), (8, False), (9, False)])


class Archives(unittest.TestCase):
    def setUp(self):
        self.vrais = (d.PAQUETS, d.rpc)
        d.PAQUETS = tempfile.mkdtemp(dir=SANDBOX)
        for nom in ('skin.arctic.fuse.3-3.6.1.zip', 'skin.arctic.fuse.3-3.5.10.zip', 'plugin.video.alkoflix-2.4.0.zip',
                    'script.module.six-1.16.0 matrix.1.zip', 'inconnu.zip', 'notes.txt'):
            with open(os.path.join(d.PAQUETS, nom), 'wb') as f:
                f.write(b'x' * 1000)
        d.rpc = lambda m, p=None: {'addons': [{'addonid': SKIN, 'version': '3.6.1'},
                                              {'addonid': 'plugin.video.alkoflix', 'version': '2.4.0'},
                                              {'addonid': 'script.module.six', 'version': '1.16.0+matrix.1'}]}

    def tearDown(self):
        d.PAQUETS, d.rpc = self.vrais

    def test_seules_les_versions_installees_partent(self):
        self.assertEqual(d.nettoyer_paquets_installes(), 3000)   # dont l'archive au « + » changé en espace par Kodi
        self.assertEqual(sorted(os.listdir(d.PAQUETS)), ['inconnu.zip', 'notes.txt', 'skin.arctic.fuse.3-3.5.10.zip'])


class Nettoyage(unittest.TestCase):
    def setUp(self):
        self.vrais = {n: getattr(d, n) for n in ('PAQUETS', 'PROFIL')}
        racine = tempfile.mkdtemp(dir=SANDBOX)
        d.PAQUETS, d.PROFIL = os.path.join(racine, 'packages'), os.path.join(racine, 'profil')
        for chemin, taille in (('packages/a-1.0.zip', 3 * 1048576), ('profil/Thumbnails/0/x.jpg', 2 * 1048576),
                               ('profil/Database/Textures13.db', 1048576), ('profil/addon_data/x/settings.xml', 100),
                               ('profil/Database/MyVideos131.db', 500)):
            os.makedirs(os.path.dirname(os.path.join(racine, chemin)), exist_ok=True)
            with open(os.path.join(racine, chemin), 'wb') as f:
                f.write(b'x' * taille)
        self.racine, self.messages, self.cases = racine, [], None
        sys.modules['xbmc'].commandes[:] = []

    def tearDown(self):
        for n, v in self.vrais.items():
            setattr(d, n, v)

    def dialogue(self, choix):
        def multiselect(titre, lignes, preselect=()):
            self.cases = (lignes, list(preselect))
            return choix
        d.dialog = types.SimpleNamespace(multiselect=multiselect, yesno=lambda *a: True, ok=lambda *a: self.messages.append(a[-1]))

    def test_categories_estimees_vignettes_decochees(self):
        self.dialogue(None)
        d.nettoyer()
        lignes, preselect = self.cases
        self.assertIn('environ 3 Mo', lignes[0])
        self.assertIn('Vignettes', lignes[2])
        self.assertIn('environ 3 Mo', lignes[2])
        self.assertEqual(preselect, [0, 1])       # vignettes facultatives

    def test_archives_seulement_sans_fermer_kodi(self):
        self.dialogue([0])
        d.nettoyer()
        self.assertEqual(os.listdir(d.PAQUETS), [])
        self.assertTrue(os.path.exists(os.path.join(d.PROFIL, 'Database', 'Textures13.db')))
        self.assertIn('3 Mo libérés', self.messages[-1])
        self.assertNotIn('Quit', sys.modules['xbmc'].commandes)

    def test_vignettes_choisies_puis_kodi_se_ferme_donnees_intactes(self):
        self.dialogue([0, 2])
        d.nettoyer()
        self.assertFalse(os.path.exists(os.path.join(d.PROFIL, 'Database', 'Textures13.db')))
        self.assertTrue(os.path.exists(os.path.join(d.PROFIL, 'Database', 'MyVideos131.db')))
        self.assertTrue(os.path.exists(os.path.join(d.PROFIL, 'addon_data', 'x', 'settings.xml')))
        self.assertIn('Quit', sys.modules['xbmc'].commandes)

    def test_fichier_disparu_pendant_l_estimation(self):
        vrai = os.path.getsize

        def getsize(chemin):
            if 'Textures13.db' in chemin:
                raise FileNotFoundError(chemin)   # journal SQLite effacé entre la liste et la lecture de sa taille
            return vrai(chemin)
        self.dialogue(None)
        os.path.getsize = getsize
        try:
            d.nettoyer()
        finally:
            os.path.getsize = vrai
        self.assertIn('environ 2 Mo', self.cases[0][2])


class DemarrageFixe(unittest.TestCase):
    """Lot 5 : le fond choisi sert aussi d'écran de démarrage (réglage natif Startup.ImageFolder d'AF3), au lieu de
    la scène animée d'AF3 (environ 160 Mo de mémoire en moins à l'accueil de l'Allégée, au banc)."""
    def setUp(self):
        self.vrais = {n: getattr(d, n) for n in ('ADDON_DATA', '_demander', '_retenir', 'telecharger_fond', 'FONDS', 'retenue')}
        d.retenue = lambda: d.UNIQUE
        d.FONDS = (('Essai', 'fond-essai.jpg'),)   # aucun fond distribué en 2.0 : le mécanisme reste testé
        d.ADDON_DATA = tempfile.mkdtemp(dir=SANDBOX)
        os.makedirs(os.path.join(d.ADDON_DATA, d.SKIN))
        self.reglages = os.path.join(d.ADDON_DATA, d.SKIN, 'settings.xml')
        with open(self.reglages, 'w', encoding='utf-8') as f:
            f.write('<settings version="2">\n    <setting id="background.image" type="string">ancien.jpg</setting>\n'
                    '    <setting id="startup.imagefolder" type="string" />\n</settings>\n')
        sys.modules['xbmc'].commandes[:] = []

    def tearDown(self):
        for n, v in self.vrais.items():
            setattr(d, n, v)

    def test_installation_pose_fond_et_demarrage(self):
        d.poser_fond('special://profile/addon_data/script.dark-prophet2/fond-essai.jpg')
        xml = open(self.reglages, encoding='utf-8').read()
        self.assertIn('<setting id="background.image" type="string">special://profile/addon_data/script.dark-prophet2/fond-essai.jpg</setting>', xml)
        self.assertIn('<setting id="startup.imagefolder" type="string">special://profile/addon_data/script.dark-prophet2/fond-essai.jpg</setting>', xml)

    def test_changer_de_fond_change_aussi_le_demarrage(self):
        d._demander, d._retenir = (lambda: 'fond-essai.jpg'), (lambda choix: None)
        d.telecharger_fond = lambda choix: '/chemin/fond-essai.jpg'
        d.changer_fond()
        self.assertEqual(sys.modules['xbmc'].commandes, ['Skin.SetString(Background.Image,/chemin/fond-essai.jpg)',
                                                         'Skin.SetString(Startup.ImageFolder,/chemin/fond-essai.jpg)'])

    def test_sans_fond_demarrage_sur_le_fond_natif(self):
        d._demander, d._retenir = (lambda: d.SANS), (lambda choix: None)
        d.changer_fond()
        self.assertIn('Skin.SetString(Startup.ImageFolder,%s)' % d.FOND_HABILLAGE, sys.modules['xbmc'].commandes)

    def test_aucun_fond_distribue_rien_demande_fond_natif(self):
        d.FONDS = ()
        d._demander = lambda: self.fail('choix demandé sans fond proposé')
        retenus = []
        d._retenir = retenus.append
        self.assertIsNone(d.choisir_fond(redemander=True))
        self.assertEqual(retenus, [d.SANS])
        self.assertNotIn('changer_fond', [fonction for _, _, fonction in d.entrees()])

    def test_fond_propose_entree_de_menu_presente(self):
        self.assertIn('changer_fond', [fonction for _, _, fonction in d.entrees()])

    def test_socle_des_packs_demarrage_fixe(self):
        socle = open(os.path.join(RACINE, 'generateur', 'socle', 'settings.xml'), encoding='utf-8').read()
        self.assertIn('<setting id="startup.imagefolder" type="string">%s</setting>' % d.FOND_HABILLAGE, socle)


class Modules(unittest.TestCase):
    """Découpage : chaque module se charge seul ; le service ne charge ni l'interface graphique ni l'installation."""

    FAUX = '''
import sys, types, os
for n in ('xbmc', 'xbmcvfs', 'xbmcaddon', 'xbmcgui', 'xbmcplugin'):
    m = types.ModuleType(n); sys.modules[n] = m
x = sys.modules['xbmc']
x.LOGDEBUG = x.LOGINFO = 0; x.log = lambda *a: None; x.executebuiltin = lambda *a: None
x.getSkinDir = lambda: 'skin.arctic.fuse.3'
x.Monitor = type('M', (), {'waitForAbort': lambda self, s=0: True}); x.Player = type('P', (), {'isPlaying': lambda s: False})
sys.modules['xbmcvfs'].translatePath = lambda p: os.path.join(os.environ['BAC'], p.split('://')[-1])
'''

    def lancer(self, code):
        env = dict(os.environ, BAC=tempfile.mkdtemp(dir=SANDBOX))
        return subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True, env=env, timeout=60)

    def test_chaque_module_seul(self):
        chemin = os.path.join(SOURCE, 'resources', 'lib')
        for nom in sorted(f[:-3] for f in os.listdir(os.path.join(chemin, 'dp')) if f.endswith('.py') and f != '__init__.py'):
            with self.subTest(module=nom):
                r = self.lancer(self.FAUX + 'sys.path.insert(0, %r)\nimport dp.%s\n' % (chemin, nom))
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_service_unique_programme_la_verification_puis_sort(self):
        code = self.FAUX + '''
__file__ = %r
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'resources', 'lib'))
from dp import constantes as C
os.makedirs(C.NOS_DONNEES, exist_ok=True)
with open(C.FICHIER_FORMULE, 'w') as f:
    f.write('unique')
commandes = []
x.getInfoLabel = lambda cle: '2.0.3'
x.executebuiltin = commandes.append
x.Monitor = lambda: sys.exit('surveillance inutile')
exec(compile(open(__file__).read(), __file__, 'exec'))
assert len(commandes) == 1 and 'maj_auto,0),10,silent)' in commandes[0]
assert 'dp.listes' not in sys.modules and 'sqlite3' not in sys.modules
''' % os.path.join(SOURCE, 'service.py')
        r = self.lancer(code)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_service_leger(self):
        code = self.FAUX + '''
sys.argv = [%r]
exec(compile(open(%r).read(), 'service.py', 'exec'), {'__file__': sys.argv[0], '__name__': '__main__'})
charges = sorted(m for m in sys.modules if m.startswith('dp.'))
print(','.join(charges))
''' % (os.path.join(SOURCE, 'service.py'), os.path.join(SOURCE, 'service.py'))
        r = self.lancer(code)
        self.assertEqual(r.returncode, 0, r.stderr)
        charges = set(r.stdout.strip().split(','))
        for interdit in ('dp.installation', 'dp.catchup', 'dp.menu', 'dp.archives', 'dp.packs',
                         'dp.mises_a_jour', 'dp.signature', 'dp.diagnostic'):
            self.assertNotIn(interdit, charges)

    def test_aucun_reste_de_la_1x(self):
        motifs = ('PROFIL_CATCHUP', 'LoadProfile', 'profiles.xml', 'Lumio', 'lumio', 'alkodicons.coal', 'Extra-Light',
                  'jeton GitHub', 'RESTES_JETON', 'formule_extra', 'deux_profils', 'Includes_Objects')
        for racine, _, fichiers in os.walk(SOURCE):
            for f in fichiers:
                if f.endswith(('.py', '.xml', '.js')):
                    with open(os.path.join(racine, f), encoding='utf-8') as source:
                        texte = source.read()
                    for motif in motifs:
                        self.assertNotIn(motif, texte, '%s dans %s' % (motif, f))



class DiagnosticLocal(unittest.TestCase):
    def test_menu_et_rapport_sans_donnees_privees(self):
        from unittest import mock
        from dp import diagnostic, menu, kodi, verification
        self.assertIn(('Diagnostic', 'diagnostic', 'afficher'), menu.entrees())
        def rpc(methode, params):
            if methode == 'Application.GetProperties':
                return {'version': {'major': 21, 'minor': 3}}
            self.assertEqual(methode, 'Addons.GetAddonDetails')
            self.assertEqual(params['properties'], ['version', 'enabled'])
            return {'addon': {'version': '2.0.3' if params['addonid'] == d.ID else '1.2.3/PRIVE',
                              'enabled': False, 'path': 'PRIVE'}}
        etat = {'tentative': 1720000000, 'resultat': 'PRIVE', 'texte': 'PRIVE'}
        with mock.patch.object(kodi, 'rpc', rpc), mock.patch.object(kodi, 'dialog') as dialogue, \
                mock.patch.object(verification, 'lire_verification', return_value=etat), \
                mock.patch.object(M, 'version_installee', return_value=(2, 0, 2)), \
                mock.patch.object(M, 'telecharger_metadonnees', side_effect=AssertionError):
            diagnostic.afficher()
            texte = dialogue.return_value.textviewer.call_args.args[1]
        for valeur in ('21.3', '2.0.3', '2.0.2', 'désactivée'):
            self.assertIn(valeur, texte)
        self.assertNotIn('PRIVE', texte)

    def test_rapport_partiel_si_kodi_ne_repond_pas(self):
        from unittest import mock
        from dp import diagnostic, kodi, transactions, verification
        with mock.patch.object(kodi, 'rpc', side_effect=ValueError('PRIVE')), \
                mock.patch.object(transactions, 'place_libre', return_value=None), \
                mock.patch.object(verification, 'lire_verification', return_value={'tentative': [], 'resultat': {}}):
            texte = diagnostic.rapport()
        self.assertIn('indisponible', texte)
        self.assertNotIn('PRIVE', texte)

    def test_etat_corrompu_ne_bloque_pas_le_menu(self):
        from unittest import mock
        from dp import verification
        chemin = os.path.join(SANDBOX, 'verification-invalide.json')
        with mock.patch.object(verification, 'VERIFICATION', chemin):
            verification.ecrire_json(chemin, {'tentative': [], 'reussie': 'invalide'})
            self.assertTrue(M.lancer_a_l_ouverture(d.UNIQUE))
            self.assertEqual(verification.attente(verification.lire_verification(), 1800000000, '2.0.3'), 0)

    def test_erreurs_reseau_sans_texte_brut(self):
        import socket
        from urllib.error import URLError
        from unittest import mock
        from dp import archives
        for cause, code in [(socket.gaierror('PRIVE'), 'dns'), (TimeoutError('PRIVE'), 'delai')]:
            with mock.patch.object(archives, 'telecharger', side_effect=URLError(cause)):
                with self.assertRaises(M.Refus) as e:
                    M.telecharger_metadonnees()
                self.assertEqual(e.exception.code, code)
                self.assertNotIn('PRIVE', str(e.exception))


class MenuEcritureImpossible(unittest.TestCase):
    def test_message_clair_sans_trace_python(self):
        """Une action du menu qui ne peut pas écrire (stockage plein) : message, pas d'« Erreur de script »."""
        from unittest import mock
        from dp import installation, menu, mises_a_jour, stockage
        messages = []
        lignes = [l for l, _, _ in menu.entrees()]
        d.dialog = types.SimpleNamespace(select=lambda titre, l, **k: lignes.index('Nettoyer Kodi'), ok=lambda *a: messages.append(a[-1]))
        with mock.patch.object(installation, 'diagnostic', lambda: []), \
                mock.patch.object(mises_a_jour, 'lancer_a_l_ouverture', lambda f: False), \
                mock.patch.object(mises_a_jour, 'disponible', lambda f: None), \
                mock.patch.object(stockage, 'nettoyer', mock.Mock(side_effect=OSError(28, 'No space left on device'))):
            menu._afficher()
        self.assertEqual(len(messages), 1)
        self.assertIn('stockage plein', messages[0])


class RetourSurArcticFuse(unittest.TestCase):
    def test_attend_la_fin_de_l_ecran_de_demarrage(self):
        """Après un retour sur Arctic Fuse 3, la main n'est rendue (message éventuel) qu'une fois son écran de
        démarrage refermé : sinon Kodi reste sur l'image de démarrage (lot 6, échec de mise à jour)."""
        xbmc = sys.modules['xbmc']
        conditions, ecran = [], [3]   # écran de démarrage encore visible pendant 3 lectures

        def visible(condition):
            conditions.append(condition)
            if condition == '!Window.IsVisible(startup)':
                ecran[0] -= 1
                return ecran[0] < 0
            return False
        vrai, vrai_rpc = (xbmc.getCondVisibility, xbmc.habillage), d.rpc
        try:
            xbmc.getCondVisibility, xbmc.habillage = visible, 'skin.estuary'
            d.rpc = lambda m, p=None: setattr(xbmc, 'habillage', SKIN) or {}
            self.assertTrue(d.changer_habillage(SKIN))
        finally:
            (xbmc.getCondVisibility, xbmc.habillage), d.rpc = vrai, vrai_rpc
        self.assertEqual(conditions.count('!Window.IsVisible(startup)'), 4)

if __name__ == '__main__':
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
