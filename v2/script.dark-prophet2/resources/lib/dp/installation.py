# -*- coding: utf-8 -*-
"""Parcours de l'installation unique : installer, mettre à jour, réparer, passer de la 2.0.0 (Allégée, Standard ou
Full) à la version unique, installer les extensions manquantes, réinitialiser."""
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

# Sans elles, pas d'interface : l'installation s'arrête si l'une manque.
INDISPENSABLES = (C.SKIN, C.ALKOFLIX, C.CATCHUP)


def version_script():
    return xbmcaddon.Addon(C.ID).getAddonInfo('version')


def formule_du_pack():
    """Interface écrite par le pack en place (marqueur posé par la même transaction que l'interface), ou None."""
    try:
        with open(C.MARQUEUR_PACK, encoding='utf-8') as source:
            return formules.FORMULES.get(json.load(source).get('formule'))
    except (OSError, ValueError, AttributeError):
        return None


def diagnostic():
    """Écarts entre l'installation notée, le pack réellement en place et les extensions indispensables ([] :
    cohérent, ou rien d'installé). Une formule de la 2.0.0 cohérente n'est pas un écart (passage proposé à part) ;
    une extension facultative absente ou éteinte non plus (« Installer les extensions manquantes »). Appelé après la
    reprise d'une mise en place interrompue."""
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
        ecarts.append('installation notée %s, interface en place %s' % (notee and notee.cle, pack and pack.cle))
    for addon_id in INDISPENSABLES:
        if not kodi.installe(addon_id):
            ecarts.append('%s absent' % addon_id)
    return ecarts


def manquantes():
    """Extensions de l'installation unique absentes ou éteintes."""
    return [addon_id for addon_id in formules.UNIQUE.extensions if not kodi.installe(addon_id)]


def reparer():
    """Remet en ordre l'installation par le parcours normal (une 2.0.0 passe alors à la version unique)."""
    notee, pack = formules.retenue(), formule_du_pack()
    if notee is None and pack is None:
        return
    ancienne = next((f for f in (pack, notee) if f is not None and formules.a_migrer(f)), None)
    if ancienne is not None:
        migrer(ancienne)
    else:
        installer(question="Remettre DaRk-PrOphEt en ordre ?[CR]L'interface est réinstallée et les extensions manquantes "
                           "installées ; tes comptes, favoris et reprises ne sont pas touchés.")


def ancienne_version():
    """La 1.x (script ou dépôt) encore installée, même désactivée (Addons.GetAddonDetails la voit) : la 2.x ne
    s'installe pas à côté, et ne la supprime jamais."""
    return [addon_id for addon_id in C.ANCIENNE_VERSION
            if kodi.installe(addon_id) or (kodi.rpc('Addons.GetAddonDetails', {'addonid': addon_id}) or {}).get('addon')]


def mettre_a_jour():
    """Nouvelle interface publiée : même parcours (une 2.0.0 passe à la version unique)."""
    formule = formules.retenue()
    if formule is None:
        return
    if formules.a_migrer(formule):
        migrer(formule)
        return
    trouvee = mises_a_jour.disponible(formule)
    if trouvee and mises_a_jour.script_trop_ancien(trouvee[1], version_script()):
        kodi.dialog().ok(C.TITRE, mises_a_jour.message_script(trouvee[0], trouvee[1], version_script()))   # sans question
        return
    installer(garder_reglages=True, question="Installer la nouvelle interface ?[CR]Tes comptes, favoris, reprises et "
                                             "réglages personnels ne sont pas touchés.")


def migrer(ancienne=None):
    """2.0.0 (Allégée, Standard ou Full) -> version unique, sur demande seulement. Kodi n'est pas réinstallé ;
    comptes, favoris, reprises, listes, synchronisations et réglages personnels restent. Les extensions qui manquent
    sont installées (ou rallumées) et seules elles reçoivent nos réglages, avec l'intégration de vStream."""
    ancienne = ancienne or formules.retenue()
    if not formules.a_migrer(ancienne):
        return
    installer(garder_reglages=True, question=(
        "Passer à la version unique de DaRk-PrOphEt (formule %s jusqu'ici) ?[CR]Une seule interface, légère, avec les menus "
        "de l'Allégée, et les extensions de la Full (vStream, « Passer l'intro »). Kodi n'est pas réinstallé : tes "
        "comptes, favoris, reprises, listes et réglages personnels restent." % ancienne.libelle))


def completer():
    """Installe (ou rallume) les extensions manquantes, sans toucher à l'interface ni aux réglages des autres."""
    if formules.retenue() is None:
        return
    absentes = manquantes()
    if not absentes:
        kodi.dialog().ok(C.TITRE, 'Toutes les extensions de DaRk-PrOphEt sont installées.')
        return
    if not kodi.dialog().yesno(C.TITRE, "Installer les extensions manquantes ?[CR]%s.[CR]L'interface et tes réglages ne "
                                        "sont pas touchés." % noms(absentes)):
        return
    if not stockage.controler_place():
        return
    presentes = set(sur_l_appareil(absentes))
    restees = extensions.installer_tout(absentes)
    if restees is None:
        return
    integrer([a for a in absentes if kodi.installe(a) and a not in presentes],
             rallumees=[a for a in absentes if kodi.installe(a) and a in presentes])
    if restees:
        kodi.dialog().ok(C.TITRE, "Toujours pas installé : %s.[CR]Le dépôt de l'extension est peut-être indisponible pour "
                                  "le moment : réessaie plus tard. Le reste fonctionne sans." % noms(restees))
    else:
        kodi.dialog().ok(C.TITRE, "C'est installé : %s." % noms(absentes))


def noms(addon_ids):
    return ', '.join(C.NOMS.get(addon_id, addon_id) for addon_id in addon_ids)


def sur_l_appareil(addon_ids):
    """Extensions installées, même éteintes (kodi.installe ne voit que celles en service, JSON-RPC toutes)."""
    return [a for a in addon_ids if kodi.installe(a) or (kodi.rpc('Addons.GetAddonDetails', {'addonid': a}) or {}).get('addon')]


def lecture_en_cours():
    return xbmc.Player().isPlaying() or xbmc.getCondVisibility('Window.IsActive(fullscreenvideo)')


def integrer(nouvelles, rallumees=()):
    """Réglages de confort des extensions qu'on vient d'installer (une extension seulement rallumée garde les siens),
    et lecteur vStream de TMDb Helper si vStream n'était pas en service."""
    reglages.regler_confort(seulement=list(nouvelles))
    if C.VSTREAM in nouvelles or C.VSTREAM in rallumees:
        reglages.relier_vstream(True)


def installer(question=None, garder_reglages=False):
    """Installation neuve, mise à jour de l'interface, réparation et passage de la 2.0.0 à la version unique : même
    parcours. Rien n'est modifié tant que les métadonnées signées et le pack ne sont pas vérifiés ; rien n'est
    remplacé tant que les extensions indispensables ne sont pas là. Une extension facultative indisponible
    n'arrête rien : elle est citée à la fin. Mise à jour et passage de la 2.0.0 (`garder_reglages`) : les réglages de
    Kodi et des extensions déjà en service restent ; seules les extensions ajoutées reçoivent les nôtres."""
    if lecture_en_cours():
        kodi.dialog().ok(C.TITRE, "Une lecture est en cours : arrête-la d'abord, puis relance. Rien n'a été modifié.")
        return
    if ancienne_version():
        kodi.dialog().ok(C.TITRE, "L'ancienne version de DaRk-PrOphEt (1.x) est installée sur ce Kodi. La 2.0 s'installe "
                                  "sur une installation de Kodi propre (Kodi désinstallé puis réinstallé, ou ses données "
                                  "effacées) : rien n'a été modifié, et rien de l'ancienne version n'est supprimé.")
        return
    actuelle = formules.retenue()
    formule = formules.UNIQUE
    question = question or ("Remettre DaRk-PrOphEt en ordre ?[CR]L'interface et les extensions sont réinstallées ; tes "
                            "comptes, favoris et reprises ne sont pas touchés." if actuelle else
                            "Installer DaRk-PrOphEt ?[CR]Kodi passera en français. Les réglages actuels de l'interface "
                            "seront remplacés (« Réinitialiser les réglages » remet ceux d'avant).")
    if not kodi.dialog().yesno(C.TITRE, question):
        return
    # Le pack d'abord : métadonnées signées, empreinte et manifeste vérifiés avant toute modification de Kodi.
    try:
        archive, pack, contenu = mises_a_jour.obtenir_pack(version_script())
    except mises_a_jour.Refus as erreur:
        kodi.dialog().ok(C.TITRE, "%s[CR]Rien n'a été modifié." % erreur)
        return
    if not stockage.controler_place():
        return
    reglages.noter_etat_avant()
    actives = set(a for a in formule.extensions if kodi.installe(a))
    presentes = set(sur_l_appareil(formule.extensions))
    absentes = extensions.installer_tout(formule.extensions)
    if absentes is None:
        return
    # Une dépendance que Kodi vient d'installer peut être dans une version signalée incompatible.
    probleme = mises_a_jour.bloquees(contenu)
    if probleme:
        nom, installee, raison = probleme[0]
        kodi.dialog().ok(C.TITRE, "%s %s pose problème avec l'interface%s : elle n'a pas été modifiée. Relance plus tard."
                                  % (nom, installee, (' (%s)' % raison) if raison else ''))
        return
    fond = interface.choisir_fond(redemander=actuelle is None)
    if garder_reglages:
        # Les réglages de Kodi et des extensions déjà là ont pu être changés depuis l'installation : on n'y touche pas.
        ajoutees = [a for a in formule.extensions if a not in actives and kodi.installe(a)]
        integrer([a for a in ajoutees if a not in presentes], rallumees=[a for a in ajoutees if a in presentes])
        reglages.franciser_bandes_annonces()
    else:
        reglages.franciser()
        reglages.regler_confort()
        reglages.relier_vstream(kodi.installe(C.VSTREAM))
        reglages.relier_alkoflix()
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
    fin = "C'est installé.[CR]Si des menus manquent, redémarre Kodi une fois."
    if absentes:
        fin += ("[CR]Non installé pour le moment : %s (dépôt indisponible ?). « Installer les extensions manquantes », "
                "dans DaRk-PrOphEt, le réessaie sans toucher au reste." % noms(absentes))
    kodi.annoncer(fin)


def reinitialiser():
    """Défait ce que l'installation a mis en place : réglages d'habillage et réglages de Kodi d'avant. Les
    extensions restent installées (Kodi n'a pas de commande pour les désinstaller). Rien n'est effacé tant que
    les réglages d'habillage d'avant ne sont pas remis."""
    if lecture_en_cours():
        kodi.dialog().ok(C.TITRE, "Une lecture est en cours : arrête-la d'abord, puis relance. Rien n'a été modifié.")
        return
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
    for fichier in [C.ETAT_AVANT, C.FICHIER_FORMULE, C.MARQUEUR_PACK, C.FICHIER_FOND] + [os.path.join(C.NOS_DONNEES, f) for _, f in C.FONDS]:
        try:
            os.remove(fichier)
        except OSError:
            pass
    kodi.annoncer("C'est réinitialisé.")
