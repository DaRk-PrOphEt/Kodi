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
ICONES, ALKOFLIX, UPNEXT = d.ICONES, d.ALKOFLIX, d.UPNEXT


class FauxKodi:
    """Kodi simulé : InstallAddon ne pose la question que si l'extension est au catalogue."""

    def __init__(self, catalogue, installees=(), echecs=()):
        self.catalogue, self.installees, self.echecs = set(catalogue), set(installees), set(echecs)
        self.horloge, self.question, self.erreur, self.journal, self.messages = 0.0, None, False, [], []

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
            if addon_id in self.catalogue:   # sinon Kodi ne dit rien (CAddonInstaller::InstallModal)
                self.question = addon_id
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
        return False


class CatalogueIncomplet(unittest.TestCase):

    def setUp(self):
        self.vrais = {n: getattr(d, n) for n in ('dialog', 'rpc', 'log')}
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
        d.rpc = lambda *a, **k: {}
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

    def test_obligatoire_absent_echoue_vite_et_le_dit(self):
        k = self.kodi(catalogue={ICONES}, installees={'repository.alkoflix'})
        self.assertFalse(d.installer_tout((ALKOFLIX, ICONES)))
        self.assertLess(k.horloge, 120)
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

    def test_question_tardive_toujours_acceptee(self):
        k = self.kodi(catalogue=set())
        commande = k.commande

        def lent(texte):   # Kodi met 10 s à trouver l'extension
            if texte.startswith('InstallAddon('):
                k.attente(10)
                k.catalogue.add(ICONES)
            commande(texte)
        xbmc.executebuiltin = lambda c, *_: lent(c)
        self.assertTrue(d.installer_extension(ICONES))


if __name__ == '__main__':
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
