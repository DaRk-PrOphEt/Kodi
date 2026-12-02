# -*- coding: utf-8 -*-
"""Application d'un pack au profil : hors de l'habillage (Kodi réécrit les réglages de l'habillage actif en
le quittant), sauvegarde d'avant la première installation, remplacement transactionnel ; reprise d'une
application interrompue au lancement de l'assistant et au démarrage de Kodi."""
import os
import shutil
import zipfile

import xbmc

from dp import archives
from dp import constantes as C
from dp import formules
from dp import kodi
from dp import sauvegardes
from dp import transactions
from dp import verrou


def ecrire_pack(archive, racine, formule=None, version_script=None):
    """Remplace les réglages d'habillage de `racine` par ceux du pack (voir transactions.remplacer_dossiers).
    Renvoie le nombre de fichiers écrits ; lève PackNonApplique si rien n'a été changé."""
    try:
        raison = archives.verifier_pack(archive, formule, version_script)
    except zipfile.BadZipFile as erreur:
        raison = str(erreur)
    if raison:
        raise transactions.PackNonApplique("La configuration téléchargée est inutilisable (%s).[CR]"
                                           "Tes réglages actuels n'ont pas été modifiés." % raison)
    membres = [(info, os.path.relpath(cible, racine).replace(os.sep, '/'))
               for info, cible in archives.membres_autorises(archive, racine)]

    def preparer(nouveau):
        for info, relatif in membres:
            cible = os.path.join(nouveau, *relatif.split('/'))
            os.makedirs(os.path.dirname(cible), exist_ok=True)
            with archive.open(info) as source, open(cible, 'wb') as sortie:
                shutil.copyfileobj(source, sortie)
                sortie.flush()
                os.fsync(sortie.fileno())

    transactions.remplacer_dossiers(racine, preparer, {relatif: info.file_size for info, relatif in membres})
    return len(membres)


def hors_de_l_habillage(action):
    """Passe sur l'habillage d'origine le temps de toucher aux fichiers ; l'habillage est remis même si
    `action` échoue (l'erreur suit son cours). Renvoie True si Arctic Fuse 3 est actif à la fin."""
    if xbmc.getSkinDir() == C.SKIN and not kodi.changer_habillage(C.SKIN_SECOURS):
        kodi.dialog().ok(C.TITRE, "Impossible de quitter l'habillage pour appliquer les réglages.")
        return False
    try:
        action()
    finally:
        actif = kodi.changer_habillage(C.SKIN)
    return actif


def appliquer_ici(archive, formule, version_script, apres=None):
    """Applique un pack de `formule` au profil et active l'habillage. apres() : à faire hors de l'habillage
    une fois le pack écrit (fond d'écran…)."""
    def appliquer():
        sauvegardes.sauvegarder_actuel()
        kodi.log('%s fichiers écrits' % ecrire_pack(archive, C.ADDON_DATA, formule.cle, version_script))
        if apres:
            apres()

    return hors_de_l_habillage(appliquer)


def reprendre_au_lancement():
    """Assistant : une application interrompue est terminée tout de suite, l'habillage étant quitté le temps
    de toucher aux fichiers."""
    if not transactions.transaction_en_attente(C.ADDON_DATA):
        return
    actif = xbmc.getSkinDir() == C.SKIN
    if actif and not kodi.changer_habillage(C.SKIN_SECOURS):
        return   # on réessaiera au prochain lancement ; rien n'est perdu
    try:
        with verrou.verrou(C.ADDON_DATA):
            resultat = transactions.reprendre(C.ADDON_DATA)
        formules.conclure(reussie=resultat == 'terminee')
        if resultat == 'terminee':
            kodi.dialog().ok(C.TITRE, "Une mise en place de l'interface avait été interrompue : elle est maintenant terminée.")
        elif resultat == 'annulee':
            kodi.dialog().ok(C.TITRE, "Une mise à jour de l'interface avait échoué : tes réglages précédents sont remis.")
    except transactions.PackNonApplique as erreur:
        kodi.dialog().ok(C.TITRE, str(erreur))
    except OSError as erreur:
        kodi.log('reprise impossible : %r' % erreur)
        kodi.dialog().ok(C.TITRE, "Une installation interrompue n'a pas pu être terminée (%s).[CR]"
                                  "Rien n'a été effacé. Libère de la place puis relance." % transactions.cause(erreur))
    finally:
        if actif:
            kodi.changer_habillage(C.SKIN)


def reprendre_au_demarrage():
    """Service : termine une application interrompue seulement si Arctic Fuse 3 n'est pas l'habillage actif
    (Kodi réécrit ses réglages en le quittant). Sinon on prévient : l'assistant s'en chargera à son lancement."""
    if xbmc.getSkinDir() == C.SKIN:
        kodi.log('application interrompue : reprise au prochain lancement du script')
        xbmc.executebuiltin('Notification(%s,Installation interrompue - relance %s pour la terminer,10000)' % (C.TITRE, C.TITRE))
        return
    try:
        with verrou.verrou(C.ADDON_DATA):
            resultat = transactions.reprendre(C.ADDON_DATA)
        formules.conclure(reussie=resultat == 'terminee')
    except (OSError, transactions.PackNonApplique) as erreur:
        kodi.log('reprise impossible ou reportée : %s' % erreur)
