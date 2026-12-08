# -*- coding: utf-8 -*-
"""Manifeste des packs, formules, parcours d'installation, archives de Kodi, découpage en modules. Sans Kodi :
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


class AucunServeur(unittest.TestCase):
    """Saisie par téléphone abandonnée (lot 5) : le script n'ouvre aucun serveur réseau et n'a plus de page web."""

    def test_aucun_serveur_ni_page_de_saisie(self):
        interdits = ('http.server', 'socketserver', 'HTTPServer', 'socket.bind', '.listen(', 'qrcode', 'telephone')
        trouves = []
        for dossier, _, fichiers in os.walk(SOURCE):
            if os.sep + 'tiers' in dossier:
                continue
            for nom in fichiers:
                chemin = os.path.join(dossier, nom)
                if nom.endswith(('.js', '.html')):
                    trouves.append(chemin)
                elif nom.endswith(('.py', '.xml')):
                    with open(chemin, encoding='utf-8') as source:
                        texte = source.read()
                    trouves += ['%s : %s' % (chemin, m) for m in interdits if m in texte]
        self.assertEqual(trouves, [])


class Formules(unittest.TestCase):
    def test_trois_formules_sur_un_meme_socle(self):
        f = d.FORMULES
        self.assertEqual(list(f), ['allegee', 'standard', 'full'])
        for cle in f:
            self.assertTrue(set(d.SOCLE) <= set(f[cle].extensions))
            self.assertIn(d.CATCHUP, f[cle].extensions)
            self.assertIn(d.ALKOFLIX, f[cle].extensions)
        self.assertFalse(f['allegee'].rangees_dynamiques)
        self.assertTrue(f['standard'].rangees_dynamiques and f['full'].rangees_dynamiques)
        self.assertEqual(set(f['full'].extensions) - set(f['standard'].extensions), {d.VSTREAM, d.DNS, d.INTRO})

    def test_dns_python_seulement_en_full(self):
        self.assertNotIn(d.DNS, d.FORMULES['allegee'].extensions)
        self.assertNotIn(d.DNS, d.FORMULES['standard'].extensions)
        self.assertIn(d.DNS, d.FORMULES['full'].extensions)

    def test_composants_full_eteints_hors_full(self):
        self.assertEqual(d.a_desactiver(d.FORMULES['standard']), d.PROPRES_FULL)
        self.assertEqual(d.a_desactiver(d.FORMULES['full']), ())

    def test_formule_retenue(self):
        d.FICHIER_FORMULE = os.path.join(tempfile.mkdtemp(dir=SANDBOX), 'x', 'formule')
        self.assertIsNone(d.retenue())
        d.retenir(d.FORMULES['full'])
        self.assertEqual(d.retenue().cle, 'full')
        with open(d.FICHIER_FORMULE, 'w') as f:
            f.write('base')                     # ancienne valeur 1.x : inconnue en 2.0
        self.assertIsNone(d.retenue())


class Parcours(unittest.TestCase):
    """installation.installer : rien n'est remplacé tant que tout n'est pas prêt."""

    def setUp(self):
        noms = ('installer_tout', 'installe', 'noter_etat_avant', 'franciser', 'regler_confort', 'relier_alkoflix',
                'relier_vstream', 'obtenir_pack', 'choisir_fond', 'appliquer_ici', 'nettoyer_paquets_installes',
                'rpc', 'place_libre', 'version_script', 'FICHIER_FORMULE')
        self.vrais = {n: getattr(d, n) for n in noms}
        self.journal, self.messages = [], []
        d.dialog = types.SimpleNamespace(ok=lambda *a: self.messages.append(a[-1]), yesno=lambda *a: True,
                                         select=lambda titre, lignes, **k: self.choix)
        self.choix = 1
        d.FICHIER_FORMULE = os.path.join(tempfile.mkdtemp(dir=SANDBOX), 'formule')
        d.installe = lambda a: a not in d.ANCIENNE_VERSION
        d.place_libre = lambda c: 10 ** 12
        d.version_script = lambda: '2.0.0'
        d.regler_confort = lambda exclues=(): self.journal.append(('confort', tuple(exclues)))
        for nom in ('noter_etat_avant', 'franciser', 'relier_alkoflix', 'nettoyer_paquets_installes'):
            setattr(d, nom, (lambda n: lambda *a, **k: self.journal.append(n))(nom))
        d.relier_vstream = lambda avec: self.journal.append(('vstream', avec))
        d.installer_tout = lambda ids: self.journal.append(('installer', tuple(ids))) or True
        d.obtenir_pack = lambda formule, version: self.journal.append(('pack', formule)) or ('ARCHIVE', {}, CONTENU)
        d.choisir_fond = lambda redemander=True: None
        d.appliquer_ici = lambda archive, formule, version, apres=None: self.journal.append(('appliquer', formule.cle)) or True
        self.rpc = []
        d.rpc = lambda methode, params=None: self.rpc.append((methode, params)) or (
            {} if (params or {}).get('addonid') in d.ANCIENNE_VERSION else {'addon': {'enabled': True}})

    def tearDown(self):
        for nom, valeur in self.vrais.items():
            setattr(d, nom, valeur)

    def test_installation_standard(self):
        d.installer()
        self.assertIn(('pack', 'standard'), self.journal)
        self.assertLess(self.journal.index(('pack', 'standard')), [i for i, j in enumerate(self.journal) if j[0] == 'installer'][0])
        self.assertIn(('appliquer', 'standard'), self.journal)
        self.assertEqual(d.retenue().cle, 'standard')
        self.assertIn('nettoyer_paquets_installes', self.journal)
        self.assertIn(('vstream', False), self.journal)

    def test_obligatoire_absent_rien_d_autre(self):
        d.installer_tout = lambda ids: False
        d.installer()
        self.assertEqual([j for j in self.journal if j != 'noter_etat_avant' and j[0] != 'pack'], [])
        self.assertIsNone(d.retenue())

    def test_pack_introuvable_interface_intacte(self):
        d.obtenir_pack = lambda *a: (_ for _ in ()).throw(M.Refus('Téléchargement impossible.'))
        d.installer()
        self.assertEqual(self.journal, [])   # rien : ni extensions, ni réglages, ni état d'avant
        self.assertIsNone(d.retenue())
        self.assertIn("Rien n'a été modifié", self.messages[-1])

    def test_ancienne_version_installee_refus_sans_rien_toucher(self):
        d.installe = lambda a: a == 'script.dark-prophet'
        d.installer()
        self.assertEqual(self.journal, [])
        self.assertIn('installation de Kodi propre', self.messages[-1])
        self.assertIn("rien de l'ancienne version n'est supprimé", self.messages[-1])

    def test_ancienne_version_desactivee_vue_aussi(self):
        """1.x désactivée : System.HasAddon ne la voit pas forcément, JSON-RPC si ; refus quand même."""
        d.rpc = lambda methode, params=None: {'addon': {'enabled': False}} if (params or {}).get('addonid') == 'repository.dark-prophet' else {}
        d.installer()
        self.assertEqual(self.journal, [])
        self.assertIn('installation de Kodi propre', self.messages[-1])

    def test_dependance_bloquee_apres_installation_interface_intacte(self):
        contenu = dict(CONTENU, bloques=[{'id': d.SKIN, 'versions': ['3.6.2'], 'jusqu_au': '2099-01-01', 'raison': 'test'}])
        d.obtenir_pack = lambda formule, version: ('ARCHIVE', {}, contenu)
        vrai = d.rpc
        d.rpc = lambda m, p=None: ({'addon': {'version': '3.6.2'}} if (p or {}).get('addonid') not in d.ANCIENNE_VERSION else {}) \
            if m == 'Addons.GetAddonDetails' else vrai(m, p)
        d.aujourd_hui = lambda: d.date('2026-12-02')
        try:
            d.installer()
        finally:
            d.aujourd_hui = AUJOURD_HUI
        self.assertFalse(any(isinstance(j, tuple) and j[0] == 'appliquer' for j in self.journal))
        self.assertIn('pose problème', self.messages[-1])

    def test_full_puis_standard_eteint_les_composants_full(self):
        self.choix = 2
        d.installer()
        self.assertIn(('vstream', True), self.journal)
        self.assertTrue(set(d.PROPRES_FULL) <= set(dict([j for j in self.journal if j[0] == 'installer'])['installer']))
        self.rpc[:] = []
        self.choix = 1
        d.installer()
        eteints = {p['addonid'] for m, p in self.rpc if m == 'Addons.SetAddonEnabled' and p['enabled'] is False}
        self.assertEqual(eteints, set(d.PROPRES_FULL))
        self.assertIn(('confort', d.PROPRES_FULL), self.journal)   # pas de réglage d'une extension qu'on vient d'éteindre
        self.assertEqual(d.retenue().cle, 'standard')

    def test_full_vers_standard_sans_pack_rien_n_est_eteint(self):
        self.choix = 2
        d.installer()
        self.rpc[:], self.journal[:] = [], []
        self.choix = 1
        d.obtenir_pack = lambda *a: (_ for _ in ()).throw(M.Refus('Téléchargement impossible.'))
        d.installer()
        self.assertFalse(any(m == 'Addons.SetAddonEnabled' for m, p in self.rpc))
        self.assertNotIn(('vstream', False), self.journal)
        self.assertEqual(self.journal, [])
        self.assertEqual(d.retenue().cle, 'full')

    def test_bascule_interrompue_puis_reprise_note_la_nouvelle_formule(self):
        d.retenir(d.FORMULES['allegee'])
        racine = tempfile.mkdtemp(dir=SANDBOX)
        vrai_racine = d.ADDON_DATA
        d.ADDON_DATA = racine

        def coupure(archive, formule, version, apres=None):
            t = d.dossier_transaction(racine)   # bascule notée puis coupure : transaction en attente
            os.makedirs(t)
            d.noter_etape(t, 'terminee')
            raise d.PackNonApplique('La mise en place des réglages a été interrompue.')
        d.appliquer_ici = coupure
        try:
            with self.assertRaises(d.PackNonApplique):
                d.installer()                                # vers la Standard
            self.assertEqual(d.retenue().cle, 'allegee')     # pas encore : la bascule n'est pas finie
            xbmc_habillage, sys.modules['xbmc'].habillage = sys.modules['xbmc'].habillage, 'skin.estuary'
            d.reprendre_au_demarrage()                       # Kodi redémarre : le service termine la bascule
            sys.modules['xbmc'].habillage = xbmc_habillage
            self.assertEqual(d.retenue().cle, 'standard')
            self.assertFalse(os.path.exists(d.FICHIER_FORMULE + '.visee'))
        finally:
            d.ADDON_DATA = vrai_racine

    def test_echec_avant_bascule_oublie_la_visee(self):
        d.retenir(d.FORMULES['allegee'])
        d.appliquer_ici = lambda *a, **k: (_ for _ in ()).throw(d.PackNonApplique('préparation impossible'))
        with self.assertRaises(d.PackNonApplique):
            d.installer()
        self.assertEqual(d.retenue().cle, 'allegee')
        self.assertFalse(os.path.exists(d.FICHIER_FORMULE + '.visee'))

    def test_annulation_au_choix_de_la_formule(self):
        self.choix = -1
        d.installer()
        self.assertEqual(self.journal, [])


class Coupure(BaseException):
    """Arrêt brutal (courant coupé) : rien ne peut l'intercepter dans le code testé."""


class ChangementInterrompu(unittest.TestCase):
    """Passage Full -> Standard coupé après chaque étape, puis redémarrage (reprise) et contrôle de cohérence."""
    ETAPES = ('obtenir_pack', 'installer_tout', 'choisir_fond', 'activer', 'franciser', 'regler_confort', 'relier_alkoflix',
              'relier_vstream', 'viser', 'appliquer_ici', 'conclure', 'nettoyer_paquets_installes')

    def setUp(self):
        sys.path.insert(0, os.path.join(os.path.dirname(SOURCE), 'generateur'))
        import generer
        self.packs = {f: generer.fabriquer(f) for f in ('standard', 'full')}
        self.noms = ('installer_tout', 'obtenir_pack', 'choisir_fond', 'franciser', 'regler_confort', 'relier_alkoflix',
                     'relier_vstream', 'nettoyer_paquets_installes', 'rpc', 'installe', 'changer_habillage', 'place_libre',
                     'version_script', 'ADDON_DATA', 'SAUVEGARDE', 'FICHIER_FORMULE', 'MARQUEUR_PACK', 'noter_etat_avant',
                     'activer', 'viser', 'appliquer_ici', 'conclure', 'NOS_DONNEES')
        self.vrais = {n: getattr(d, n) for n in self.noms}
        d.dialog = types.SimpleNamespace(ok=lambda *a: None, yesno=lambda *a: True, select=lambda titre, lignes, **k: self.choix)
        self.monde()

    def tearDown(self):
        for nom, valeur in self.vrais.items():
            setattr(d, nom, valeur)
        sys.modules['xbmc'].habillage = SKIN

    def monde(self):
        racine = tempfile.mkdtemp(dir=SANDBOX)
        d.ADDON_DATA, d.NOS_DONNEES = racine, os.path.join(racine, 'script.dark-prophet2')
        d.SAUVEGARDE = os.path.join(d.NOS_DONNEES, 'sauvegarde')
        d.FICHIER_FORMULE = os.path.join(d.NOS_DONNEES, 'formule')
        d.MARQUEUR_PACK = os.path.join(racine, 'script.skinvariables', 'nodes', SKIN, 'dark-prophet2.json')
        self.perso = os.path.join(racine, 'plugin.video.catchuptvandmore', 'settings.xml')
        os.makedirs(os.path.dirname(self.perso))
        with open(self.perso, 'w') as f:
            f.write('<settings><setting id="tf1plus.login">a@exemple.invalid</setting></settings>')
        self.extensions = {'plugin.video.vstream': True, 'plugin.video.tidb': True, 'script.module.dnspython': True}

        def rpc(methode, params=None):
            params = params or {}
            if methode == 'Addons.GetAddonDetails':
                etat = self.extensions.get(params['addonid'])
                return {'addon': {'addonid': params['addonid'], 'enabled': etat}} if etat is not None else {}
            if methode == 'Addons.SetAddonEnabled':
                self.extensions[params['addonid']] = params['enabled']
            if methode == 'Addons.GetAddons':
                return {'addons': [{'addonid': a, 'dependencies': []} for a, e in self.extensions.items() if e]}
            return {}
        d.rpc, d.installe, d.changer_habillage = rpc, lambda a: a not in d.ANCIENNE_VERSION, lambda skin: True
        d.place_libre, d.version_script = lambda c: 10 ** 12, lambda: '2.0.0'
        for nom in ('installer_tout', 'franciser', 'regler_confort', 'relier_alkoflix', 'relier_vstream', 'noter_etat_avant',
                    'nettoyer_paquets_installes'):
            setattr(d, nom, lambda *a, **k: True)
        d.choisir_fond = lambda redemander=True: None
        d.obtenir_pack = lambda formule, version: (zipfile.ZipFile(io.BytesIO(self.packs[formule])), {}, CONTENU)

    def installer(self, cle):
        self.choix = list(d.FORMULES).index(cle)
        d.installer()

    def test_coupure_apres_chaque_etape(self):
        for etape in self.ETAPES:
            with self.subTest(etape=etape):
                for nom in self.noms:
                    if nom not in ('ADDON_DATA', 'SAUVEGARDE', 'FICHIER_FORMULE', 'MARQUEUR_PACK', 'NOS_DONNEES'):
                        setattr(d, nom, self.vrais[nom])
                self.monde()
                self.installer('full')
                self.assertEqual(d.diagnostic(), [])
                vraie = getattr(d, etape)

                def coupe(*a, vraie=vraie, **k):
                    vraie(*a, **k)
                    raise Coupure()
                setattr(d, etape, coupe)
                with self.assertRaises(Coupure):
                    self.installer('standard')
                setattr(d, etape, vraie)
                sys.modules['xbmc'].habillage = 'skin.estuary'   # redémarrage : le service reprend
                if d.transaction_en_attente(d.ADDON_DATA):
                    d.reprendre_au_demarrage()
                sys.modules['xbmc'].habillage = SKIN
                ecarts = d.diagnostic()
                if ecarts:
                    d.reparer()                                   # proposé par le menu
                    self.assertEqual(d.diagnostic(), [], (etape, ecarts))
                with open(self.perso) as f:
                    self.assertIn('a@exemple.invalid', f.read())  # données personnelles jamais touchées

    def test_dependance_utilisee_ailleurs_gardee(self):
        self.installer('full')
        vrai = d.rpc

        def rpc(methode, params=None):
            if methode == 'Addons.GetAddons':
                return {'addons': [{'addonid': 'plugin.video.autre', 'dependencies': [{'addonid': 'script.module.dnspython', 'optional': False}]}]}
            return vrai(methode, params)
        d.rpc = rpc
        self.installer('standard')
        self.assertTrue(self.extensions['script.module.dnspython'])     # utilisé par une autre extension
        self.assertFalse(self.extensions['plugin.video.vstream'])
        self.assertEqual(d.diagnostic(), [])

    def test_full_sans_extension_facultative_coherente(self):
        del self.extensions['plugin.video.tidb']          # TheIntroDB n'a pas pu s'installer : on continue sans
        self.installer('full')
        self.assertEqual(d.diagnostic(), [])               # pas de « Réparer » proposé indéfiniment
        self.extensions['plugin.video.vstream'] = False    # obligatoire de la Full éteint : c'est un écart
        self.assertEqual(d.diagnostic(), ['plugin.video.vstream absent ou éteint'])

    def test_dependance_d_une_extension_gardee_gardee_aussi(self):
        self.installer('full')
        vrai = d.rpc

        def rpc(methode, params=None):
            if methode == 'Addons.GetAddons':   # autre -> vStream -> DNS Python
                allumees = [a for a, e in self.extensions.items() if e] + ['plugin.video.autre']
                deps = {'plugin.video.autre': 'plugin.video.vstream', 'plugin.video.vstream': 'script.module.dnspython'}
                return {'addons': [{'addonid': a, 'dependencies': [{'addonid': deps[a], 'optional': False}] if a in deps else []}
                                   for a in allumees]}
            return vrai(methode, params)
        d.rpc = rpc
        self.installer('standard')
        self.assertTrue(self.extensions['plugin.video.vstream'])        # utilisé par une autre extension
        self.assertTrue(self.extensions['script.module.dnspython'])     # utilisé par vStream, resté allumé
        self.assertFalse(self.extensions['plugin.video.tidb'])

    def test_reinitialiser_sans_sauvegarde_ne_laisse_pas_de_marqueur(self):
        self.installer('full')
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
        d.retenue = lambda: 'standard'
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
for n in ('xbmc', 'xbmcvfs', 'xbmcaddon', 'xbmcgui'):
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
                         'dp.mises_a_jour', 'dp.signature'):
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
