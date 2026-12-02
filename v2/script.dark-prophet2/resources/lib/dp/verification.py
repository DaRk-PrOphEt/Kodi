# -*- coding: utf-8 -*-
"""Programmation de la vérification des mises à jour, au démarrage de Kodi. Module volontairement minuscule (ni
réseau, ni zip, ni signature) : le service le charge à chaque démarrage, y compris dans l'Allégée.

Au plus une fois par semaine, jamais avant 10 min après le démarrage, une seule tentative par démarrage, pas avant
un jour après un échec : aucune boucle si le réseau est en panne. La vérification elle-même est dans mises_a_jour."""
import json
import os
import time

from dp import constantes as C
from dp import kodi

VERIFICATION = os.path.join(C.NOS_DONNEES, 'verification.json')
SEMAINE = 7 * 86400
APRES_ECHEC = 86400
DEMARRAGE = 10   # minutes
ALARME = 'dark-prophet2-maj'


def ecrire_json(chemin, valeur):
    """Écrit à côté, force l'écriture sur le support, puis remplace : jamais de fichier à moitié écrit."""
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    provisoire = chemin + '.tmp'
    with open(provisoire, 'w', encoding='utf-8') as sortie:
        json.dump(valeur, sortie)
        sortie.flush()
        os.fsync(sortie.fileno())
    os.replace(provisoire, chemin)


def lire_verification():
    try:
        with open(VERIFICATION, encoding='utf-8') as source:
            etat = json.load(source)
        return etat if isinstance(etat, dict) else {}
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


def programmer(formule_installee):
    """Service, au démarrage de Kodi : ne fait que lire un petit fichier. Si une vérification est due, une
    alarme de Kodi la lance dans 10 minutes (aucun processus Python n'attend entre-temps)."""
    if formule_installee is None:
        return
    import xbmc
    if not due(lire_verification(), time.time(), xbmc.getInfoLabel('System.AddonVersion(%s)' % C.ID)):
        return
    xbmc.executebuiltin('AlarmClock(%s,RunScript(%s,maj_auto,0),%d,silent)' % (ALARME, C.ID, DEMARRAGE))
    kodi.debug('vérification des mises à jour dans %d min' % DEMARRAGE)
