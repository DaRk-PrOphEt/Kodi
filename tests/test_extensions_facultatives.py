# -*- coding: utf-8 -*-
"""Installation des extensions quand le catalogue d'un dépôt est incomplet (cas des icônes
Coal retirées du catalogue alkoFlix le 22/11/2026). Sans Kodi, horloge simulée :

    python3 -I tests/test_extensions_facultatives.py
"""
import json
import os
import shutil
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kodi_factice import SANDBOX, SKIN, default as d   # noqa: E402

xbmc, xbmcgui = sys.modules['xbmc'], sys.modules['xbmcgui']
ICONES, ALKOFLIX, UPNEXT = d.ICONES, d.ALKOFLIX, d.UPNEXT


class FauxKodi:
    """Kodi simulé : InstallAddon ne pose la question que si l'extension est au catalogue."""

    def __init__(self, catalogue, installees=(), echecs=(), lisible=True, question_apres=0, silencieuse_apres=None):
        # catalogue : ce que les dépôts proposent (Kodi en propose toujours d'autres : « autre.extension »).
        # lisible=False : Addons.GetAddons ne rend rien d'exploitable.
        # question_apres : secondes avant que Kodi pose sa question (appareil lent).
        # silencieuse_apres : l'extension arrive au bout de ces secondes SANS question.
        self.catalogue, self.installees, self.echecs = set(catalogue) | {'autre.extension'}, set(installees), set(echecs)
        self.lisible, self.question_apres, self.silencieuse_apres = lisible, question_apres, silencieuse_apres
        self.horloge, self.question, self.erreur, self.journal, self.messages = 0.0, None, False, [], []
        self.evenements, self.lectures_catalogue = [], 0

    def rpc(self, methode, params=None):
        if methode == 'Addons.GetAddons':
            self.lectures_catalogue += 1
            if not self.lisible:
                return None
            return {'addons': [{'addonid': a} for a in sorted(self.catalogue - self.installees)]}
        return {}

    def condition(self, texte):
        if texte.startswith('System.HasAddon('):
            return texte[16:-1] in self.installees
        if texte == 'Window.IsVisible(yesnodialog)':
            return self.question is not None
        if texte == 'Window.IsVisible(okdialog)':
            return self.erreur
        return False

    def commande(self, texte):
        if texte.startswith('InstallAddon('):
            addon_id = texte[13:-1]
            if self.silencieuse_apres is not None:
                self.evenements.append((self.horloge + self.silencieuse_apres, lambda: self.installees.add(addon_id)))
            elif addon_id in self.catalogue:   # sinon Kodi ne dit rien (CAddonInstaller::InstallModal)
                self.evenements.append((self.horloge + self.question_apres, lambda: setattr(self, 'question', addon_id)))
                self.attente(0)
        elif texte == 'SendClick(%d)' % d.BOUTON_OUI and self.question:
            if self.question in self.echecs:
                self.erreur = True
            else:
                self.installees.add(self.question)
            self.question = None
        elif texte == 'Dialog.Close(okdialog)':
            self.erreur = False

    def attente(self, secondes):
        self.horloge += secondes
        for evenement in [e for e in self.evenements if e[0] <= self.horloge]:
            self.evenements.remove(evenement)
            evenement[1]()
        return False


class CatalogueIncomplet(unittest.TestCase):

    def setUp(self):
        self.vrais = {n: getattr(d, n) for n in ('dialog', 'rpc', 'log', 'installe')}
        self.vrais_xbmc = {n: getattr(xbmc, n, None) for n in ('getCondVisibility', 'executebuiltin', 'sleep', 'Monitor')}
        self.vrai_progres = getattr(xbmcgui, 'DialogProgressBG', None)

    def tearDown(self):
        for nom, valeur in self.vrais.items():
            setattr(d, nom, valeur)
        for nom, valeur in self.vrais_xbmc.items():
            setattr(xbmc, nom, valeur)
        xbmcgui.DialogProgressBG = self.vrai_progres

    def kodi(self, *a, **k):
        k_ = FauxKodi(*a, **k)
        xbmc.getCondVisibility = k_.condition
        xbmc.executebuiltin = lambda c, *_: k_.commande(c)
        xbmc.sleep = lambda ms: k_.attente(ms / 1000.0)
        xbmc.Monitor = lambda: types.SimpleNamespace(waitForAbort=k_.attente)
        xbmcgui.DialogProgressBG = type('P', (), {'create': lambda *a: None, 'update': lambda *a: None,
                                                  'close': lambda *a: None})
        d.rpc = k_.rpc
        d.log = k_.journal.append
        d.dialog = types.SimpleNamespace(ok=lambda *a: k_.messages.append(a[-1]))
        return k_

    def test_facultatif_absent_ne_bloque_pas(self):
        k = self.kodi(catalogue={ALKOFLIX, UPNEXT}, installees={SKIN, 'repository.alkoflix'})
        self.assertTrue(d.installer_tout((ALKOFLIX, ICONES, UPNEXT)))
        self.assertEqual(k.installees, {SKIN, 'repository.alkoflix', ALKOFLIX, UPNEXT})
        self.assertLess(k.horloge, 120, 'attente de %d s' % k.horloge)
        self.assertEqual(k.messages, [])
        self.assertTrue(any('absent des catalogues' in l and ICONES in l for l in k.journal))
        self.assertTrue(any('facultatif' in l and ICONES in l for l in k.journal))

    def test_obligatoire_absent_echoue_et_le_dit(self):
        k = self.kodi(catalogue={ICONES}, installees={'repository.alkoflix'})
        self.assertFalse(d.installer_tout((ALKOFLIX, ICONES)))
        self.assertLess(k.horloge, 400)   # deux essais avec 2 min laissées au catalogue, au lieu de 10 min
        self.assertIn('alkoFlix', k.messages[-1])
        self.assertTrue(any('obligatoire' in l and ALKOFLIX in l for l in k.journal))
        self.assertNotIn(ICONES, k.installees)   # arrêt au premier échec obligatoire

    def test_echec_annonce_par_kodi_reste_un_echec(self):
        k = self.kodi(catalogue={ALKOFLIX}, installees={'repository.alkoflix'}, echecs={ALKOFLIX})
        self.assertFalse(d.installer_tout((ALKOFLIX,)))
        self.assertTrue(any('échec annoncé' in l for l in k.journal))
        self.assertEqual(len(k.messages), 1)

    def test_extension_au_catalogue_installee(self):
        k = self.kodi(catalogue={ICONES})
        self.assertTrue(d.installer_extension(ICONES))
        self.assertIn(ICONES, k.installees)

    def test_question_tardive_acceptee(self):
        # Kodi met 40 s à poser sa question : l'extension est au catalogue, on attend et on accepte.
        k = self.kodi(catalogue={ICONES}, question_apres=40)
        self.assertTrue(d.installer_extension(ICONES))
        self.assertIn(ICONES, k.installees)
        self.assertTrue(any('lente ou silencieuse' in l for l in k.journal))

    def test_installation_silencieuse_obligatoire_pas_abandonnee(self):
        # Aucune question, l'extension (au catalogue) arrive au bout de 3 minutes.
        k = self.kodi(catalogue={ALKOFLIX}, installees={'repository.alkoflix'}, silencieuse_apres=180)
        self.assertTrue(d.installer_tout((ALKOFLIX,)))
        self.assertIn(ALKOFLIX, k.installees)
        self.assertGreaterEqual(k.horloge, 180)
        self.assertEqual(k.messages, [])

    def test_catalogue_illisible_on_attend_comme_avant(self):
        # Kodi ne rend pas sa liste : l'absence n'est pas établie, pas d'abandon rapide.
        k = self.kodi(catalogue=set(), lisible=False)
        self.assertFalse(d.installer_extension(ALKOFLIX))
        self.assertGreaterEqual(k.horloge, 300)
        self.assertFalse(any('absent des catalogues' in l for l in k.journal))
        self.assertTrue(any('cinq minutes' in l for l in k.journal))

    def test_obligatoire_catalogue_en_retard_installe(self):
        # Dépôt tout juste installé : son catalogue n'arrive qu'au bout de 60 s.
        k = self.kodi(catalogue=set(), installees={'repository.jurialmunkey'})
        k.evenements.append((60, lambda: k.catalogue.add(SKIN)))
        self.assertTrue(d.installer_tout((SKIN,)))
        self.assertIn(SKIN, k.installees)
        self.assertEqual(k.messages, [])

    def test_obligatoire_absent_attend_deux_minutes_par_essai(self):
        k = self.kodi(catalogue=set(), installees={'repository.alkoflix'})
        self.assertFalse(d.installer_tout((ALKOFLIX,)))
        self.assertGreaterEqual(k.horloge, 2 * d.ATTENTE_CATALOGUE_OBLIGATOIRE)
        self.assertLess(k.horloge, 400)

    def test_facultatif_absent_moins_de_90_s(self):
        k = self.kodi(catalogue={UPNEXT})
        self.assertTrue(d.installer_tout((ICONES,)))
        self.assertLess(k.horloge, 90, 'attente de %d s' % k.horloge)

    def test_question_etrangere_tardive_refusee(self):
        # Installation silencieuse de 3 min ; à 90 s, une autre question (« basculer ? ») s'affiche.
        k = self.kodi(catalogue={UPNEXT}, silencieuse_apres=180)
        k.evenements.append((90, lambda: setattr(k, 'question', 'autre')))
        clics = []
        commande = k.commande
        xbmc.executebuiltin = lambda c, *_: (clics.append(c) if c.startswith('SendClick') else None, commande(c))
        self.assertTrue(d.installer_extension(UPNEXT))
        self.assertEqual(clics, [])

    def test_demande_seulement_quand_le_catalogue_la_propose(self):
        # Reproduit au banc le 30/11 : catalogue arrivé 20 s après la relecture des dépôts. Une demande faite
        # avant ne lance rien ; elle doit partir une seule fois, quand l'extension est proposée.
        k = self.kodi(catalogue=set())
        k.evenements.append((10, lambda: k.catalogue.add(ALKOFLIX)))
        demandes = []
        commande = k.commande
        xbmc.executebuiltin = lambda c, *_: (demandes.append(k.horloge) if c.startswith('InstallAddon') else None, commande(c))
        self.assertTrue(d.installer_extension(ALKOFLIX))
        self.assertEqual(len(demandes), 1)
        self.assertGreaterEqual(demandes[0], 10)
        self.assertLess(k.horloge, 60)

    def test_au_catalogue(self):
        k = self.kodi(catalogue={UPNEXT})
        self.assertIs(d.au_catalogue(UPNEXT), True)
        self.assertIs(d.au_catalogue(ICONES), False)
        k.lisible = False
        self.assertIsNone(d.au_catalogue(ICONES))
        d.rpc = lambda *a, **k: {'addons': []}
        self.assertIsNone(d.au_catalogue(ICONES))


ALKO = os.path.join(SANDBOX, 'home', 'addons', ALKOFLIX, 'resources', 'skins', 'Default')
REGLAGES = ('<settings version="2">'
            '<setting id="a.icon">image://special%3a%2f%2fhome%2faddons%2fresource.images.alkodicons.coal'
            '%2fresources%2fskins%2fDefault%2fmedia%2fmovies.png/</setting>'
            '<setting id="b.icon">image://special%3a%2f%2fhome%2faddons%2fresource.images.alkodicons.coal'
            '%2fresources%2fskins%2fDefault%2fmedia%2finconnue.png/</setting></settings>')
NOEUD = [{'icon': 'special://home/addons/resource.images.alkodicons.coal/resources/skins/Default/media/tv.png'},
         {'path': 'plugin://plugin.video.alkoflix/?iconImage=special%3A%2F%2Fhome%2Faddons%2Fresource.images.alkodicons.coal'
                  '%2Fresources%2Fskins%2FDefault%2FIcones+de+menu%2Frecherche.png&x=1'}]


class RepliIcones(unittest.TestCase):

    def setUp(self):
        self.vrai_installe = d.installe
        self.racine = os.path.join(SANDBOX, 'repli')
        shutil.rmtree(self.racine, ignore_errors=True)
        os.makedirs(os.path.join(self.racine, SKIN))
        os.makedirs(os.path.join(self.racine, 'script.skinvariables', 'nodes', SKIN))
        with open(os.path.join(self.racine, SKIN, 'settings.xml'), 'w', encoding='utf-8') as f:
            f.write(REGLAGES)
        with open(os.path.join(self.racine, 'script.skinvariables', 'nodes', SKIN, 'x.json'), 'w', encoding='utf-8') as f:
            json.dump(NOEUD, f)
        for relatif in ('media/movies.png', 'media/tv.png', 'Icones de menu/recherche.png'):
            os.makedirs(os.path.dirname(os.path.join(ALKO, relatif)), exist_ok=True)
            open(os.path.join(ALKO, relatif), 'wb').close()

    def tearDown(self):
        d.installe = self.vrai_installe

    def lire(self):
        with open(os.path.join(self.racine, SKIN, 'settings.xml'), encoding='utf-8') as f:
            reglages = f.read()
        with open(os.path.join(self.racine, 'script.skinvariables', 'nodes', SKIN, 'x.json'), encoding='utf-8') as f:
            return reglages, json.load(f)

    def test_coal_absent_icones_d_alkoflix(self):
        d.installe = lambda a: a == ALKOFLIX
        d.replier_icones(self.racine)
        reglages, noeud = self.lire()
        self.assertIn('addons%2fplugin.video.alkoflix%2fresources%2fskins%2fDefault%2fmedia%2fmovies.png', reglages)
        # Pas d'équivalent chez alkoFlix : laissée telle quelle.
        self.assertIn('alkodicons.coal%2fresources%2fskins%2fDefault%2fmedia%2finconnue.png', reglages)
        self.assertEqual(noeud[0]['icon'], 'special://home/addons/plugin.video.alkoflix/resources/skins/Default/media/tv.png')
        self.assertIn('Faddons%2Fplugin.video.alkoflix%2Fresources', noeud[1]['path'])
        self.assertTrue(noeud[1]['path'].endswith('&x=1'))

    def test_coal_installe_rien_ne_change(self):
        d.installe = lambda a: True
        d.replier_icones(self.racine)
        self.assertEqual(self.lire(), (REGLAGES, NOEUD))

    def test_pourcent_isole_ne_bloque_pas(self):
        d.installe = lambda a: a == ALKOFLIX
        chemin = os.path.join(self.racine, SKIN, 'settings.xml')
        with open(chemin, 'w', encoding='utf-8') as f:
            f.write('<s>special://home/addons/resource.images.alkodicons.coal/media/100%zz.png</s>')
        d.replier_icones(self.racine)   # doit se terminer
        with open(chemin, encoding='utf-8') as f:
            self.assertIn('alkodicons.coal', f.read())

    def test_fichier_illisible_sans_exception(self):
        d.installe = lambda a: a == ALKOFLIX
        with open(os.path.join(self.racine, SKIN, 'settings.xml'), 'wb') as f:
            f.write(b'\xff\xfe pas de l UTF-8 alkodicons.coal')
        d.replier_icones(self.racine)
        with open(os.path.join(self.racine, 'script.skinvariables', 'nodes', SKIN, 'x.json'), encoding='utf-8') as f:
            noeud = json.load(f)
        self.assertIn('plugin.video.alkoflix', noeud[0]['icon'])   # les autres fichiers sont traités
        self.assertFalse([n for n in os.listdir(os.path.join(self.racine, SKIN)) if n.endswith('.tmp')])

    def test_sans_alkoflix_rien_ne_change(self):
        d.installe = lambda a: False
        d.replier_icones(self.racine)
        self.assertEqual(self.lire(), (REGLAGES, NOEUD))

if __name__ == '__main__':
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
