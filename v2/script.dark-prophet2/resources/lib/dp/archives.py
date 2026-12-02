# -*- coding: utf-8 -*-
"""Téléchargements bornés et validation des packs AVANT toute écriture : chemins sûrs, tailles, liens,
doublons (casse et accents compris), contenu lisible, manifeste et empreintes."""
import hashlib
import json
import os
import re
import stat
import unicodedata
import zipfile
import zlib
from http.client import HTTPException
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from xml.etree import ElementTree

from dp import constantes as C
from dp import kodi

MANIFESTE = 'manifeste.json'
MANIFESTE_MAX = 256 * 1024
FORMAT_MANIFESTE = 1
# Interdits dans un nom de fichier sous Windows (et sur les cartes en FAT/exFAT).
CARACTERES_INTERDITS = set('<>:"|?*')
NOMS_RESERVES = {'CON', 'PRN', 'AUX', 'NUL'} | {'%s%d' % (n, i) for n in ('COM', 'LPT') for i in range(1, 10)}


def telecharger(url, maximum, delai=30):
    """Octets reçus, au plus `maximum` (None si plus gros). Lève les erreurs réseau, et OSError si la réponse est
    plus courte que la taille annoncée (coupure : une lecture bornée ne le signale pas d'elle-même)."""
    with urlopen(url, timeout=delai) as reponse:
        annonce = reponse.headers.get('Content-Length')
        donnees = reponse.read(maximum + 1)
    if len(donnees) > maximum:
        return None
    if annonce is not None and annonce.isdigit() and len(donnees) != int(annonce):
        raise OSError('téléchargement incomplet (%d octets sur %s)' % (len(donnees), annonce))
    return donnees


def morceaux_surs(nom):
    """Découpe le chemin d'une entrée de zip. None s'il est dangereux ou impossible à écrire sur certains
    appareils : absolu, « . » ou « .. », morceau vide, caractère de contrôle ou interdit par Windows, nom
    réservé (CON, NUL…), point ou espace final."""
    nom = nom.replace('\\', '/')
    if nom.startswith('/'):
        return None
    morceaux = nom[:-1].split('/') if nom.endswith('/') else nom.split('/')   # « / » final : un dossier
    for morceau in morceaux:
        if (morceau in ('', '.', '..') or morceau != morceau.rstrip('. ')
                or any(c in CARACTERES_INTERDITS or ord(c) < 32 for c in morceau)
                or morceau.split('.')[0].upper() in NOMS_RESERVES):
            return None
    return morceaux


def cle_de_comparaison(morceaux):
    """Deux noms identiques pour Windows, FAT ou macOS (casse, forme des accents) ont la même clé."""
    return unicodedata.normalize('NFC', '/'.join(morceaux)).casefold()


def est_un_lien(info):
    return stat.S_ISLNK(info.external_attr >> 16)


def membres_autorises(archive, racine):
    """Fichiers du pack à écrire : addon_data/<dossier connu>/..., chacun avec sa destination sous `racine`."""
    for info in archive.infolist():
        morceaux = morceaux_surs(info.filename)
        if info.is_dir() or est_un_lien(info) or not morceaux or len(morceaux) < 3:
            continue
        if morceaux[0] != 'addon_data' or morceaux[1] not in C.DOSSIERS:
            continue
        yield info, os.path.join(racine, *morceaux[1:])


def verifier_pack(archive, formule=None, version_script=None):
    """Contrôle un pack AVANT toute écriture. Renvoie None s'il est utilisable, sinon la raison du refus.
    Lève zipfile.BadZipFile si une entrée est corrompue. formule : clé attendue dans le manifeste ;
    version_script : la nôtre, comparée au minimum exigé par le pack."""
    entrees = archive.infolist()
    if not entrees:
        return 'archive vide'
    if len(entrees) > C.PACK_MAX_ENTREES:
        return 'trop de fichiers (%d)' % len(entrees)
    total, vus, fichiers, contenu = 0, set(), set(), {}
    for info in entrees:
        morceaux = morceaux_surs(info.filename)
        if morceaux is None:
            return 'chemin dangereux : %r' % info.filename
        if est_un_lien(info):
            return 'lien symbolique : %s' % info.filename
        cle = cle_de_comparaison(morceaux)
        if cle in vus:
            return 'entrée en double : %s' % info.filename
        vus.add(cle)
        if info.file_size > C.PACK_MAX_ENTREE:
            return '%s est trop gros (%d octets)' % (info.filename, info.file_size)
        total += info.file_size
        if info.is_dir():
            if morceaux[0] != 'addon_data' or (len(morceaux) > 1 and morceaux[1] not in C.DOSSIERS):
                return 'dossier inattendu : %s' % info.filename
            continue
        fichiers.add(cle)
        nom = '/'.join(morceaux)
        if nom != MANIFESTE and (len(morceaux) < 3 or morceaux[0] != 'addon_data' or morceaux[1] not in C.DOSSIERS):
            return 'fichier inattendu : %s' % info.filename
        contenu[nom] = info
    if total > C.PACK_MAX_TOTAL:
        return 'contenu trop gros (%d octets)' % total
    for cle in vus:   # un fichier ne peut pas servir aussi de dossier à une autre entrée
        morceaux = cle.split('/')
        if any('/'.join(morceaux[:i]) in fichiers for i in range(1, len(morceaux))):
            return 'fichier et dossier au même nom : %s' % cle
    essentiel = 'addon_data/%s/settings.xml' % C.SKIN
    if essentiel not in contenu:
        return "réglages de l'habillage absents"
    if MANIFESTE not in contenu:
        return 'manifeste absent'
    if contenu[MANIFESTE].file_size > MANIFESTE_MAX:
        return 'manifeste trop gros'
    # Tailles déjà bornées : la lecture complète (CRC compris) ne peut plus saturer la mémoire.
    try:
        mauvais = archive.testzip()
    except (zlib.error, NotImplementedError, RuntimeError, EOFError) as erreur:
        raise zipfile.BadZipFile('lecture impossible : %r' % erreur)
    if mauvais:
        raise zipfile.BadZipFile('entrée corrompue : %s' % mauvais)
    raison = verifier_manifeste(archive, contenu, formule, version_script)
    if raison:
        return raison
    for nom, info in contenu.items():
        try:
            if nom == essentiel:
                if ElementTree.fromstring(archive.read(info)).tag != 'settings':
                    return '%s : racine inattendue' % nom
            elif nom.endswith('.json'):
                json.loads(archive.read(info))
        except (ElementTree.ParseError, ValueError):
            return '%s : contenu illisible' % nom
    return None


def version(texte):
    """« 2.0.10 » -> (2, 0, 10) ; None si illisible."""
    try:
        return tuple(int(x) for x in str(texte).split('.'))
    except ValueError:
        return None


def verifier_manifeste(archive, contenu, formule, version_script):
    try:
        manifeste = json.loads(archive.read(contenu[MANIFESTE]))
    except ValueError:
        return 'manifeste illisible'
    if not isinstance(manifeste, dict) or type(manifeste.get('format')) is not int:
        return 'manifeste illisible'
    if manifeste['format'] != FORMAT_MANIFESTE:
        return 'format de pack inconnu (%r)' % manifeste['format']
    if formule is not None and manifeste.get('formule') != formule:
        return 'pack prévu pour une autre formule (%r)' % manifeste.get('formule')
    minimum = version(manifeste.get('script_min'))
    if minimum is None:
        return 'version minimale du script illisible'
    if version_script is not None:
        actuelle = version(re.split(r'[^0-9.]', str(version_script))[0].strip('.'))   # « 2.0.1~beta1 » -> 2.0.1
        if actuelle is None:
            return 'version du script illisible (%s)' % version_script
        if actuelle < minimum:
            return 'pack prévu pour une version plus récente du script (%s)' % manifeste.get('script_min')
    empreintes = manifeste.get('fichiers')
    if not isinstance(empreintes, dict):
        return 'liste des fichiers absente du manifeste'
    presents = set(contenu) - {MANIFESTE}
    if set(empreintes) != presents:
        manque, trop = sorted(set(empreintes) - presents), sorted(presents - set(empreintes))
        return 'fichiers différents du manifeste (manquants %s, en trop %s)' % (manque[:3], trop[:3])
    for nom in sorted(presents):
        if hashlib.sha256(archive.read(contenu[nom])).hexdigest() != empreintes[nom]:
            return 'empreinte différente : %s' % nom
    return None


def telecharger_pack(nom, formule, version_script, muet=False):
    """Renvoie l'archive vérifiée, ou None (pas encore publié, réseau en panne, pack inutilisable).
    Rien n'est écrit sur l'appareil ici."""
    try:
        donnees = telecharger(C.PACKS_URL + nom, C.PACK_MAX_TELECHARGE)
        if donnees is None:
            kodi.log('pack %s trop gros, refusé' % nom)
            return None
        archive = zipfile.ZipFile(BytesIO(donnees))
        raison = verifier_pack(archive, formule, version_script)
        if raison is None:
            kodi.log('pack %s accepté (sha256 %s)' % (nom, hashlib.sha256(donnees).hexdigest()[:16]))
            return archive
        kodi.log('pack %s refusé : %s' % (nom, raison))
    except HTTPError as erreur:
        kodi.log('pack %s : erreur %s' % (nom, erreur.code))
        if not muet and erreur.code != 404:
            kodi.dialog().ok(C.TITRE, 'Téléchargement refusé (erreur %s).' % erreur.code)
    except (URLError, OSError, HTTPException, zipfile.BadZipFile) as erreur:
        kodi.log('pack %s : %r' % (nom, erreur))
        if not muet:
            kodi.dialog().ok(C.TITRE, 'Téléchargement impossible. Vérifie la connexion puis relance.')
    return None
