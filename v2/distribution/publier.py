#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Préparation et contrôle des métadonnées signées (v2/packs/derniere.json). Ne publie RIEN : la mise en ligne est
un push sur main, fait seulement avec l'accord explicite de l'éditeur (voir v2/DISTRIBUTION.md, « Publier »).

  python3 v2/distribution/publier.py preparer [--numero N] [--emis AAAA-MM-JJ] [--jours 365] [--revoquer ID]
        écrit v2/distribution/a-signer.json : packs en place (version, taille, SHA-256), version du script, versions
        bloquées (v2/distribution/bloques.json). À signer par l'éditeur avec signer.py, sur son ordinateur.
  python3 v2/distribution/publier.py recevoir <derniere.json signé>
        contrôle complet (ci-dessous) puis copie dans v2/packs/derniere.json.
  python3 v2/distribution/publier.py verifier [--fichier F] [--distant URL] [--cles-test] [--alerte]
        signature (clés du script), règles du script lui-même, archives présentes et identiques à celles annoncées,
        cohérence avec le script et le générateur ; --distant : les mêmes contrôles sur les fichiers servis en ligne
        (contrôle final après publication).
"""
import argparse
import datetime
import hashlib
import io
import json
import os
import sys
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import commun as K  # noqa: E402

A_SIGNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'a-signer.json')
BLOQUES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bloques.json')
AVERTIR = 60   # jours avant l'expiration : la CI prévient qu'il faudra republier


def generateur():
    sys.path.insert(0, os.path.join(K.V2, 'generateur'))
    import generer
    import definition
    return generer, definition


def lire_charge(fichier):
    """Contenu signé d'un derniere.json (sans vérifier : pour le numéro précédent seulement)."""
    import base64
    with open(fichier, 'rb') as source:
        return json.loads(base64.b64decode(json.loads(source.read())['charge']))


def entree_pack(chemin, formule):
    with open(chemin, 'rb') as source:
        octets = source.read()
    with zipfile.ZipFile(io.BytesIO(octets)) as archive:
        manifeste = json.loads(archive.read('manifeste.json'))
    if manifeste.get('formule') != formule:
        raise K.Erreur('%s : manifeste prévu pour %s' % (os.path.basename(chemin), manifeste.get('formule')))
    return {'version': manifeste['version_pack'], 'fichier': os.path.basename(chemin), 'sha256': hashlib.sha256(octets).hexdigest(),
            'taille': len(octets), 'script_min': manifeste['script_min']}


def preparer(numero=None, emis=None, jours=365, revoquer=()):
    generer, definition = generateur()
    if generer.principal(['--verifier']) != 0:
        raise K.Erreur('packs différents de la définition : relancer generer.py (nouvelle VERSION_PACK)')
    precedent = lire_charge(K.METADONNEES)['numero'] if os.path.isfile(K.METADONNEES) else 0
    numero = numero or precedent + 1
    if numero <= precedent:
        raise K.Erreur('numéro %d : la publication en place porte déjà le n° %d' % (numero, precedent))
    emis = emis or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    expire = (datetime.date.fromisoformat(emis) + datetime.timedelta(days=jours)).isoformat()
    bloques = json.load(open(BLOQUES, encoding='utf-8')) if os.path.isfile(BLOQUES) else []
    contenu = {'type': 'dark-prophet2/derniere', 'numero': numero, 'emis': emis, 'expire': expire,
               'script': {'version': K.fiche(K.SCRIPT).get('version')},
               'packs': {f: entree_pack(os.path.join(K.PACKS, generer.nom_pack(f)), f) for f in definition.FORMULES},
               'bloques': bloques, 'cles_revoquees': sorted(revoquer)}
    charge = json.dumps(contenu, ensure_ascii=False, sort_keys=True, indent=1).encode('utf-8') + b'\n'
    verifier_contenu(contenu, K.modules_du_script(), avec_archives=True)
    with open(A_SIGNER, 'wb') as sortie:
        sortie.write(charge)
    return contenu, hashlib.sha256(charge).hexdigest()


def verifier_contenu(contenu, m, avec_archives=True, lire=None):
    """Règles du script (dp.mises_a_jour.valider) + cohérence avec ce qui est publié. Renvoie les avertissements."""
    try:
        m.mises_a_jour.valider(contenu)
    except m.mises_a_jour.Refus as erreur:
        raise K.Erreur('contenu refusé par le script : %s' % erreur)
    avertissements = []
    version_script = K.fiche(K.SCRIPT).get('version')
    if contenu['script']['version'] != version_script:
        avertissements.append('script annoncé %s, script du dépôt %s' % (contenu['script']['version'], version_script))
    numero_min = K.constantes_du_script().get('NUMERO_MIN', 0)
    if contenu['numero'] < numero_min:
        raise K.Erreur('n° %d inférieur au NUMERO_MIN du script (%d) : refusé par tous les appareils' % (contenu['numero'], numero_min))
    for formule, pack in contenu['packs'].items():
        if K.version(pack['script_min']) > K.version(contenu['script']['version']):
            raise K.Erreur('%s demande le script %s, plus récent que celui publié' % (formule, pack['script_min']))
        if not avec_archives:
            continue
        octets = (lire or (lambda nom: open(os.path.join(K.PACKS, nom), 'rb').read()))(pack['fichier'])
        if len(octets) != pack['taille'] or hashlib.sha256(octets).hexdigest() != pack['sha256']:
            raise K.Erreur('%s : archive différente de celle annoncée' % pack['fichier'])
        raison = m.archives.verifier_pack(zipfile.ZipFile(io.BytesIO(octets)), formule, contenu['script']['version'], pack['version'])
        if raison:
            raise K.Erreur('%s refusé par le script : %s' % (pack['fichier'], raison))
    restant = (datetime.date.fromisoformat(contenu['expire']) - datetime.datetime.now(datetime.timezone.utc).date()).days
    if restant < 0:
        raise K.Erreur('publication expirée depuis le %s : les appareils la refusent (republier)' % contenu['expire'])
    if restant < AVERTIR:
        avertissements.append('expire dans %d jours (%s) : préparer une nouvelle publication' % (restant, contenu['expire']))
    return avertissements


def controler_revocation(contenu, valides, cles, m):
    """Une révocation n'a d'effet sur les appareils que signée par la clé de secours : sinon, refus ici."""
    if contenu.get('cles_revoquees') and 'secours' not in m.signature.roles(valides, cles):
        raise K.Erreur("révocation signée sans la clé de secours : les appareils l'ignoreraient")


def verifier(fichier=K.METADONNEES, distant=None, cles_test=False):
    m = K.modules_du_script()
    if distant:
        base = distant.rstrip('/') + '/'
        enveloppe = urllib.request.urlopen(base + 'derniere.json', timeout=30).read()
        lire = lambda nom: urllib.request.urlopen(base + nom, timeout=60).read()   # noqa: E731
    else:
        with open(fichier, 'rb') as source:
            enveloppe = source.read()
        lire = None
    if cles_test:
        sys.path.insert(0, os.path.join(K.V2, 'tests'))
        import cles_test
        cles = cles_test.CLES
    else:
        cles = m.constantes.CLES_PUBLIQUES
    try:
        contenu, charge, valides = m.signature.ouvrir(enveloppe, cles, set(m.constantes.CLES_REVOQUEES))
    except m.signature.Refus as erreur:
        raise K.Erreur('signature : %s' % erreur)
    avertissements = verifier_contenu(contenu, m, True, lire)
    return contenu, valides, avertissements


def principal(arguments=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest='commande', required=True)
    a = s.add_parser('preparer')
    a.add_argument('--numero', type=int)
    a.add_argument('--emis')
    a.add_argument('--jours', type=int, default=365)
    a.add_argument('--revoquer', action='append', default=[])
    r = s.add_parser('recevoir')
    r.add_argument('fichier')
    v = s.add_parser('verifier')
    v.add_argument('--fichier', default=K.METADONNEES)
    v.add_argument('--distant')
    v.add_argument('--cles-test', action='store_true')
    v.add_argument('--alerte', action='store_true', help='échec si une expiration approche (CI hebdomadaire)')
    a = p.parse_args(arguments)
    try:
        if a.commande == 'preparer':
            contenu, empreinte = preparer(a.numero, a.emis, a.jours, a.revoquer)
            print('%s écrit : publication n° %d, %s -> %s, sha256 %s' % (os.path.relpath(A_SIGNER, K.RACINE), contenu['numero'],
                                                                     contenu['emis'], contenu['expire'], empreinte))
            for formule, pack in sorted(contenu['packs'].items()):
                print('  %-9s %s  %s' % (formule, pack['fichier'], pack['sha256'][:16]))
            return 0
        if a.commande == 'recevoir':
            contenu, valides, avertissements = verifier(a.fichier)
            m = K.modules_du_script()
            controler_revocation(contenu, valides, m.constantes.CLES_PUBLIQUES, m)
            if os.path.isfile(K.METADONNEES) and lire_charge(K.METADONNEES)['numero'] >= contenu['numero']:
                raise K.Erreur('n° %d déjà dépassé par la publication en place' % contenu['numero'])
            with open(a.fichier, 'rb') as source, open(K.METADONNEES, 'wb') as sortie:
                sortie.write(source.read())
            print('accepté (n° %d, signé par %s) -> v2/packs/derniere.json' % (contenu['numero'], ', '.join(valides)))
        else:
            contenu, valides, avertissements = verifier(a.fichier, a.distant, a.cles_test)
            print('métadonnées valides : n° %d, signées par %s' % (contenu['numero'], ', '.join(valides)))
            if a.alerte and avertissements:
                for avertissement in avertissements:
                    print('ATTENTION : %s' % avertissement)
                return 1
        for avertissement in avertissements:
            print('ATTENTION : %s' % avertissement)
        return 0
    except (K.Erreur, OSError, ValueError, KeyError) as erreur:
        print('REFUS : %s' % erreur)
        return 1


if __name__ == '__main__':
    sys.exit(principal())
