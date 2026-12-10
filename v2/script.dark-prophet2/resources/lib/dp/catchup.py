# -*- coding: utf-8 -*-
"""Identifiants Catch-up TV : ils restent dans les réglages de Catch-up TV de cet appareil, jamais dans un pack,
le dépôt ou le journal."""
import xbmcaddon
import xbmcgui

from dp import constantes as C
from dp import kodi


def enregistrer(catchup, champs):
    """Saisie du téléphone (déjà contrôlée) -> identifiants (adresses) de Catch-up TV. Jamais de mot de passe par le
    téléphone : il se saisit dans Kodi. Un champ vide ne change rien."""
    for _, cle in C.COMPTES:
        compte = champs.get(cle + '.login', '')
        if compte and compte != catchup.getSetting(cle + '.login'):
            catchup.setSetting(cle + '.login', compte)
    return 'Enregistré sur ton appareil Kodi. Saisis maintenant les mots de passe avec la télécommande.'


def par_telephone(catchup):
    from dp import telephone   # le serveur de saisie n'est chargé que sur demande
    telephone.saisir('Adresses des comptes Catch-up TV',
                     "Seulement les adresses (identifiants) : les mots de passe se saisissent dans Kodi, avec la "
                     "télécommande. Laisse un champ vide pour ne rien changer.",
                     'Saisis les adresses puis valide : la fenêtre se fermera.',
                     lambda: [(nom, cle + '.login', bool(catchup.getSetting(cle + '.login'))) for nom, cle in C.COMPTES],
                     lambda champs: enregistrer(catchup, champs))


def identifiants():
    if not kodi.installe(C.CATCHUP):
        kodi.dialog().ok(C.TITRE, "Catch-up TV n'est pas installé. Lance d'abord l'installation.")
        return
    catchup = xbmcaddon.Addon(C.CATCHUP)
    while True:
        lignes = ['%s : %s' % (nom, catchup.getSetting(cle + '.login') or 'non renseigné') for nom, cle in C.COMPTES]
        lignes += ['Saisir les adresses depuis mon téléphone (QR code)…', 'Tous les réglages de Catch-up TV…']
        choix = kodi.dialog().select('Mes identifiants Catch-up TV', lignes)
        if choix < 0:
            return
        if choix == len(C.COMPTES):
            par_telephone(catchup)
            continue
        if choix == len(C.COMPTES) + 1:
            catchup.openSettings()
            return
        nom, cle = C.COMPTES[choix]
        compte = kodi.dialog().input('%s : adresse ou identifiant' % nom, catchup.getSetting(cle + '.login'))
        if not compte:
            if catchup.getSetting(cle + '.login') and kodi.dialog().yesno(C.TITRE, 'Effacer le compte %s de cet appareil ?' % nom):
                catchup.setSetting(cle + '.login', '')
                catchup.setSetting(cle + '.password', '')
            continue
        mot_de_passe = kodi.dialog().input('%s : mot de passe' % nom, option=xbmcgui.ALPHANUM_HIDE_INPUT)
        if mot_de_passe:
            catchup.setSetting(cle + '.login', compte)
            catchup.setSetting(cle + '.password', mot_de_passe)
