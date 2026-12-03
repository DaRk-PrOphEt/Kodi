# -*- coding: utf-8 -*-
"""Parcours communs aux trois formules : installer, mettre à jour ou changer de formule, réinitialiser.
Ce qui diffère d'une formule à l'autre est lu dans formules.FORMULES, jamais testé ici."""
import json
import os
import shutil

import xbmc
import xbmcaddon

from dp import constantes as C
from dp import extensions
from dp import formules
from dp import interface
from dp import kodi
from dp import mises_a_jour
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


def formule_du_pack():
    """Formule écrite par le pack en place (marqueur posé par la même transaction que l'interface), ou None."""
    try:
        with open(C.MARQUEUR_PACK, encoding='utf-8') as source:
            return formules.FORMULES.get(json.load(source).get('formule'))
    except (OSError, ValueError, AttributeError):
        return None


def diagnostic():
    """Écarts entre la formule notée, le pack réellement en place et l'état des extensions ([] : cohérent, ou rien
    d'installé). Appelé après la reprise d'une mise en place interrompue."""
    if not transactions.transaction_en_attente(C.ADDON_DATA):
        # Mise en place terminée mais pas confirmée (coupure juste après) : l'interface en place fait foi.
        visee = formules.visee()
        if visee is not None:
            formules.conclure(reussie=formule_du_pack() is not None and formule_du_pack().cle == visee)
    notee, pack = formules.retenue(), formule_du_pack()
    if notee is None and pack is None:
        return []
    ecarts = []
    if notee is None or pack is None or pack.cle != notee.cle:
        ecarts.append('formule notée %s, interface en place %s' % (notee and notee.cle, pack and pack.cle))
    reference = notee or pack
    for addon_id in (C.SKIN, C.ALKOFLIX, C.CATCHUP):
        if not kodi.installe(addon_id):
            ecarts.append('%s absent' % addon_id)
    etats = extensions.etat(formules.PROPRES_FULL)
    for addon_id in reference.propres:
        # Une extension facultative (TheIntroDB, DNS Python) peut manquer : l'installation continue sans elle, et
        # « Réparer » n'y changerait rien. Seule une extension présente mais éteinte est un écart.
        if etats.get(addon_id) is False or (etats.get(addon_id) is None and addon_id not in C.FACULTATIFS):
            ecarts.append('%s absent ou éteint' % addon_id)
    for addon_id in formules.a_desactiver(reference):
        if etats.get(addon_id) is True and not extensions.utilisateurs(addon_id, sauf=formules.PROPRES_FULL):
            ecarts.append('%s allumé hors de la Full' % addon_id)
    return ecarts


def reparer():
    """Remet en ordre la formule de l'interface réellement en place (posée par la dernière transaction terminée),
    ou à défaut la formule notée, par le parcours normal."""
    formule = formule_du_pack() or formules.retenue()
    if formule is not None:
        installer(imposee=formule)


def ancienne_version():
    """La 1.x (script ou dépôt) encore installée, même désactivée (Addons.GetAddonDetails la voit) : la 2.0 ne
    s'installe pas à côté, et ne la supprime jamais."""
    return [addon_id for addon_id in C.ANCIENNE_VERSION
            if kodi.installe(addon_id) or (kodi.rpc('Addons.GetAddonDetails', {'addonid': addon_id}) or {}).get('addon')]


def mettre_a_jour():
    """Nouvelle interface publiée pour la formule en place : même parcours, formule gardée."""
    formule = formules.retenue()
    if formule is None:
        return
    trouvee = mises_a_jour.disponible(formule)
    if trouvee and mises_a_jour.script_trop_ancien(trouvee[1], version_script()):
        kodi.dialog().ok(C.TITRE, mises_a_jour.message_script(trouvee[0], trouvee[1], version_script()))   # sans question
        return
    installer(imposee=formule, question="Installer la nouvelle interface (formule %s) ?[CR]Tes comptes, favoris, "
                                        "reprises et réglages personnels ne sont pas touchés.")


def installer(imposee=None, question=None):
    """Installation neuve, mise à jour de l'interface, passage d'une formule à l'autre et réparation : même parcours.
    Rien n'est modifié tant que les métadonnées signées et le pack ne sont pas vérifiés ; rien n'est remplacé
    tant que les extensions obligatoires ne sont pas là."""
    if ancienne_version():
        kodi.dialog().ok(C.TITRE, "L'ancienne version de DaRk-PrOphEt (1.x) est installée sur ce Kodi. La 2.0 s'installe "
                                  "sur une installation de Kodi propre (Kodi désinstallé puis réinstallé, ou ses données "
                                  "effacées) : rien n'a été modifié, et rien de l'ancienne version n'est supprimé.")
        return
    actuelle = formules.retenue()
    formule = imposee or choisir_formule(actuelle)
    if formule is None:
        return
    question = question or ("Remettre en ordre la formule %s ?[CR]L'interface et les extensions de la formule sont "
                            "réinstallées ; tes comptes, favoris et reprises ne sont pas touchés." if imposee else
                            "Installer la formule %s ?[CR]Kodi passera en français. Les réglages actuels de l'interface "
                            "seront remplacés (« Réinitialiser les réglages » remet ceux d'avant).")
    if not kodi.dialog().yesno(C.TITRE, question % formule.libelle.split(' :')[0]):
        return
    # Le pack d'abord : métadonnées signées, empreinte et manifeste vérifiés avant toute modification de Kodi.
    try:
        archive, pack, contenu = mises_a_jour.obtenir_pack(formule.cle, version_script())
    except mises_a_jour.Refus as erreur:
        kodi.dialog().ok(C.TITRE, "%s[CR]Rien n'a été modifié." % erreur)
        return
    if not stockage.controler_place():
        return
    reglages.noter_etat_avant()
    if not extensions.installer_tout(formule.extensions):
        return
    # Une dépendance que Kodi vient d'installer peut être dans une version signalée incompatible.
    probleme = mises_a_jour.bloquees(contenu)
    if probleme:
        nom, installee, raison = probleme[0]
        kodi.dialog().ok(C.TITRE, "%s %s pose problème avec l'interface%s : elle n'a pas été modifiée. Relance plus tard."
                                  % (nom, installee, (' (%s)' % raison) if raison else ''))
        return
    fond = interface.choisir_fond(redemander=actuelle is None)
    eteintes = formules.a_desactiver(formule)
    extensions.activer(formule.propres, True)   # rallumées si un passage précédent les avait éteintes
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
    for fichier in [C.ETAT_AVANT, C.FICHIER_FORMULE, C.MARQUEUR_PACK, C.FICHIER_FOND] + [os.path.join(C.NOS_DONNEES, f) for _, f in interface.FONDS]:
        try:
            os.remove(fichier)
        except OSError:
            pass
    kodi.annoncer("C'est réinitialisé.")
