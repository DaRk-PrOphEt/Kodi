# -*- coding: utf-8 -*-
"""Installation des extensions quand le catalogue d'un dépôt est incomplet (cas des icônes
Coal retirées du catalogue alkoFlix le 22/11/2026). Sans Kodi, horloge simulée :

    python3 -I tests/test_extensions_facultatives.py
"""
import os
import shutil
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kodi_factice import SANDBOX, SKIN, default as d   # noqa: E402

xbmc, xbmcgui = sys.modules['xbmc'], sys.modules['xbmcgui']
FACULTATIF, ALKOFLIX, UPNEXT = d.SAISIE, d.ALKOFLIX, d.UPNEXT   # SAISIE : une extension facultative de la 2.0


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
        self.eteintes = set()   # installées mais désactivées (HasAddon vrai, AddonIsEnabled faux, comme Kodi 21.3)
        self.commandes = []

    def rpc(self, methode, params=None):
        if methode == 'Addons.SetAddonEnabled' and params['addonid'] in self.eteintes and params['enabled']:
            self.eteintes.discard(params['addonid'])
            self.installees.add(params['addonid'])
        if methode == 'Addons.GetAddons':
            self.lectures_catalogue += 1
            if not self.lisible:
                return None
            return {'addons': [{'addonid': a} for a in sorted(self.catalogue - self.installees)]}
        return {}

    def condition(self, texte):
        if texte.startswith('System.HasAddon('):
            return texte[16:-1] in self.installees | self.eteintes
        if texte.startswith('System.AddonIsEnabled('):
            return texte[22:-1] in self.installees
        if texte == 'Window.IsVisible(yesnodialog)':
            return self.question is not None
        if texte == 'Window.IsVisible(okdialog)':
            return self.erreur
        return False

    def commande(self, texte):
        self.commandes.append(texte)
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
        self.assertEqual(d.installer_tout((ALKOFLIX, FACULTATIF, UPNEXT)), [FACULTATIF])   # cité à l'utilisateur
        self.assertEqual(k.installees, {SKIN, 'repository.alkoflix', ALKOFLIX, UPNEXT})
        self.assertLess(k.horloge, 120, 'attente de %d s' % k.horloge)
        self.assertEqual(k.messages, [])
        self.assertTrue(any('absent des catalogues' in l and FACULTATIF in l for l in k.journal))
        self.assertTrue(any('facultatif' in l and FACULTATIF in l for l in k.journal))

    def test_vstream_indisponible_ne_bloque_pas_et_est_cite(self):
        """Dépôt de vStream injoignable : ni lui ni vStream ne s'installent ; l'installation continue et seul vStream
        est cité (pas son dépôt)."""
        k = self.kodi(catalogue={ALKOFLIX}, installees={SKIN, 'repository.alkoflix'})
        self.assertEqual(d.installer_tout((ALKOFLIX, d.VSTREAM, d.DNS)), [d.VSTREAM, d.DNS])
        self.assertIn(ALKOFLIX, k.installees)
        self.assertEqual(k.messages, [])
        self.assertLess(k.horloge, 200, 'attente de %d s' % k.horloge)

    def test_extension_eteinte_rallumee_sans_reinstallation(self):
        """Composant de la Full éteint par la 2.0.0 (passage à la Standard) : rallumé, rien n'est téléchargé."""
        k = self.kodi(catalogue=set(), installees={SKIN})
        k.eteintes = {d.VSTREAM, d.INTRO}
        self.assertEqual(d.installer_tout((d.VSTREAM, d.INTRO)), [])
        self.assertTrue({d.VSTREAM, d.INTRO} <= k.installees)
        self.assertFalse(any(c.startswith('InstallAddon(') for c in k.commandes))

    def test_obligatoire_absent_echoue_et_le_dit(self):
        k = self.kodi(catalogue={FACULTATIF}, installees={'repository.alkoflix'})
        self.assertIsNone(d.installer_tout((ALKOFLIX, FACULTATIF)))
        self.assertLess(k.horloge, 400)   # deux essais avec 2 min laissées au catalogue, au lieu de 10 min
        self.assertIn('alkoFlix', k.messages[-1])
        self.assertTrue(any('obligatoire' in l and ALKOFLIX in l for l in k.journal))
        self.assertNotIn(FACULTATIF, k.installees)   # arrêt au premier échec obligatoire

    def test_echec_annonce_par_kodi_reste_un_echec(self):
        k = self.kodi(catalogue={ALKOFLIX}, installees={'repository.alkoflix'}, echecs={ALKOFLIX})
        self.assertIsNone(d.installer_tout((ALKOFLIX,)))
        self.assertTrue(any('échec annoncé' in l for l in k.journal))
        self.assertEqual(len(k.messages), 1)

    def test_extension_au_catalogue_installee(self):
        k = self.kodi(catalogue={FACULTATIF})
        self.assertTrue(d.installer_extension(FACULTATIF))
        self.assertIn(FACULTATIF, k.installees)

    def test_question_tardive_acceptee(self):
        # Kodi met 40 s à poser sa question : l'extension est au catalogue, on attend et on accepte.
        k = self.kodi(catalogue={FACULTATIF}, question_apres=40)
        self.assertTrue(d.installer_extension(FACULTATIF))
        self.assertIn(FACULTATIF, k.installees)
        self.assertTrue(any('lente ou silencieuse' in l for l in k.journal))

    def test_installation_silencieuse_obligatoire_pas_abandonnee(self):
        # Aucune question, l'extension (au catalogue) arrive au bout de 3 minutes.
        k = self.kodi(catalogue={ALKOFLIX}, installees={'repository.alkoflix'}, silencieuse_apres=180)
        self.assertEqual(d.installer_tout((ALKOFLIX,)), [])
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
        self.assertEqual(d.installer_tout((SKIN,)), [])
        self.assertIn(SKIN, k.installees)
        self.assertEqual(k.messages, [])

    def test_obligatoire_absent_attend_deux_minutes_par_essai(self):
        k = self.kodi(catalogue=set(), installees={'repository.alkoflix'})
        self.assertIsNone(d.installer_tout((ALKOFLIX,)))
        self.assertGreaterEqual(k.horloge, 2 * d.ATTENTE_CATALOGUE_OBLIGATOIRE)
        self.assertLess(k.horloge, 400)

    def test_facultatif_absent_moins_de_90_s(self):
        k = self.kodi(catalogue={UPNEXT})
        self.assertEqual(d.installer_tout((FACULTATIF,)), [FACULTATIF])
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
        self.assertIs(d.au_catalogue(FACULTATIF), False)
        k.lisible = False
        self.assertIsNone(d.au_catalogue(FACULTATIF))
        d.rpc = lambda *a, **k: {'addons': []}
        self.assertIsNone(d.au_catalogue(FACULTATIF))


# 2.0 : la classe RepliIcones (repli des icônes Coal vers celles d'alkoFlix) est supprimée avec ce repli :
# la 2.0 n'utilise plus que des icônes locales.


if __name__ == '__main__':
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
