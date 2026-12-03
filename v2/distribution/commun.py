# -*- coding: utf-8 -*-
"""Chemins et outils partagés par les outils de distribution de la 2.x (dépôt Kodi, provenance, métadonnées)."""
import ast
import hashlib
import json
import os
import re
import zipfile
from xml.etree import ElementTree

V2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RACINE = os.path.dirname(V2)
SCRIPT = os.path.join(V2, 'script.dark-prophet2')
DEPOT = os.path.join(V2, 'depot')
TIERS = os.path.join(DEPOT, 'tiers')
ZIPS = os.path.join(DEPOT, 'zips')
PACKS = os.path.join(V2, 'packs')
METADONNEES = os.path.join(PACKS, 'derniere.json')
ID_SCRIPT = 'script.dark-prophet2'
ID_DEPOT = 'repository.dark-prophet2'
# La 1.x : jamais dans le catalogue de la 2.x (et inversement, contrôlé par la CI).
IDS_1X = ('script.dark-prophet', 'repository.dark-prophet')
ADRESSE = 'https://raw.githubusercontent.com/DaRk-PrOphEt/Kodi/main/v2/depot/zips/'
DATE_ZIP = (2020, 1, 1, 0, 0, 0)
IGNORES = {'.git', '.DS_Store', 'thumbs.db', '__pycache__'}
VERSION = re.compile(r'^\d{1,4}\.\d{1,4}\.\d{1,4}$')


class Erreur(Exception):
    pass


def sha256(chemin):
    with open(chemin, 'rb') as source:
        return hashlib.sha256(source.read()).hexdigest()


def version(texte):
    return tuple(int(x) for x in texte.split('.')) if isinstance(texte, str) and VERSION.match(texte) else None


def fiche(dossier):
    """Racine XML de <dossier>/addon.xml."""
    return ElementTree.parse(os.path.join(dossier, 'addon.xml')).getroot()


def constantes_du_script(dossier=SCRIPT):
    """Valeurs littérales de dp/constantes.py (lues sans l'exécuter : il importe xbmcvfs)."""
    with open(os.path.join(dossier, 'resources', 'lib', 'dp', 'constantes.py'), encoding='utf-8') as source:
        arbre = ast.parse(source.read())
    valeurs = {}
    for noeud in arbre.body:
        if isinstance(noeud, ast.Assign) and len(noeud.targets) == 1 and isinstance(noeud.targets[0], ast.Name):
            try:
                valeurs[noeud.targets[0].id] = ast.literal_eval(noeud.value)
            except ValueError:
                pass
    return valeurs


def cles_de_test():
    """Clés publiques des tests (v2/tests/cles_test.py) : jamais dans une version publiée."""
    import sys
    sys.path.insert(0, os.path.join(V2, 'tests'))
    import cles_test
    return {h.lower() for h in cles_test.PUBLIQUES_HEX.values()}


def zipper_dossier(dossier, addon_id, cible):
    """Zip d'extension reproductible : ordre trié, dates figées, sans compression (octets identiques quelle que soit
    la version de zlib)."""
    with zipfile.ZipFile(cible, 'w', zipfile.ZIP_STORED) as archive:
        for chemin, sous_dossiers, fichiers in os.walk(dossier):
            sous_dossiers[:] = sorted(d for d in sous_dossiers if d not in IGNORES)
            for nom in sorted(fichiers):
                if nom in IGNORES or nom.endswith('.pyc'):
                    continue
                complet = os.path.join(chemin, nom)
                relatif = os.path.relpath(complet, dossier).replace(os.sep, '/')
                info = zipfile.ZipInfo(addon_id + '/' + relatif, DATE_ZIP)
                info.compress_type, info.external_attr, info.create_system = zipfile.ZIP_STORED, 0o644 << 16, 3
                with open(complet, 'rb') as source:
                    archive.writestr(info, source.read())


def json_stable(valeur):
    return (json.dumps(valeur, ensure_ascii=False, indent=1, sort_keys=True) + '\n').encode('utf-8')


def modules_du_script(dossier=SCRIPT):
    """Le code de vérification du script lui-même (dp.signature, dp.mises_a_jour, dp.archives), chargé hors de Kodi :
    l'outil et l'appareil appliquent exactement les mêmes règles."""
    import sys
    import types
    if 'xbmc' not in sys.modules:
        xbmc = types.ModuleType('xbmc')
        xbmc.LOGDEBUG, xbmc.LOGINFO = 0, 1
        xbmc.log = lambda *a: None
        xbmc.getCondVisibility = lambda *a: False
        xbmc.executeJSONRPC = lambda *a: '{"result": {}}'
        xbmcvfs = types.ModuleType('xbmcvfs')
        xbmcvfs.translatePath = lambda chemin: os.path.join(tempfile_dossier(), chemin.split('://', 1)[-1])
        sys.modules.update({'xbmc': xbmc, 'xbmcvfs': xbmcvfs, 'xbmcgui': types.ModuleType('xbmcgui'),
                            'xbmcaddon': types.ModuleType('xbmcaddon')})
    sys.path.insert(0, os.path.join(dossier, 'resources', 'lib'))
    from dp import archives, constantes, mises_a_jour, signature
    return types.SimpleNamespace(archives=archives, constantes=constantes, mises_a_jour=mises_a_jour, signature=signature)


_TEMP = []


def tempfile_dossier():
    import tempfile
    if not _TEMP:
        _TEMP.append(tempfile.mkdtemp(prefix='dp2-outil-'))
    return _TEMP[0]
