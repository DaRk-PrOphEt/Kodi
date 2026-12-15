#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Contrôles de la CI qui ne sont pas des tests unitaires (sans réseau, sans secret) :

  1. catalogue : le dépôt Kodi de la 2.x annonce le script et le dépôt ;
  2. secrets et fichiers interdits : clés privées, jetons, fichiers de clés, caches Python, dans tout fichier suivi ;
  3. GitHub Pages : aucun fichier .md ou .html ne contient de balise Liquid ({{ ou {%), qui ferait échouer
     la construction du site, donc la page d'installation ;
  4. clés du script : aucune clé de test ; versions lisibles et cohérentes (script, packs, dépôt).

    python3 v2/distribution/controles.py
"""
import hashlib
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import commun as K  # noqa: E402

SECRETS = [
    (re.compile(rb'-----BEGIN (?:ENCRYPTED |RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----'), 'clé privée'),
    (re.compile(rb'\bgh[pousr]_[A-Za-z0-9]{36,}'), 'jeton GitHub'),
    (re.compile(rb'\bgithub_pat_[A-Za-z0-9_]{40,}'), 'jeton GitHub'),
    (re.compile(rb'\bAKIA[0-9A-Z]{16}\b'), 'clé AWS'),
    (re.compile(rb'\bsk_(?:live|test)_[A-Za-z0-9]{20,}'), 'clé Stripe'),
    (re.compile(rb'\bAIza[0-9A-Za-z_\-]{35}\b'), 'clé Google'),
    (re.compile(rb'\bxox[baprs]-[A-Za-z0-9-]{10,}'), 'jeton Slack'),
]
FICHIERS_INTERDITS = re.compile(r'(^|/)(\.env(\..*)?|id_(rsa|ed25519|ecdsa)(\.pub)?|.*\.(pem|key|p12|pfx|der|kdbx)|'
                                r'a-signer\.json|.*\.pyc|__pycache__/.*)$')


def git(*arguments):
    return subprocess.run(['git', '-C', K.RACINE] + list(arguments), capture_output=True, check=True).stdout


def suivis():
    return [f for f in git('ls-files', '-z').decode('utf-8').split('\0') if f]


def catalogue():
    with open(os.path.join(K.ZIPS, 'addons.xml'), encoding='utf-8') as source:
        ids = set(re.findall(r'<addon[^>]*\sid="([^"]+)"', source.read()))
    return [] if {K.ID_SCRIPT, K.ID_DEPOT} <= ids else ['catalogue de la 2.x incomplet : %s' % sorted(ids)]


def tiers_verifies():
    """Empreintes des fichiers de bibliothèques tierces décrits dans leur PROVENANCE.json : ecdsa contient, dans son
    code, les en-têtes de format des clés (« BEGIN EC PRIVATE KEY ») ; ce ne sont pas des secrets."""
    with open(os.path.join(K.SCRIPT, 'resources', 'lib', 'tiers', 'PROVENANCE.json'), encoding='utf-8') as source:
        return {e for b in json.load(source)['bibliotheques'] for e in b['fichiers'].values()}


def secrets(fichiers):
    erreurs, connus = [], tiers_verifies()
    for f in fichiers:
        if FICHIERS_INTERDITS.search(f):
            erreurs.append('fichier interdit suivi : %s' % f)
            continue
        with open(os.path.join(K.RACINE, f), 'rb') as source:
            contenu = source.read()
        if f.endswith('.zip'):
            import io
            import zipfile
            try:
                with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
                    contenu = b'\n'.join(octets for octets in (archive.read(i) for i in archive.infolist() if not i.is_dir())
                                         if hashlib.sha256(octets).hexdigest() not in connus)
            except zipfile.BadZipFile:
                erreurs.append('archive illisible : %s' % f)
                continue
        if hashlib.sha256(contenu).hexdigest() in connus:
            continue
        for motif, nature in SECRETS:
            if motif.search(contenu):
                erreurs.append('%s possible dans %s' % (nature, f))
    return erreurs


def liquide(fichiers):
    return ['balise Liquid (GitHub Pages) dans %s' % f for f in fichiers
            if f.endswith(('.md', '.html'))
            and re.search(r'\{\{|\{%', open(os.path.join(K.RACINE, f), encoding='utf-8').read())]


def versions():
    erreurs = []
    valeurs = K.constantes_du_script()
    publiques = {h.lower() for _, h in valeurs.get('CLES_PUBLIQUES', {}).values()}
    if publiques & K.cles_de_test() or any(i.startswith('test') for i in valeurs.get('CLES_PUBLIQUES', {})):
        erreurs.append('clé de TEST dans CLES_PUBLIQUES')
    script = K.version(K.fiche(K.SCRIPT).get('version'))
    sys.path.insert(0, os.path.join(K.V2, 'generateur'))
    import generer
    if None in (script, K.version(generer.VERSION_PACK), K.version(generer.SCRIPT_MIN)):
        erreurs.append('version illisible (script, VERSION_PACK ou SCRIPT_MIN)')
    elif K.version(generer.SCRIPT_MIN) > script:
        erreurs.append('les packs demandent le script %s, plus récent que celui du dépôt' % generer.SCRIPT_MIN)
    return erreurs


def principal(arguments):
    fichiers = suivis()
    erreurs = catalogue() + secrets(fichiers) + liquide(fichiers) + versions()
    for erreur in erreurs:
        print('ÉCHEC : %s' % erreur)
    print('contrôles : %d fichiers suivis, %s' % (len(fichiers), 'OK' if not erreurs else '%d échec(s)' % len(erreurs)))
    return 1 if erreurs else 0


if __name__ == '__main__':
    sys.exit(principal(sys.argv[1:]))
