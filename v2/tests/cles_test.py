# -*- coding: utf-8 -*-
"""Clés de TEST, fictives et publiques (leurs graines sont écrites ici) : elles ne protègent rien et ne doivent
jamais être acceptées par une version publiée du script. La CI et v2/distribution/generer_depot.py refusent toute
version dont constantes.CLES_PUBLIQUES contient l'une d'elles.

La signature des tests passe par python-ecdsa (copie du script) : la faiblesse connue de cette bibliothèque côté
signature (temps de calcul) est sans objet pour des clés publiques de test. En production, on signe avec OpenSSL."""
import base64
import hashlib
import json
import os
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, 'script.dark-prophet2', 'resources', 'lib', 'tiers'))
from ecdsa import eddsa  # noqa: E402

GRAINES = {nom: hashlib.sha256(('DaRk-PrOphEt 2 - cle de TEST - %s' % nom).encode()).digest()
           for nom in ('test-principale', 'test-secours', 'test-inconnue')}
PRIVEES = {nom: eddsa.PrivateKey(eddsa.generator_ed25519, graine) for nom, graine in GRAINES.items()}
PUBLIQUES_HEX = {nom: cle.public_key().public_key().hex() for nom, cle in PRIVEES.items()}
CLES = {'test-principale': ('principale', PUBLIQUES_HEX['test-principale']),
        'test-secours': ('secours', PUBLIQUES_HEX['test-secours'])}


def signer(charge, noms=('test-principale',), cles_annoncees=None):
    """Fichier publié (enveloppe) pour `charge` (octets) signée par les clés `noms`."""
    annonces = cles_annoncees or noms
    return json.dumps({'format': 1, 'charge': base64.b64encode(charge).decode(),
                       'signatures': [{'cle': annonce, 'signature': base64.b64encode(PRIVEES[nom].sign(charge)).decode()}
                                      for nom, annonce in zip(noms, annonces)]}).encode()


def charge(**valeurs):
    contenu = {'type': 'dark-prophet2/derniere', 'numero': 1, 'emis': '2026-12-01', 'expire': '2027-12-01',
               'script': {'version': '2.0.0'}, 'packs': {}, 'bloques': [], 'cles_revoquees': []}
    contenu.update(valeurs)
    return json.dumps(contenu, sort_keys=True, separators=(',', ':')).encode()
