# -*- coding: utf-8 -*-
"""Programmation de la vérification des mises à jour, au démarrage de Kodi. Module volontairement minuscule (ni
réseau, ni zip, ni signature) : le service le charge à chaque démarrage, y compris dans l'Allégée.

Au plus une fois par semaine, jamais avant 10 min après le démarrage, une seule tentative par démarrage, pas avant
un jour après un échec : aucune boucle si le réseau est en panne. La vérification elle-même est dans mises_a_jour."""
import glob
import json
import os
import threading
import time

from dp import constantes as C
from dp import kodi

VERIFICATION = os.path.join(C.NOS_DONNEES, 'verification.json')
SEMAINE = 7 * 86400
APRES_ECHEC = 86400
DEMARRAGE = 10   # minutes
ALARME = 'dark-prophet2-maj'


def ecrire_json(chemin, valeur):
    """Écrit à côté, force l'écriture sur le support, puis remplace : jamais de fichier à moitié écrit. Le fichier
    provisoire est propre à chaque écriture (ouverture et installation peuvent écrire en même temps) ; il est retiré
    si l'écriture échoue, et ceux laissés par un arrêt brutal (plus d'une heure) sont retirés à l'écriture suivante."""
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    for ancien in glob.glob(glob.escape(chemin) + '.*.tmp'):
        try:
            if os.path.getmtime(ancien) < time.time() - 3600:
                os.remove(ancien)
        except OSError:
            pass
    provisoire = '%s.%d-%d.tmp' % (chemin, os.getpid(), threading.get_ident())
    try:
        with open(provisoire, 'w', encoding='utf-8') as sortie:
            json.dump(valeur, sortie)
            sortie.flush()
            os.fsync(sortie.fileno())
        os.replace(provisoire, chemin)
    except BaseException:
        try:
            os.remove(provisoire)
        except OSError:
            pass
        raise


def lire_verification():
    try:
        with open(VERIFICATION, encoding='utf-8') as source:
            etat = json.load(source)
        if not isinstance(etat, dict):
            return {}
        # Une date corrompue ne doit bloquer ni le menu ni la prochaine alarme.
        for cle in ('tentative', 'reussie'):
            if type(etat.get(cle)) not in (int, float) or not 0 <= etat[cle] <= 253402300799:
                etat.pop(cle, None)
        return etat
    except (OSError, ValueError):
        return {}


def due(etat, maintenant, version_script):
    """Faut-il vérifier lors de ce démarrage ? Une nouvelle version du script (mise à jour par Kodi) avance la
    vérification : la nouvelle interface qui l'attendait peut être proposée sans attendre une semaine."""
    if etat.get('version_script') != version_script:
        derniere = max(etat.get('tentative', 0), 0)
        return maintenant - derniere >= 3600 or maintenant < derniere
    reussie, tentative = etat.get('reussie', 0), etat.get('tentative', 0)
    if maintenant < reussie or maintenant < tentative:
        return True   # horloge revenue en arrière : on ne reste pas bloqué
    if tentative > reussie and maintenant - tentative < APRES_ECHEC:
        return False
    return maintenant - reussie >= SEMAINE


def attente(etat, maintenant, version_script):
    """Secondes avant que la vérification soit due (0 si elle l'est déjà)."""
    if due(etat, maintenant, version_script):
        return 0
    if etat.get('version_script') != version_script:
        return max(etat.get('tentative', 0) + 3600 - maintenant, 0)
    reussie, tentative = etat.get('reussie', 0), etat.get('tentative', 0)
    if tentative > reussie:
        return max(max(tentative + APRES_ECHEC, reussie + SEMAINE) - maintenant, 0)
    return max(reussie + SEMAINE - maintenant, 0)


def alarme(minutes, reports=0):
    """Alarme de Kodi (en mémoire : perdue à l'arrêt, reposée par le service au démarrage suivant)."""
    import xbmc
    xbmc.executebuiltin('AlarmClock(%s,RunScript(%s,maj_auto,%d),%d,silent)' % (ALARME, C.ID, reports, minutes))


def programmer(formule_installee):
    """Service, au démarrage de Kodi : ne fait que lire un petit fichier, puis pose une alarme de Kodi pour la
    prochaine vérification : dans 10 minutes si elle est due, sinon à son échéance (Kodi peut rester allumé
    des jours). Aucun processus Python n'attend entre-temps."""
    if formule_installee is None:
        return
    import xbmc
    secondes = attente(lire_verification(), time.time(), xbmc.getInfoLabel('System.AddonVersion(%s)' % C.ID))
    minutes = max(DEMARRAGE, -(-int(secondes) // 60))
    alarme(minutes)
    kodi.debug('vérification des mises à jour dans %d min' % minutes)
