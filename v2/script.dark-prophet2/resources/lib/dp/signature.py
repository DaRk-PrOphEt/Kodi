# -*- coding: utf-8 -*-
"""Vérification des métadonnées signées (Ed25519, RFC 8032) avant toute mise à jour de l'interface.

Aucune cryptographie n'est écrite ici : la vérification est celle de python-ecdsa (bibliothèque éprouvée, en Python
pur, copiée dans resources/lib/tiers, voir PROVENANCE.json). L'appareil ne fait que VÉRIFIER : il ne détient aucun
secret. La signature est faite hors de Kodi, par OpenSSL, sur l'ordinateur de l'éditeur (v2/distribution/signer.py).

Format du fichier publié (derniere.json) :
    {"format": 1, "charge": "<base64 des octets signés>",
     "signatures": [{"cle": "<identifiant>", "signature": "<base64, 64 octets>"}]}
On vérifie les octets de « charge » tels quels, puis seulement on les lit : rien n'est interprété avant la
vérification, et aucune remise en forme du JSON ne peut changer ce qui a été signé."""
import base64
import binascii
import json
import os
import sys

FORMAT = 1
TYPE = 'dark-prophet2/derniere'
FICHIER_MAX = 64 * 1024
SIGNATURES_MAX = 4
ROLES = ('principale', 'secours')


class Refus(Exception):
    """Métadonnées refusées : la raison est lisible et ne contient aucun secret."""


def _eddsa():
    """python-ecdsa, importé seulement quand il faut vérifier (0,1 s sur un PC, plus sur un boîtier modeste)."""
    tiers = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tiers')
    if tiers not in sys.path:
        sys.path.insert(0, tiers)
    from ecdsa import eddsa
    return eddsa


def _base64(texte, taille=None):
    if not isinstance(texte, str):
        raise Refus('encodage invalide')
    try:
        octets = base64.b64decode(texte.encode('ascii'), validate=True)
    except (binascii.Error, UnicodeEncodeError, ValueError):
        raise Refus('encodage invalide')
    if taille is not None and len(octets) != taille:
        raise Refus('taille inattendue (%d octets)' % len(octets))
    return octets


def lire_cles(cles):
    """{identifiant: (rôle, clé publique hex)} -> {identifiant: (rôle, 32 octets)}. Lève Refus si une clé est mal
    formée (une erreur de saisie ne doit pas passer inaperçue)."""
    lues = {}
    for identifiant, (role, hexa) in cles.items():
        if role not in ROLES:
            raise Refus('rôle inconnu pour la clé %s' % identifiant)
        try:
            octets = bytes.fromhex(hexa)
        except (TypeError, ValueError):
            raise Refus('clé publique %s illisible' % identifiant)
        if len(octets) != 32:
            raise Refus('clé publique %s : 32 octets attendus' % identifiant)
        lues[identifiant] = (role, octets)
    return lues


def verifier_signature(cle_publique, donnees, signature):
    """True si `signature` (64 octets) est une signature Ed25519 valide de `donnees` par `cle_publique` (32 octets).
    Toute erreur de la bibliothèque (point invalide, S hors de l'ordre du groupe…) vaut refus."""
    eddsa = _eddsa()
    try:
        return eddsa.PublicKey(eddsa.generator_ed25519, cle_publique).verify(donnees, signature) is True
    except Exception:   # la bibliothèque lève ValueError, MalformedPointError… : tout échec est un refus
        return False


def ouvrir(fichier, cles, revoquees=()):
    """Vérifie le fichier publié et renvoie (charge lue, octets de la charge, identifiants des clés valides).
    `revoquees` : clés publiques (hex, minuscules) révoquées. Lève Refus si aucune signature valide d'une clé connue et non révoquée n'est présente."""
    if not isinstance(fichier, (bytes, bytearray)) or len(fichier) > FICHIER_MAX:
        raise Refus('fichier de mise à jour absent ou trop gros')
    try:
        enveloppe = json.loads(bytes(fichier).decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        raise Refus('fichier de mise à jour illisible')
    if not isinstance(enveloppe, dict) or enveloppe.get('format') != FORMAT or type(enveloppe.get('format')) is not int:
        raise Refus('format de métadonnées inconnu')
    signatures = enveloppe.get('signatures')
    if not isinstance(signatures, list) or not signatures:
        raise Refus('signature absente')
    if len(signatures) > SIGNATURES_MAX:
        raise Refus('trop de signatures')
    charge = _base64(enveloppe.get('charge'))
    connues = lire_cles(cles)
    valides = []
    for entree in signatures:
        if not isinstance(entree, dict):
            raise Refus('signature mal formée')
        identifiant = entree.get('cle')
        octets = _base64(entree.get('signature'), 64)
        if identifiant not in connues or connues[identifiant][1].hex() in revoquees:   # révoquée = la clé, pas son nom
            continue
        if verifier_signature(connues[identifiant][1], charge, octets):
            valides.append(identifiant)
    if not valides:
        raise Refus('signature invalide ou clé inconnue')
    try:
        contenu = json.loads(charge.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        raise Refus('contenu signé illisible')
    if not isinstance(contenu, dict) or contenu.get('type') != TYPE:
        raise Refus('contenu signé inattendu')
    return contenu, bytes(charge), valides


def roles(identifiants, cles):
    return {cles[i][0] for i in identifiants if i in cles}
