# -*- coding: utf-8 -*-
"""État local à la demande. Aucun journal, chemin, compte ou message d'erreur brut."""
import re
import time

from dp import constantes as C
from dp import kodi
from dp import mises_a_jour
from dp import transactions
from dp import verification

EXTENSIONS = (
    (C.SKIN, 'Arctic Fuse 3'), ('script.skinvariables', 'Skin Variables'),
    (C.ALKOFLIX, 'alkoFlix'), (C.CATCHUP, 'Catch-up TV & More'),
    (C.VSTREAM, 'vStream'), (C.YOUTUBE, 'YouTube'), (C.FLUX, 'InputStream Adaptive'),
)
RESULTATS = {
    'ok': 'Informations vérifiées',
    'attente': 'En cours ou interrompue',
    'dns': 'Nom du serveur introuvable. Vérifie la connexion et le DNS.',
    'delai': 'Délai dépassé. Réessaie plus tard.',
    'reseau': 'Connexion interrompue ou impossible.',
    'http': 'Le serveur a répondu en erreur. Réessaie plus tard.',
    'signature': 'Signature refusée. Aucune installation effectuée.',
    'stockage': 'Écriture impossible. Vérifie l’espace libre et les autorisations.',
    'ancienne': 'Publication trop ancienne pour ce script. Réessaie dans quelques minutes.',
    'expiration': 'Publication expirée. Vérifie la date de l’appareil.',
    'refus': 'Informations de mise à jour refusées.',
}


def _rpc(methode, params):
    try:
        reponse = kodi.rpc(methode, params)
    except (OSError, ValueError, RuntimeError, AttributeError):
        return {}
    return reponse if isinstance(reponse, dict) else {}


def _version_extension(identifiant):
    addon = _rpc('Addons.GetAddonDetails', {'addonid': identifiant, 'properties': ['version', 'enabled']}).get('addon')
    if not isinstance(addon, dict):
        return 'absente ou indisponible'
    version = addon.get('version')
    if not isinstance(version, str) or not re.fullmatch(r'[0-9]{1,5}(?:\.[0-9]{1,5}){1,3}', version):
        version = 'version indisponible'
    return version + (' (désactivée)' if addon.get('enabled') is False else '')


def _date(valeur):
    if type(valeur) in (int, float) and valeur > 0:
        try:
            return time.strftime('%d/%m/%Y à %H:%M', time.localtime(valeur))
        except (OverflowError, OSError, ValueError):
            pass
    return 'non enregistrée'


def rapport():
    version = _rpc('Application.GetProperties', {'properties': ['version']}).get('version')
    kodi_version = 'indisponible'
    if isinstance(version, dict) and all(type(version.get(k)) is int and 0 <= version[k] <= 999 for k in ('major', 'minor')):
        kodi_version = '%d.%d' % (version['major'], version['minor'])
    pack = mises_a_jour.version_installee()
    libre = transactions.place_libre(C.ADDON_DATA)
    etat = verification.lire_verification()
    code = etat.get('resultat')
    resultat = RESULTATS.get(code) if isinstance(code, str) else None
    lignes = [
        'Kodi — ' + kodi_version,
        'DaRk-PrOphEt — ' + _version_extension(C.ID),
        'Interface — ' + ('.'.join(map(str, pack)) if pack else 'absente ou indéterminée'),
        'Espace libre — ' + ('%.1f Gio' % (libre / 1024 ** 3) if libre is not None else 'indisponible'),
        '', '[B]Vérification des mises à jour en arrière-plan[/B]',
        'Dernière tentative — ' + _date(etat.get('tentative')),
        'Résultat — ' + (resultat or 'non enregistré'),
        'Dernière réussite — ' + _date(etat.get('reussie')),
        '', '[B]Extensions[/B]',
    ]
    lignes.extend(nom + ' — ' + _version_extension(identifiant) for identifiant, nom in EXTENSIONS)
    lignes.extend(['', 'Ce bilan local ne teste pas Internet et ne lit pas les journaux de lecture.'])
    return '\n'.join(lignes)


def afficher():
    kodi.dialog().textviewer(C.TITRE + ' — Diagnostic', rapport())
