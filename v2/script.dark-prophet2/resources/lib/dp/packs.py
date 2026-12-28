# -*- coding: utf-8 -*-
"""Application d'un pack au profil : hors de l'habillage (Kodi réécrit les réglages de l'habillage actif en
le quittant), sauvegarde d'avant la première installation, remplacement transactionnel ; reprise d'une
application interrompue au lancement de l'assistant et au démarrage de Kodi."""
import os
import shutil
import zipfile
from xml.etree import ElementTree

import xbmc

from dp import archives
from dp import constantes as C
from dp import formules
from dp import kodi
from dp import sauvegardes
from dp import transactions
from dp import verrou


def _contraste_203(chemin, reglages_pack, precedente):
    """Les trois réglages de sélection forment un ensemble. Depuis la 2.0.2, eux seuls changent."""
    try:
        with open(chemin, 'rb') as source:
            donnees = source.read(C.PACK_MAX_ENTREE + 1)
    except FileNotFoundError:
        return reglages_pack
    if len(donnees) > C.PACK_MAX_ENTREE:
        raise OSError("Réglages AF3 trop volumineux")
    try:
        actuel = ElementTree.fromstring(donnees)
    except (ElementTree.ParseError, ValueError, LookupError) as erreur:
        raise OSError("Réglages AF3 illisibles") from erreur
    if actuel.tag != 'settings':
        raise OSError("Réglages AF3 invalides")
    origine = {'focuscolor.name': '', 'outlinedfocusedstyle': 'false', 'revertselectedtext': 'false'}
    valeurs = {e.get('id', '').lower(): (e.text or '').strip().lower() for e in actuel.findall('setting')}
    personnalise = any(valeurs.get(cle, valeur) != valeur for cle, valeur in origine.items())
    if precedente in ((2, 0, 1), (2, 0, 2)):
        # Depuis la 2.0.1, seule la recherche a changé avant le nouveau contraste.
        remplacer = set() if personnalise else set(origine)
        if precedente == (2, 0, 1):
            remplacer.add('homeswitcher.disablesearch')
        if not remplacer:
            return donnees
        cible, source_xml = actuel, ElementTree.fromstring(reglages_pack)
    else:
        # Les anciennes formules nécessitent les réglages de l'interface unique.
        if not personnalise:
            return reglages_pack
        remplacer = set(origine)
        cible, source_xml = ElementTree.fromstring(reglages_pack), actuel
    for e in cible.findall('setting'):
        if e.get('id', '').lower() in remplacer:
            cible.remove(e)
    for e in source_xml.findall('setting'):
        if e.get('id', '').lower() in remplacer:
            cible.append(e)
    return ElementTree.tostring(cible, encoding='utf-8')


def ecrire_pack(archive, racine, formule=None, version_script=None, precedente=None, avec_jaquettes=None):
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

    attendu = {relatif: info.file_size for info, relatif in membres}

    def preparer(nouveau):
        from dp import jaquettes
        for info, relatif in membres:
            cible = os.path.join(nouveau, *relatif.split('/'))
            os.makedirs(os.path.dirname(cible), exist_ok=True)
            with archive.open(info) as source, open(cible, 'wb') as sortie:
                if precedente and relatif == C.SKIN + '/settings.xml':
                    # Fusion dans la zone de préparation, après reprise et avant la bascule atomique.
                    xml = _contraste_203(os.path.join(racine, C.SKIN, 'settings.xml'), source.read(), precedente)
                    attendu[relatif] = len(xml)
                    sortie.write(xml)
                else:
                    shutil.copyfileobj(source, sortie)
                sortie.flush()
                os.fsync(sortie.fileno())

        # Préserver le choix local après validation et extraction du pack signé.
        actif = avec_jaquettes is True or (avec_jaquettes is None and jaquettes.actif(racine))
        if actif or (formule == 'unique' and jaquettes.ACCUEIL.as_posix() in attendu):
            if transactions.inventaire(nouveau) != attendu:
                raise OSError('pack incomplet')
            jaquettes.preparer_mode(nouveau, actif, attendu)

    transactions.remplacer_dossiers(racine, preparer, attendu)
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


def appliquer_ici(archive, formule, version_script, apres=None, precedente=None, avec_jaquettes=None):
    """Applique un pack de `formule` au profil et active l'habillage. apres() : à faire hors de l'habillage
    une fois le pack écrit (fond d'écran…)."""
    def appliquer():
        sauvegardes.sauvegarder_actuel()
        kodi.log('%s fichiers écrits' % ecrire_pack(archive, C.ADDON_DATA, formule.cle, version_script, precedente, avec_jaquettes))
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
