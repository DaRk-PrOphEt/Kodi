#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Outil de l'éditeur, à lancer sur SON ordinateur (pas sur le NUC, pas dans la CI) : clés Ed25519 et signature des
métadonnées de mise à jour de DaRk-PrOphEt 2. Autonome : Python 3.8+ et OpenSSL 3 (pkeyutl -rawin), rien d'autre.
Toute la cryptographie est faite par OpenSSL ; ce fichier ne fait qu'enchaîner ses commandes.

  python3 signer.py creer principale <dossier> [rang]  clé principale, chiffrée par une phrase de passe (demandée deux fois) ;
                                                   rang 2, 3… pour une clé de remplacement la même année (dp-principale-AAAA-2)
  python3 signer.py creer secours <dossier> [rang]     clé de secours (à ranger AILLEURS que la principale)
  python3 signer.py publique <cle.pem>             affiche la clé publique (à transmettre : elle n'a rien de secret)
  python3 signer.py signer <a-signer.json> <cle.pem> <identifiant> [<cle2.pem> <identifiant2>] -o derniere.json
  python3 signer.py verifier <derniere.json> <identifiant>=<clé publique hex> [...]
  python3 signer.py essai                          s'entraîner avec une clé jetable (rien n'est gardé)

La clé privée ne quitte jamais le fichier chiffré : OpenSSL la déchiffre en mémoire le temps de signer. La phrase de
passe est tapée ici (sans écho) et passée à OpenSSL par un tube : elle n'est écrite nulle part, ni affichée.
Voir v2/DISTRIBUTION.md (procédure complète, sauvegarde, rotation)."""
import base64
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ITERATIONS = 1000000   # PBKDF2-HMAC-SHA512 : ralentit d'autant une attaque de la phrase de passe d'un fichier volé
IDENTIFIANT = re.compile(r'^dp-(principale|secours)-\d{4}(-\d+)?$')
SPKI_ED25519 = bytes.fromhex('302a300506032b6570032100')   # en-tête DER d'une clé publique Ed25519


class Erreur(Exception):
    pass


def openssl(*arguments, entree=None):
    executable = shutil.which('openssl')
    if not executable:
        raise Erreur("OpenSSL introuvable. Installe OpenSSL 3 (voir v2/DISTRIBUTION.md).")
    r = subprocess.run([executable] + list(arguments), input=entree, capture_output=True)
    if r.returncode != 0:
        message = r.stderr.decode('utf-8', 'replace').strip().splitlines()
        if any('bad decrypt' in m or 'maybe wrong password' in m for m in message):
            raise Erreur('phrase de passe incorrecte')
        raise Erreur('OpenSSL a refusé : %s' % (message[-1] if message else '?'))
    return r.stdout


def verifier_openssl():
    version = openssl('version').decode()
    if 'LibreSSL' in version:
        raise Erreur("%s ne sait pas signer en Ed25519 : installe OpenSSL 3 (macOS : brew install openssl@3)." % version.strip())
    return version.strip()


def phrase(confirmer=False):
    texte = getpass.getpass('Phrase de passe de la clé : ')
    if confirmer:
        if len(texte) < 16:
            raise Erreur('16 caractères au moins (plusieurs mots au hasard, par exemple)')
        if getpass.getpass('La même, encore une fois : ') != texte:
            raise Erreur('les deux saisies diffèrent')
    return texte.encode('utf-8')


def creer(role, dossier, phrase_de_passe, annee=None, rang=None):
    """Clé Ed25519 neuve, écrite seulement chiffrée (PKCS#8, AES-256-CBC, PBKDF2-HMAC-SHA512). La clé en clair ne
    passe que par un tube entre deux commandes OpenSSL."""
    import datetime
    identifiant = 'dp-%s-%s' % (role, annee or datetime.date.today().year) + ('-%d' % rang if rang and rang > 1 else '')
    cible = os.path.join(dossier, identifiant + '.pem')
    if os.path.exists(cible):
        raise Erreur('%s existe déjà : on n\'écrase jamais une clé' % cible)
    os.makedirs(dossier, exist_ok=True)
    claire = openssl('genpkey', '-algorithm', 'ed25519')
    chiffree = openssl('pkcs8', '-topk8', '-v2', 'aes-256-cbc', '-v2prf', 'hmacWithSHA512', '-iter', str(ITERATIONS),
                       '-passout', 'stdin', entree=phrase_de_passe + b'\n' + claire)
    del claire
    descripteur = os.open(cible, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descripteur, 'wb') as sortie:
        sortie.write(chiffree)
    return identifiant, cible, publique(cible, phrase_de_passe)


def publique(cle, phrase_de_passe):
    """Clé publique (32 octets, hexadécimal) d'un fichier de clé chiffré."""
    der = openssl('pkey', '-in', cle, '-passin', 'stdin', '-pubout', '-outform', 'DER', entree=phrase_de_passe + b'\n')
    if len(der) != 44 or not der.startswith(SPKI_ED25519):
        raise Erreur("%s n'est pas une clé Ed25519" % cle)
    return der[-32:].hex()


def verifier_signature(publique_hex, donnees, signature):
    with tempfile.TemporaryDirectory() as dossier:
        chemins = {n: os.path.join(dossier, n) for n in ('pub.der', 'm.bin', 's.bin')}
        for nom, contenu in (('pub.der', SPKI_ED25519 + bytes.fromhex(publique_hex)), ('m.bin', donnees), ('s.bin', signature)):
            with open(chemins[nom], 'wb') as sortie:
                sortie.write(contenu)
        try:
            sortie = openssl('pkeyutl', '-verify', '-pubin', '-keyform', 'DER', '-inkey', chemins['pub.der'], '-rawin',
                             '-in', chemins['m.bin'], '-sigfile', chemins['s.bin'])
        except Erreur:
            return False
        return b'Signature Verified Successfully' in sortie


def resume(charge):
    contenu = json.loads(charge.decode('utf-8'))
    lignes = ['  publication n° %s, émise le %s, valable jusqu\'au %s' % (contenu.get('numero'), contenu.get('emis'), contenu.get('expire')),
              '  script publié : %s' % (contenu.get('script') or {}).get('version')]
    for formule, pack in sorted((contenu.get('packs') or {}).items()):
        lignes.append('  %-9s %s  sha256 %s…  (script %s minimum)' % (formule, pack.get('fichier'), pack.get('sha256', '')[:16], pack.get('script_min')))
    for bloc in contenu.get('bloques') or []:
        lignes.append('  version bloquée : %s %s jusqu\'au %s' % (bloc.get('id'), bloc.get('versions'), bloc.get('jusqu_au')))
    if contenu.get('cles_revoquees'):
        lignes.append('  CLÉS RÉVOQUÉES : %s' % ', '.join(contenu['cles_revoquees']))
    return contenu, '\n'.join(lignes)


def signer(charge, cles):
    """cles : [(fichier .pem, identifiant, phrase)] -> enveloppe publiée (octets). Chaque signature est vérifiée par
    OpenSSL avec la clé publique tirée du même fichier avant d'être gardée."""
    contenu = json.loads(charge.decode('utf-8'))
    if contenu.get('type') != 'dark-prophet2/derniere' or not charge:
        raise Erreur("ce fichier n'est pas une publication DaRk-PrOphEt 2 à signer")
    signatures = []
    with tempfile.TemporaryDirectory() as dossier:
        fichier = os.path.join(dossier, 'charge.json')
        with open(fichier, 'wb') as sortie:
            sortie.write(charge)
        for cle, identifiant, phrase_de_passe in cles:
            if not IDENTIFIANT.match(identifiant):
                raise Erreur('identifiant inattendu : %s (dp-principale-AAAA ou dp-secours-AAAA)' % identifiant)
            signature = openssl('pkeyutl', '-sign', '-inkey', cle, '-passin', 'stdin', '-rawin', '-in', fichier,
                                entree=phrase_de_passe + b'\n')
            if len(signature) != 64 or not verifier_signature(publique(cle, phrase_de_passe), charge, signature):
                raise Erreur('signature avec %s non vérifiable : rien n\'est écrit' % identifiant)
            signatures.append({'cle': identifiant, 'signature': base64.b64encode(signature).decode('ascii')})
    return (json.dumps({'format': 1, 'charge': base64.b64encode(charge).decode('ascii'), 'signatures': signatures},
                       indent=1) + '\n').encode('utf-8')


def verifier(enveloppe, publiques):
    """{identifiant: hex} -> identifiants dont la signature est valide (vérifiée par OpenSSL)."""
    donnees = json.loads(enveloppe.decode('utf-8'))
    charge = base64.b64decode(donnees['charge'], validate=True)
    return [s['cle'] for s in donnees['signatures']
            if s['cle'] in publiques and verifier_signature(publiques[s['cle']], charge, base64.b64decode(s['signature'], validate=True))], charge


def essai():
    """Tout le parcours avec une clé jetable, dans un dossier temporaire effacé à la fin."""
    print(verifier_openssl())
    with tempfile.TemporaryDirectory() as dossier:
        phrase_essai = b'phrase-de-passe-d-essai-jetable'
        identifiant, cle, pub = creer('principale', dossier, phrase_essai, annee='0000')
        charge = json.dumps({'type': 'dark-prophet2/derniere', 'numero': 1, 'emis': '2026-01-01', 'expire': '2026-12-31',
                             'script': {'version': '2.0.0'}, 'packs': {}}).encode()
        enveloppe = signer(charge, [(cle, identifiant, phrase_essai)])
        valides, _ = verifier(enveloppe, {identifiant: pub})
        faux = json.loads(enveloppe)
        faux['charge'] = base64.b64encode(charge.replace(b'"numero": 1', b'"numero": 2')).decode()
        refusees, _ = verifier(json.dumps(faux).encode(), {identifiant: pub})
        try:
            publique(cle, b'mauvaise phrase')
            mauvaise = 'acceptée (ANOMALIE)'
        except Erreur:
            mauvaise = 'refusée'
    print('clé créée, chiffrée, signature vérifiée : %s ; contenu modifié : %s ; mauvaise phrase : %s ; dossier effacé'
          % ('OK' if valides == [identifiant] else 'ÉCHEC', 'refusé' if not refusees else 'ACCEPTÉ (ANOMALIE)', mauvaise))
    return valides == [identifiant] and not refusees and mauvaise == 'refusée'


def principal(arguments):
    if not arguments or arguments[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    commande, reste = arguments[0], arguments[1:]
    try:
        verifier_openssl()
        if commande == 'essai':
            return 0 if essai() else 1
        if commande == 'creer' and len(reste) in (2, 3) and reste[0] in ('principale', 'secours'):
            rang = int(reste[2]) if len(reste) == 3 and reste[2].isdigit() else None
            if len(reste) == 3 and not rang:
                raise Erreur('rang : un nombre (2 pour la deuxième clé de l\'année)')
            identifiant, cle, pub = creer(reste[0], reste[1], phrase(confirmer=True), rang=rang)
            print('Clé créée : %s (chiffrée)\nIdentifiant : %s\nClé publique : %s' % (cle, identifiant, pub))
            print("Transmets l'identifiant et la clé publique (rien de secret). Sauvegarde le fichier .pem chiffré hors "
                  "ligne (voir DISTRIBUTION.md) ; la phrase de passe se garde à part.")
            return 0
        if commande == 'publique' and len(reste) == 1:
            print(publique(reste[0], phrase()))
            return 0
        if commande == 'signer' and '-o' in reste:
            sortie = reste[reste.index('-o') + 1]
            reste = reste[:reste.index('-o')]
            if len(reste) < 3 or len(reste) % 2 != 1:
                raise Erreur('usage : signer <a-signer.json> <cle.pem> <identifiant> [<cle2.pem> <identifiant2>] -o <sortie>')
            with open(reste[0], 'rb') as source:
                charge = source.read()
            _, texte = resume(charge)
            print('Tu vas signer :\n' + texte)
            if input('Signer cette publication ? (tape oui) ').strip().lower() != 'oui':
                print('Rien n\'a été signé.')
                return 1
            cles = []
            for i in range(1, len(reste), 2):
                print('Clé %s :' % reste[i + 1])
                cles.append((reste[i], reste[i + 1], phrase()))
            enveloppe = signer(charge, cles)
            if os.path.exists(sortie):
                raise Erreur('%s existe déjà' % sortie)
            with open(sortie, 'wb') as fichier:
                fichier.write(enveloppe)
            print('Écrit : %s (aucun secret dedans : à transmettre tel quel).' % sortie)
            return 0
        if commande == 'verifier' and len(reste) >= 2:
            with open(reste[0], 'rb') as source:
                enveloppe = source.read()
            publiques = dict(r.split('=', 1) for r in reste[1:])
            valides, charge = verifier(enveloppe, publiques)
            print(resume(charge)[1])
            print('Signatures valides : %s' % (', '.join(valides) or 'AUCUNE'))
            return 0 if valides else 1
        print(__doc__)
        return 2
    except Erreur as erreur:
        print('ARRÊT : %s' % erreur)
        return 1


if __name__ == '__main__':
    sys.exit(principal(sys.argv[1:]))
