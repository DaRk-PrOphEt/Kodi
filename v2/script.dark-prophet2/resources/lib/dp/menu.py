# -*- coding: utf-8 -*-
"""Menu principal. Les actions sont désignées par nom de module et de fonction, résolues au moment du choix :
un module n'est importé que si son action est choisie."""
import importlib

import xbmcgui

from dp import constantes as C
from dp import formules
from dp import kodi
from dp import transactions


def entrees(ecarts=(), nouvelle=None, manquantes=()):
    formule = formules.retenue()
    lignes = [('Réparer l\'installation (incohérence détectée)', 'installation', 'reparer')] if ecarts else []
    if formules.a_migrer(formule):
        lignes.append(('Passer à la version unique de DaRk-PrOphEt', 'installation', 'migrer'))
    elif nouvelle and not ecarts:
        lignes.append(('Installer la nouvelle interface (%s)' % nouvelle, 'installation', 'mettre_a_jour'))
    if formule is None:
        lignes.append(('Installer DaRk-PrOphEt', 'installation', 'installer'))
    elif not formules.a_migrer(formule):
        if manquantes:
            lignes.append(('Installer les extensions manquantes (%d)' % len(manquantes), 'installation', 'completer'))
        if not ecarts:
            lignes.append(("Réinstaller l'interface", 'installation', 'reparer'))
        from dp import jaquettes
        active = jaquettes.actif(C.ADDON_DATA)
        if not ecarts and jaquettes.ancienne(C.ADDON_DATA):
            lignes.append(('Actualiser l’accueil • Diffuseurs', 'jaquettes', 'actualiser'))
        if not ecarts or active:
            mode = 'Jaquettes' if active else 'Classique'
            lignes.append(('Présentation • ' + mode, 'jaquettes', 'choisir'))
        if C.FONDS:
            lignes.append(("Changer le fond d'écran", 'interface', 'changer_fond'))
    lignes += [('Mes identifiants Catch-up TV', 'catchup', 'identifiants'),
               ('Diagnostic', 'diagnostic', 'afficher'),
               ('Nettoyer Kodi', 'stockage', 'nettoyer'),
               ('Réinitialiser les réglages', 'installation', 'reinitialiser')]
    return lignes


def afficher():
    """Pendant que l'assistant est ouvert, la vérification en arrière-plan ne se lance pas."""
    xbmcgui.Window(10000).setProperty('DarkProphet.Assistant', '1')
    try:
        _afficher()
    finally:
        xbmcgui.Window(10000).clearProperty('DarkProphet.Assistant')


def _afficher():
    if transactions.transaction_en_attente(C.ADDON_DATA):
        from dp import packs
        packs.reprendre_au_lancement()
    from dp import installation, mises_a_jour
    ecarts = installation.diagnostic()
    if ecarts:
        kodi.log('incohérence : %s' % ' ; '.join(ecarts))
    formule = formules.retenue()
    mises_a_jour.lancer_a_l_ouverture(formule)
    trouvee = mises_a_jour.disponible(formule)
    lignes = entrees(ecarts, trouvee and trouvee[0], installation.manquantes() if formule else ())
    choix = kodi.dialog().select(C.TITRE, [libelle for libelle, _, _ in lignes])
    if choix < 0:
        return
    _, module, fonction = lignes[choix]
    try:
        getattr(importlib.import_module('dp.' + module), fonction)()
    except transactions.PackNonApplique as erreur:
        kodi.log('réglages non appliqués : %s' % erreur)
        kodi.dialog().ok(C.TITRE, str(erreur))
    except OSError as erreur:   # écriture refusée par l'appareil (stockage plein ou protégé)
        kodi.log('écriture impossible : %r' % erreur)
        kodi.dialog().ok(C.TITRE, "Kodi n'a pas pu écrire ses fichiers (stockage plein ?).[CR]Libère de la place puis relance "
                                  "DaRk-PrOphEt : il proposera de réparer l'installation si besoin.")
