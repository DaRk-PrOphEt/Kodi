# -*- coding: utf-8 -*-
"""Profil unique (1.18) : regroupement d'une installation à deux profils et retour, sans Kodi.

    python3 -I tests/test_profil_unique.py

Règles vérifiées : l'ancien profil « Catch-up TV » n'est jamais modifié ; les réglages Catch-up
du profil principal ne sont jamais écrasés ; le retour ne remet que l'interface et ne touche pas
aux données créées depuis le regroupement.
"""
import hashlib
import json
import os
import shutil
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kodi_factice import SANDBOX, SKIN, default as d   # noqa: E402

xbmc = sys.modules['xbmc']
CATCHUP = d.CATCHUP


def ecrire(chemin, texte):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, 'w', encoding='utf-8') as f:
        f.write(texte)


def lire(chemin):
    with open(chemin, encoding='utf-8') as f:
        return f.read()


def empreinte(dossier):
    res = {}
    for racine, _, fichiers in os.walk(dossier):
        for nom in fichiers:
            chemin = os.path.join(racine, nom)
            with open(chemin, 'rb') as f:
                res[os.path.relpath(chemin, dossier)] = hashlib.md5(f.read()).hexdigest()
    return res


class FauxAddon:
    """xbmcaddon.Addon(CATCHUP) : réglages en mémoire, comme Kodi."""
    reglages = {}

    def __init__(self, addon_id):
        assert addon_id == CATCHUP

    def getSetting(self, cle):
        return FauxAddon.reglages.get(cle, '')

    def setSetting(self, cle, valeur):
        FauxAddon.reglages[cle] = valeur


class Base(unittest.TestCase):
    NOMS = ('profils', 'insister', 'retour_accueil', 'hors_de_l_habillage', 'dialog', 'annoncer', 'MAITRE', 'ADDON_DATA',
            'FICHIER_PROFIL_UNIQUE', 'SAUVEGARDE_DEUX_PROFILS', 'SAUVEGARDE', 'activer_ecran_de_choix', 'desactiver_ecran_de_choix')

    def setUp(self):
        self.vrais = {n: getattr(d, n) for n in self.NOMS}
        self.vrai_addon = getattr(d.xbmcaddon, 'Addon', None)
        self.racine = os.path.join(SANDBOX, 'pu-%s' % self._testMethodName)
        shutil.rmtree(self.racine, ignore_errors=True)
        d.MAITRE = os.path.join(self.racine, 'maitre')
        d.ADDON_DATA = os.path.join(d.MAITRE, 'addon_data')
        d.SAUVEGARDE = os.path.join(d.ADDON_DATA, 'script.dark-prophet', 'sauvegarde')
        d.FICHIER_PROFIL_UNIQUE = os.path.join(d.ADDON_DATA, 'script.dark-prophet', 'profil_unique.json')
        d.SAUVEGARDE_DEUX_PROFILS = os.path.join(d.ADDON_DATA, 'script.dark-prophet', 'avant-profil-unique')
        # Deux profils, comme une installation 1.17.x avec Catch-up TV.
        ecrire(os.path.join(d.MAITRE, 'profiles.xml'),
               '<profiles><profile><id>0</id><name>alkoFlix</name><directory>special://masterprofile/</directory></profile>'
               '<profile><id>1</id><name>Catch-up TV</name><directory>profiles/Catch-up TV/</directory></profile></profiles>')
        self.ancien = os.path.join(d.MAITRE, 'profiles', 'Catch-up TV')
        ecrire(os.path.join(self.ancien, 'addon_data', CATCHUP, 'settings.xml'),
               '<settings version="2"><setting id="tf1.login">ancien@exemple.invalid</setting>'
               '<setting id="tf1.password">mdp-ancien</setting><setting id="france.login">france@exemple.invalid</setting>'
               '<setting id="qualite" default="true">auto</setting><setting id="vide"></setting></settings>')
        ecrire(os.path.join(self.ancien, 'addon_data', CATCHUP, 'favourites.json'), '{"ancien": 1}')
        ecrire(os.path.join(self.ancien, 'addon_data', CATCHUP, 'cache', 'jeton.json'), '{"x": 1}')
        ecrire(os.path.join(self.ancien, 'addon_data', SKIN, 'settings.xml'), '<settings><setting id="a">ancien profil</setting></settings>')
        # Interface actuelle du profil principal (celle des deux profils).
        ecrire(os.path.join(d.ADDON_DATA, SKIN, 'settings.xml'), '<settings version="2"><setting id="optionstiles.03.include">Custom</setting></settings>')
        ecrire(os.path.join(d.ADDON_DATA, 'script.skinvariables', 'nodes', SKIN, 'x.json'), '{"deux": "profils"}')
        self.avant_ancien = empreinte(self.ancien)
        FauxAddon.reglages = {'tf1.login': 'principal@exemple.invalid'}   # déjà saisi dans le principal : à garder
        d.xbmcaddon.Addon = FauxAddon
        d.profils = lambda: ['alkoFlix', 'Catch-up TV']
        d.insister = lambda action, *a: action(*a)
        d.retour_accueil = lambda: None
        self.ecran = {'actif': True, 'reussit': True}
        d.desactiver_ecran_de_choix = lambda: self.ecran['reussit'] and not self.ecran.update(actif=False)
        d.activer_ecran_de_choix = lambda: self.ecran['reussit'] and not self.ecran.update(actif=True)
        d.hors_de_l_habillage = lambda action: action() or True
        self.questions, self.messages, self.reponses = [], [], []
        d.dialog = types.SimpleNamespace(yesno=self.repondre, ok=lambda *a: self.messages.append(a[-1]))
        d.annoncer = lambda texte: self.messages.append(texte)

    def tearDown(self):
        for nom, valeur in self.vrais.items():
            setattr(d, nom, valeur)
        if self.vrai_addon is None:
            del d.xbmcaddon.Addon
        else:
            d.xbmcaddon.Addon = self.vrai_addon
        self.assertEqual(empreinte(self.ancien), self.avant_ancien, "l'ancien profil a été modifié")

    def repondre(self, *a):
        self.questions.append(a[-1])
        return self.reponses.pop(0)

    def poser_nouvelle_interface(self):
        ecrire(os.path.join(d.ADDON_DATA, SKIN, 'settings.xml'), '<settings version="2"><setting id="optionstiles.03.include">SystemInfo</setting></settings>')
        ecrire(os.path.join(d.ADDON_DATA, 'script.skinvariables', 'nodes', SKIN, 'x.json'), '{"profil": "unique"}')


class Regroupement(Base):

    def test_deux_profils_puis_regroupe(self):
        self.assertTrue(d.deux_profils())
        d.preparer_profil_unique()
        self.poser_nouvelle_interface()
        self.assertTrue(d.terminer_profil_unique())
        self.assertFalse(d.deux_profils())
        self.assertTrue(d.profil_unique_en_place())
        self.assertFalse(self.ecran['actif'])

    def test_sans_second_profil_rien_a_faire(self):
        d.profils = lambda: ['Master user']
        self.assertTrue(d.accepter_profil_unique())
        self.assertEqual(self.questions, [])
        d.preparer_profil_unique()
        self.assertFalse(os.path.exists(d.SAUVEGARDE_DEUX_PROFILS))
        self.assertIsNone(d.terminer_profil_unique())
        self.assertFalse(d.profil_unique_en_place())

    def test_question_posee_une_fois_et_refus_respecte(self):
        self.reponses = [False]
        self.assertFalse(d.accepter_profil_unique())
        self.assertIn('gardé tel quel', self.questions[0])

    def test_reglages_catchup_jamais_ecrases(self):
        d.preparer_profil_unique()
        self.assertEqual(FauxAddon.reglages['tf1.login'], 'principal@exemple.invalid')   # déjà là : gardé
        self.assertEqual(FauxAddon.reglages['tf1.password'], 'mdp-ancien')               # manquait : repris
        self.assertEqual(FauxAddon.reglages['france.login'], 'france@exemple.invalid')
        self.assertNotIn('qualite', FauxAddon.reglages)   # valeur par défaut : rien à reprendre
        self.assertNotIn('vide', FauxAddon.reglages)

    def test_fichiers_catchup_copies_seulement_s_ils_manquent(self):
        cible = os.path.join(d.ADDON_DATA, CATCHUP)
        ecrire(os.path.join(cible, 'favourites.json'), '{"principal": 1}')
        d.preparer_profil_unique()
        self.assertEqual(json.loads(lire(os.path.join(cible, 'favourites.json'))), {'principal': 1})
        self.assertEqual(json.loads(lire(os.path.join(cible, 'cache', 'jeton.json'))), {'x': 1})
        self.assertFalse(os.path.exists(os.path.join(cible, 'settings.xml')))   # les réglages passent par Kodi

    def test_dossier_de_l_ancien_profil_introuvable(self):
        vrai = d.dossier_du_profil
        d.dossier_du_profil = lambda nom: None
        try:
            self.assertEqual(d.copier_reglages_catchup(), 0)
        finally:
            d.dossier_du_profil = vrai

    def test_sauvegarde_faite_une_seule_fois(self):
        d.preparer_profil_unique()
        premiere = empreinte(d.SAUVEGARDE_DEUX_PROFILS)
        self.poser_nouvelle_interface()          # pack posé, puis coupure avant la fin
        d.preparer_profil_unique()               # nouvelle tentative : la sauvegarde d'avant reste celle des deux profils
        self.assertEqual(empreinte(d.SAUVEGARDE_DEUX_PROFILS), premiere)
        self.assertIn('Custom', lire(os.path.join(d.SAUVEGARDE_DEUX_PROFILS, SKIN, 'settings.xml')))

    def test_ecran_de_choix_non_retire_signale(self):
        self.ecran['reussit'] = False
        d.preparer_profil_unique()
        self.assertFalse(d.terminer_profil_unique())
        self.assertTrue(d.profil_unique_en_place())   # noté : le retour reste possible


class Retour(Base):

    def regrouper(self):
        d.preparer_profil_unique()
        self.poser_nouvelle_interface()
        d.terminer_profil_unique()

    def test_retour_remet_l_interface_et_l_ecran(self):
        self.regrouper()
        self.reponses = [True]
        d.revenir_aux_deux_profils()
        self.assertIn('Custom', lire(os.path.join(d.ADDON_DATA, SKIN, 'settings.xml')))
        self.assertEqual(json.loads(lire(os.path.join(d.ADDON_DATA, 'script.skinvariables', 'nodes', SKIN, 'x.json'))), {'deux': 'profils'})
        self.assertTrue(self.ecran['actif'])
        self.assertFalse(d.profil_unique_en_place())
        self.assertFalse(os.path.exists(d.SAUVEGARDE_DEUX_PROFILS))
        self.assertTrue(d.deux_profils())

    def test_retour_ne_touche_pas_aux_donnees_creees_depuis(self):
        self.regrouper()
        cible = os.path.join(d.ADDON_DATA, CATCHUP)
        ecrire(os.path.join(cible, 'favourites.json'), '{"ajoute apres": 1}')
        FauxAddon.reglages['m6.login'] = 'nouveau@exemple.invalid'
        alko = os.path.join(d.ADDON_DATA, d.ALKOFLIX, 'watched.db')
        ecrire(alko, 'progression')
        self.reponses = [True]
        d.revenir_aux_deux_profils()
        self.assertEqual(json.loads(lire(os.path.join(cible, 'favourites.json'))), {'ajoute apres': 1})
        self.assertEqual(FauxAddon.reglages['m6.login'], 'nouveau@exemple.invalid')
        self.assertEqual(lire(alko), 'progression')

    def test_retour_refuse_rien_ne_change(self):
        self.regrouper()
        self.reponses = [False]
        d.revenir_aux_deux_profils()
        self.assertTrue(d.profil_unique_en_place())
        self.assertIn('SystemInfo', lire(os.path.join(d.ADDON_DATA, SKIN, 'settings.xml')))

    def test_ecran_non_remis_le_retour_reste_possible(self):
        self.regrouper()
        self.ecran['reussit'] = False
        self.reponses = [True]
        d.revenir_aux_deux_profils()
        self.assertTrue(d.profil_unique_en_place())
        self.assertTrue(os.path.isdir(d.SAUVEGARDE_DEUX_PROFILS))
        self.assertIn('écran de choix', self.messages[-1])

    def test_sans_sauvegarde_rien_ne_change(self):
        self.regrouper()
        shutil.rmtree(d.SAUVEGARDE_DEUX_PROFILS)
        self.reponses = [True]
        d.revenir_aux_deux_profils()
        self.assertIn('introuvable', self.messages[-1])
        self.assertIn('SystemInfo', lire(os.path.join(d.ADDON_DATA, SKIN, 'settings.xml')))


class Menu(Base):

    def entrees(self):
        vu = []
        d.dialog = types.SimpleNamespace(select=lambda titre, lignes: vu.extend(lignes) or -1)
        vrais = {n: getattr(d, n) for n in ('lever_verrou_profils', 'oublier_jeton', 'retirer_lumio', 'reprendre_au_lancement',
                                            'dans_le_profil_principal', 'installe')}
        for n in vrais:
            setattr(d, n, lambda *a: None)
        d.dans_le_profil_principal = lambda: True
        d.installe = lambda a: True
        xbmc.getSkinDir = lambda: SKIN
        try:
            d.menu()
        finally:
            for n, v in vrais.items():
                setattr(d, n, v)
        return vu

    def test_plus_de_formule_a_deux_profils(self):
        lignes = self.entrees()
        self.assertFalse([l for l in lignes if 'Catch-up TV' in l and l.startswith('Formule alkoFlix +')])
        self.assertNotIn('Ajouter Catch-up TV à mon installation', lignes)
        self.assertNotIn('Revenir aux deux profils', lignes)

    def test_retour_propose_apres_regroupement(self):
        d.preparer_profil_unique()
        d.terminer_profil_unique()
        self.assertIn('Revenir aux deux profils', self.entrees())


class MiseAJour(Base):

    def test_refus_du_regroupement_rien_n_est_installe(self):
        appels = []
        vrais = {n: getattr(d, n) for n in ('installer_tout', 'choisir_version')}
        d.installer_tout = lambda ids: appels.append(ids) or True
        d.choisir_version = lambda *a, **k: 'complet'
        self.reponses = [True, False]   # mettre à jour : oui ; regrouper : non
        try:
            d.mettre_a_jour()
        finally:
            for n, v in vrais.items():
                setattr(d, n, v)
        self.assertEqual(appels, [])
        self.assertFalse(os.path.exists(d.SAUVEGARDE_DEUX_PROFILS))

    def test_mise_a_jour_installe_catchup(self):
        ids = []
        vrais = {n: getattr(d, n) for n in ('installer_tout', 'choisir_version')}
        d.installer_tout = lambda liste: ids.extend(liste) or False
        d.choisir_version = lambda *a, **k: 'complet'
        self.reponses = [True, True]
        try:
            d.mettre_a_jour()
        finally:
            for n, v in vrais.items():
                setattr(d, n, v)
        self.assertIn(CATCHUP, ids)


if __name__ == '__main__':
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
