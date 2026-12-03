#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Contrôles de la CI qui ne sont pas des tests unitaires (sans réseau, sans secret) :

  1. isolation : tout fichier suivi hors de v2/ (la 1.x publiée) est identique à la référence de la 1.17.8
     (v2/distribution/reference-1x.json) ; seul .github/workflows/v2.yml peut s'y ajouter ;
  2. catalogues : la 1.x n'annonce aucune extension de la 2.x, la 2.x aucune de la 1.x ;
  3. secrets et fichiers interdits : clés privées, jetons, fichiers de clés, caches Python, dans tout fichier suivi ;
  4. GitHub Pages : aucun fichier .md ou .html de v2/ ne contient de balise Liquid ({{ ou {%), qui ferait échouer
     la construction du site… donc aussi la page d'installation de la 1.x ;
  5. clés du script : aucune clé de test ; versions lisibles et cohérentes (script, packs, dépôt).

    python3 v2/distribution/controles.py
    python3 v2/distribution/controles.py --nouvelle-reference <commit>   (geste volontaire : la 1.x a changé)
"""
import hashlib
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import commun as K  # noqa: E402

REFERENCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'reference-1x.json')
AJOUTS_AUTORISES = {'.github/workflows/v2.yml'}
# Empreinte de reference-1x.json (1.17.8, commit bcf9562) : changer la référence demande DEUX gestes volontaires
# (--nouvelle-reference, puis recopier ici l'empreinte affichée) ; un outil ou un test ne peut pas la changer seul.
REFERENCE_SHA256 = '5907e9ead5af1ea5915027eebaf0f7e5e245927f4db564098a84341c49cc13a6'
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


def empreinte(chemin):
    with open(os.path.join(K.RACINE, chemin), 'rb') as source:
        return hashlib.sha256(source.read()).hexdigest()


def nouvelle_reference(commit):
    fichiers = [f for f in git('ls-tree', '-r', '-z', '--name-only', commit).decode('utf-8').split('\0') if f and not f.startswith('v2/')]
    reference = {f: hashlib.sha256(git('show', '%s:%s' % (commit, f))).hexdigest() for f in fichiers}
    with open(REFERENCE, 'wb') as sortie:
        sortie.write(K.json_stable({'commit': git('rev-parse', commit).decode().strip(), 'fichiers': reference}))
    return len(reference)


def isolation(fichiers):
    with open(REFERENCE, 'rb') as source:
        octets = source.read()
    if hashlib.sha256(octets).hexdigest() != REFERENCE_SHA256:
        return ['reference-1x.json modifiée (empreinte différente de REFERENCE_SHA256)']
    reference = json.loads(octets)['fichiers']
    hors_v2 = {f for f in fichiers if not f.startswith('v2/')}
    erreurs = ['1.x : fichier ajouté hors de v2/ : %s' % f for f in sorted(hors_v2 - set(reference) - AJOUTS_AUTORISES)]
    erreurs += ['1.x : fichier supprimé : %s' % f for f in sorted(set(reference) - hors_v2)]
    erreurs += ['1.x : fichier modifié : %s' % f for f in sorted(hors_v2 & set(reference)) if empreinte(f) != reference[f]]
    return erreurs


def catalogues():
    erreurs = []
    with open(os.path.join(K.RACINE, 'repo', 'zips', 'addons.xml'), encoding='utf-8') as source:
        if 'dark-prophet2' in source.read():
            erreurs.append('le catalogue de la 1.x annonce une extension de la 2.x')
    with open(os.path.join(K.ZIPS, 'addons.xml'), encoding='utf-8') as source:
        ids = set(re.findall(r'<addon[^>]*\sid="([^"]+)"', source.read()))
    if ids & set(K.IDS_1X):
        erreurs.append('le catalogue de la 2.x annonce la 1.x : %s' % sorted(ids & set(K.IDS_1X)))
    if not {K.ID_SCRIPT, K.ID_DEPOT} <= ids:
        erreurs.append('catalogue de la 2.x incomplet : %s' % sorted(ids))
    return erreurs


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
            if f.startswith('v2/') and f.endswith(('.md', '.html'))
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
    if arguments[:1] == ['--nouvelle-reference'] and len(arguments) == 2:
        print('référence de la 1.x : %d fichiers' % nouvelle_reference(arguments[1]))
        print('Recopier dans REFERENCE_SHA256 (controles.py) : %s' % K.sha256(REFERENCE))
        return 0
    fichiers = suivis()
    erreurs = isolation(fichiers) + catalogues() + secrets(fichiers) + liquide(fichiers) + versions()
    for erreur in erreurs:
        print('ÉCHEC : %s' % erreur)
    print('contrôles : %d fichiers suivis, %s' % (len(fichiers), 'OK' if not erreurs else '%d échec(s)' % len(erreurs)))
    return 1 if erreurs else 0


if __name__ == '__main__':
    sys.exit(principal(sys.argv[1:]))
