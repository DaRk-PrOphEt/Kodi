# -*- coding: utf-8 -*-
"""Parcours communs aux trois formules : installer, mettre à jour ou changer de formule, réinitialiser.
Ce qui diffère d'une formule à l'autre est lu dans formules.FORMULES, jamais testé ici."""
import os
import shutil

import xbmc
import xbmcaddon

from dp import archives
from dp import constantes as C
from dp import extensions
from dp import formules
from dp import interface
from dp import kodi
from dp import packs
from dp import reglages
from dp import sauvegardes
from dp import stockage
from dp import transactions


def version_script():
    return xbmcaddon.Addon(C.ID).getAddonInfo('version')


def choisir_formule(actuelle=None):
    """Question « Quelle formule ? » partant de la formule installée (ou de la Standard). None : annulé."""
    cles = list(formules.FORMULES)
    depart = actuelle.cle if actuelle else formules.PAR_DEFAUT
    numero = kodi.dialog().select('Quelle formule ?', [f.libelle for f in formules.FORMULES.values()],
                                  preselect=cles.index(depart))
    return None if numero < 0 else formules.FORMULES[cles[numero]]


def installer():
    """Installation neuve, mise à jour de l'interface et passage d'une formule à l'autre : même parcours.
    Rien n'est remplacé tant que les extensions obligatoires et le pack vérifié ne sont pas là."""
    actuelle = formules.retenue()
    formule = choisir_formule(actuelle)
    if formule is None:
        return
    if not kodi.dialog().yesno(C.TITRE, "Installer la formule %s ?[CR]Kodi passera en français. Les réglages actuels de "
                                        "l'interface seront remplacés (« Réinitialiser les réglages » remet ceux d'avant)."
                                        % formule.libelle.split(' :')[0]):
        return
    if not stockage.controler_place():
        return
    reglages.noter_etat_avant()
    if not extensions.installer_tout(formule.extensions):
        return
    # Le pack d'abord : tant qu'il n'est pas là et vérifié, rien d'autre ne change (réglages, extensions éteintes…).
    archive = archives.telecharger_pack(formule.pack, formule.cle, version_script())
    if archive is None:
        kodi.dialog().ok(C.TITRE, "Les extensions sont installées, mais la configuration de l'interface n'a pas pu être "
                                  "téléchargée ou vérifiée : rien d'autre n'a été modifié. Relance plus tard.")
        return
    fond = interface.choisir_fond(redemander=actuelle is None)
    eteintes = formules.a_desactiver(formule)
    extensions.activer(eteintes, False)
    reglages.franciser()
    reglages.regler_confort(eteintes)
    reglages.relier_alkoflix()
    reglages.relier_vstream(C.VSTREAM in formule.propres)
    formules.viser(formule)   # confirmée par la reprise si la mise en place est interrompue
    try:
        actif = packs.appliquer_ici(archive, formule, version_script(), apres=(lambda: interface.poser_fond(fond)) if fond else None)
    except Exception:
        if not transactions.transaction_en_attente(C.ADDON_DATA):
            formules.conclure(reussie=False)   # rien à terminer plus tard : la visée n'a plus de sens
        raise
    formules.conclure(reussie=True)
    stockage.nettoyer_paquets_installes()
    if not actif:
        kodi.dialog().ok(C.TITRE, "Réglages copiés, mais l'habillage n'a pas pu être activé.[CR]"
                                  "Active Arctic Fuse 3 dans Paramètres > Interface.")
        return
    kodi.annoncer("C'est installé (formule %s).[CR]Si des menus manquent, redémarre Kodi une fois."
                  % formule.libelle.split(' :')[0])


def reinitialiser():
    """Défait ce que l'installation a mis en place : réglages d'habillage et réglages de Kodi d'avant. Les
    extensions restent installées (Kodi n'a pas de commande pour les désinstaller). Rien n'est effacé tant que
    les réglages d'habillage d'avant ne sont pas remis."""
    if not kodi.dialog().yesno(C.TITRE, "Revenir à Kodi comme avant l'installation ?[CR]L'habillage et les réglages d'avant "
                                        "sont remis. Les extensions restent installées."):
        return
    etat = reglages.lire_etat_avant()
    avant = etat.get('lookandfeel.skin') or C.SKIN_SECOURS
    if avant == C.SKIN and not os.path.isdir(C.SAUVEGARDE):
        avant = C.SKIN_SECOURS
    actif = xbmc.getSkinDir() == C.SKIN
    if actif and not kodi.changer_habillage(C.SKIN_SECOURS):
        kodi.dialog().ok(C.TITRE, "Impossible de quitter l'habillage. Change-le dans Paramètres > Interface, puis relance.")
        return
    try:
        if os.path.isdir(C.SAUVEGARDE):
            sauvegardes.remettre_sauvegarde()
    except transactions.PackNonApplique as erreur:
        if actif:
            kodi.changer_habillage(C.SKIN)
        kodi.dialog().ok(C.TITRE, "%s[CR]La réinitialisation s'est arrêtée là : relance-la quand le problème est réglé." % erreur)
        return
    kodi.changer_habillage(avant)
    reglages.remettre_etat_avant(etat)
    reglages.retirer_touches()
    reglages.relier_vstream(False)
    shutil.rmtree(C.SAUVEGARDE, ignore_errors=True)
    for fichier in [C.ETAT_AVANT, C.FICHIER_FORMULE, C.FICHIER_FOND] + [os.path.join(C.NOS_DONNEES, f) for _, f in interface.FONDS]:
        try:
            os.remove(fichier)
        except OSError:
            pass
    kodi.annoncer("C'est réinitialisé.")
