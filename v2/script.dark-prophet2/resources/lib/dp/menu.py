# -*- coding: utf-8 -*-
"""Menu principal. Les actions sont désignées par nom de module et de fonction, résolues au moment du choix :
un module n'est importé que si son action est choisie."""
import importlib

from dp import constantes as C
from dp import formules
from dp import kodi
from dp import transactions


def entrees(ecarts=()):
    installee = formules.retenue() is not None
    lignes = [('Réparer l\'installation (incohérence détectée)', 'installation', 'reparer')] if ecarts else []
    lignes += [("Mettre l'interface à jour ou changer de formule" if installee else 'Installer DaRk-PrOphEt',
                'installation', 'installer')]
    if installee:
        lignes.append(("Changer le fond d'écran", 'interface', 'changer_fond'))
    lignes += [('Mes identifiants Catch-up TV', 'catchup', 'identifiants'),
               ('Nettoyer Kodi', 'stockage', 'nettoyer'),
               ('Réinitialiser les réglages', 'installation', 'reinitialiser')]
    return lignes


def afficher():
    if transactions.transaction_en_attente(C.ADDON_DATA):
        from dp import packs
        packs.reprendre_au_lancement()
    from dp import installation
    ecarts = installation.diagnostic()
    if ecarts:
        kodi.log('incohérence : %s' % ' ; '.join(ecarts))
    lignes = entrees(ecarts)
    choix = kodi.dialog().select(C.TITRE, [libelle for libelle, _, _ in lignes])
    if choix < 0:
        return
    _, module, fonction = lignes[choix]
    try:
        getattr(importlib.import_module('dp.' + module), fonction)()
    except transactions.PackNonApplique as erreur:
        kodi.log('réglages non appliqués : %s' % erreur)
        kodi.dialog().ok(C.TITRE, str(erreur))
