#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Préparation et contrôle des métadonnées signées (v2/packs/derniere.json). Ne publie RIEN : la mise en ligne est
un push sur main, fait seulement avec l'accord explicite de l'éditeur (voir v2/DISTRIBUTION.md, « Publier »).

  python3 v2/distribution/publier.py preparer [--numero N] [--emis AAAA-MM-JJ] [--jours 365] [--revoquer ID]
        écrit v2/distribution/a-signer.json : packs en place (version, taille, SHA-256), version du script, versions
        bloquées (v2/distribution/bloques.json). À signer par l'éditeur avec signer.py, sur son ordinateur.
  python3 v2/distribution/publier.py renouveler [--jours 365]
        avant l'expiration : mêmes packs et fonds, numéro suivant, nouvelles dates -> a-signer.json (à signer).
  python3 v2/distribution/publier.py anciens [--supprimer] [--hors-ligne]
        liste les packs retirables (plus de 3 versions de retard ET annoncés ni par la publication locale ni par
        celle en ligne) ; --supprimer demande une confirmation explicite.
  python3 v2/distribution/publier.py recevoir <derniere.json signé>
        contrôle complet (ci-dessous) puis copie dans v2/packs/derniere.json.
  python3 v2/distribution/publier.py verifier [--fichier F] [--distant URL] [--cles-test] [--alerte]
        signature (clés du script), règles du script lui-même, archives présentes et identiques à celles annoncées,
        cohérence avec le script et le générateur ; --distant : les mêmes contrôles sur les fichiers servis en ligne
        (contrôle final après publication).
"""
import argparse
import base64
import datetime
import hashlib
import io
import json
import os
import re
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
    with open(fichier, 'rb') as source:
        return json.loads(base64.b64decode(json.loads(source.read())['charge']))


def formule_du_manifeste(cle, version_pack):
    """Formule écrite dans le manifeste d'un pack publié sous `cle`. Depuis la 2.0.1, l'interface unique est publiée
    sous la clé « full » (un script 2.0.0 n'admet que allegee, standard et full) ; avant, la clé était la formule."""
    return 'unique' if cle == 'full' and K.version(version_pack) >= (2, 0, 1) else cle


def entree_pack(chemin, formule):
    with open(chemin, 'rb') as source:
        octets = source.read()
    with zipfile.ZipFile(io.BytesIO(octets)) as archive:
        manifeste = json.loads(archive.read('manifeste.json'))
    if manifeste.get('formule') != formule:
        raise K.Erreur('%s : manifeste prévu pour %s' % (os.path.basename(chemin), manifeste.get('formule')))
    return {'version': manifeste['version_pack'], 'fichier': os.path.basename(chemin), 'sha256': hashlib.sha256(octets).hexdigest(),
            'taille': len(octets), 'script_min': manifeste['script_min']}


def fonds_publies():
    """Fonds d'écran distribués (v2/packs/fonds) : {fichier: {sha256, taille}}."""
    dossier = os.path.join(K.PACKS, 'fonds')
    fonds = {}
    for nom in sorted(os.listdir(dossier)) if os.path.isdir(dossier) else ():
        with open(os.path.join(dossier, nom), 'rb') as source:
            octets = source.read()
        fonds[nom] = {'sha256': hashlib.sha256(octets).hexdigest(), 'taille': len(octets)}
    return fonds


def preparer(numero=None, emis=None, jours=365, revoquer=()):
    generer, definition = generateur()
    if generer.principal(['--verifier']) != 0:
        raise K.Erreur('packs différents de la définition : relancer generer.py (nouvelle VERSION_PACK)')
    avant = lire_charge(K.METADONNEES) if os.path.isfile(K.METADONNEES) else {}
    precedent = avant.get('numero', 0)
    numero = numero or precedent + 1
    if numero <= precedent:
        raise K.Erreur('numéro %d : la publication en place porte déjà le n° %d' % (numero, precedent))
    emis = emis or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    expire = (datetime.date.fromisoformat(emis) + datetime.timedelta(days=jours)).isoformat()
    bloques = json.load(open(BLOQUES, encoding='utf-8')) if os.path.isfile(BLOQUES) else []
    contenu = {'type': 'dark-prophet2/derniere', 'numero': numero, 'emis': emis, 'expire': expire,
               'script': {'version': K.fiche(K.SCRIPT).get('version')},
               'packs': {definition.CLES_PUBLIEES[f]: entree_pack(os.path.join(K.PACKS, generer.nom_pack(f)), f)
                         for f in definition.FORMULES},
               'fonds': fonds_publies(), 'bloques': bloques, 'cles_revoquees': sorted(revoquer)}
    for cle, pack in sorted((avant.get('packs') or {}).items()):
        # Clés qui ne sont plus fabriquées (allegee et standard 2.0.0) : recopiées telles quelles, pour les appareils
        # encore en 2.0.0 (Kodi met le script à jour de lui-même, mais pas toujours tout de suite). À garder au moins
        # jusqu'au renouvellement de décembre 2027 ; les archives sont contrôlées plus bas (verifier_contenu).
        contenu['packs'].setdefault(cle, pack)
    for nom, fond in (avant.get('fonds') or {}).items():
        if nom in contenu['fonds'] and contenu['fonds'][nom] != fond:
            # Un appareil peut lire l'ancien derniere.json et le nouveau fichier (caches) : jamais deux images sous un nom.
            raise K.Erreur('fond %s modifié sous le même nom : le publier sous un nouveau nom' % nom)
    charge = json.dumps(contenu, ensure_ascii=False, sort_keys=True, indent=1).encode('utf-8') + b'\n'
    verifier_contenu(contenu, K.modules_du_script(), avec_archives=True)
    with open(A_SIGNER, 'wb') as sortie:
        sortie.write(charge)
    return contenu, hashlib.sha256(charge).hexdigest()


def renouveler(jours=365):
    """Avant l'expiration : mêmes packs, mêmes fonds, nouveau numéro et nouvelles dates. Refuse si quelque chose
    d'autre a changé (c'est alors une vraie publication : `preparer`)."""
    if not os.path.isfile(K.METADONNEES):
        raise K.Erreur('aucune publication en place à renouveler')
    avant = lire_charge(K.METADONNEES)
    contenu, empreinte = preparer(jours=jours)
    for cle in ('packs', 'fonds', 'script', 'bloques'):
        if contenu.get(cle) != avant.get(cle):
            os.remove(A_SIGNER)
            raise K.Erreur('%s a changé depuis la publication n° %d : utiliser « preparer »' % (cle, avant['numero']))
    return contenu, empreinte


GARDER_PACKS = 3
# Archives publiées utilisées par les tests de migration et de compatibilité.
PACKS_DE_REFERENCE = {'af3-allegee-2.0.0.zip', 'af3-standard-2.0.0.zip', 'af3-full-2.0.0.zip',
                      'af3-full-2.0.1.zip', 'af3-full-2.0.2.zip'}


def anciens_packs(references=()):
    """Packs de v2/packs qu'on peut retirer : plus de GARDER_PACKS versions de retard pour leur formule ET annoncés
    par aucune des métadonnées `references` (contenus signés : celle en place, celle en ligne…)."""
    gardes = {p['fichier'] for c in references for p in (c.get('packs') or {}).values()}
    par_formule = {}
    for nom in os.listdir(K.PACKS):
        m = re.match(r'^af3-([a-z]+)-(\d+\.\d+\.\d+)\.zip$', nom)
        if m:
            par_formule.setdefault(m.group(1), []).append((K.version(m.group(2)), nom))
    retirables = []
    for versions in par_formule.values():
        for _, nom in sorted(versions, reverse=True)[GARDER_PACKS:]:
            if nom not in gardes and nom not in PACKS_DE_REFERENCE:
                retirables.append(nom)
    return sorted(retirables)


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
        raison = m.archives.verifier_pack(zipfile.ZipFile(io.BytesIO(octets)), formule_du_manifeste(formule, pack['version']),
                                          contenu['script']['version'], pack['version'])
        if raison:
            raise K.Erreur('%s refusé par le script : %s' % (pack['fichier'], raison))
    for nom, fond in (contenu.get('fonds') or {}).items() if avec_archives else ():
        octets = (lire or (lambda n: open(os.path.join(K.PACKS, n), 'rb').read()))('fonds/' + nom)
        if len(octets) != fond['taille'] or hashlib.sha256(octets).hexdigest() != fond['sha256']:
            raise K.Erreur('fond %s différent de celui annoncé' % nom)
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
        contenu, charge, valides = m.signature.ouvrir(enveloppe, cles, {h.lower() for h in m.constantes.CLES_REVOQUEES})   # comme l'appareil (mises_a_jour.accepter)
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
    n = s.add_parser('renouveler')
    n.add_argument('--jours', type=int, default=365)
    an = s.add_parser('anciens')
    an.add_argument('--distant', default='https://raw.githubusercontent.com/DaRk-PrOphEt/Kodi/main/v2/packs/')
    an.add_argument('--hors-ligne', action='store_true', help='sans lire la publication en ligne')
    an.add_argument('--supprimer', action='store_true', help='supprime après confirmation (tape oui)')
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
        if a.commande == 'renouveler':
            contenu, empreinte = renouveler(a.jours)
            print('%s écrit : renouvellement n° %d (mêmes packs), %s -> %s, sha256 %s. À signer comme d\'habitude.'
                  % (os.path.relpath(A_SIGNER, K.RACINE), contenu['numero'], contenu['emis'], contenu['expire'], empreinte))
            return 0
        if a.commande == 'anciens':
            references = [lire_charge(K.METADONNEES)] if os.path.isfile(K.METADONNEES) else []
            if not a.hors_ligne:
                # La publication en ligne compte aussi : elle peut encore être servie par les caches.
                enveloppe = urllib.request.urlopen(a.distant.rstrip('/') + '/derniere.json', timeout=30).read()
                references.append(json.loads(base64.b64decode(json.loads(enveloppe)['charge'])))
            retirables = anciens_packs(references)
            if not retirables:
                print('aucun ancien pack à retirer')
                return 0
            taille = sum(os.path.getsize(os.path.join(K.PACKS, nom)) for nom in retirables)
            print('Packs retirables (%d Ko), annoncés par aucune métadonnée lue :' % (taille // 1024))
            for nom in retirables:
                print('  ' + nom)
            if a.supprimer and input('Supprimer ces fichiers ? (tape oui) ').strip().lower() == 'oui':
                for nom in retirables:
                    os.remove(os.path.join(K.PACKS, nom))
                print('supprimés : à committer avec la prochaine publication')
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
