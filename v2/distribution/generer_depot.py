#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fabrique le dépôt Kodi de la 2.x :

    python3 v2/distribution/generer_depot.py               fabrique v2/depot/zips/, v2/repository.dark-prophet2-<v>.zip
                                                            et v2/index.html (adresse : https://dark-prophet.github.io/Kodi/v2/)
    python3 v2/distribution/generer_depot.py --verifier    refabrique à part et compare (CI) ; ne modifie rien
    python3 v2/distribution/generer_depot.py --publication contrôles de publication en plus (clés de l'éditeur présentes)

Contenu : script.dark-prophet2 (v2/script.dark-prophet2), repository.dark-prophet2 (v2/depot/), et les dépôts tiers
dont le script a besoin, copiés tels que publiés par leurs auteurs (v2/depot/tiers, voir PROVENANCE.json).
Reproductible (zips sans compression, dates figées). Les GARDER dernières versions de chaque extension restent dans
zips/ pour le dépannage ; le catalogue n'annonce que la dernière.

Pour le banc seulement : --script <dossier> --sortie <dossier> --adresse <url> --autoriser-cles-test (rien n'est
alors écrit dans le dépôt)."""
import argparse
import filecmp
import hashlib
import json
import os
import shutil
import sys
import tempfile
import zipfile
from xml.etree import ElementTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import commun as K  # noqa: E402

GARDER = 3


def controler_script(dossier, publication, autoriser_cles_test):
    racine = K.fiche(dossier)
    if racine.get('id') != K.ID_SCRIPT:
        raise K.Erreur('identifiant du script inattendu : %s' % racine.get('id'))
    if K.version(racine.get('version')) is None:
        raise K.Erreur('version du script illisible : %s' % racine.get('version'))
    valeurs = K.constantes_du_script(dossier)
    if valeurs.get('ID') != K.ID_SCRIPT:
        raise K.Erreur('constantes.ID différent de %s' % K.ID_SCRIPT)
    cles = valeurs.get('CLES_PUBLIQUES')
    if not isinstance(cles, dict):
        raise K.Erreur('CLES_PUBLIQUES illisible')
    if not autoriser_cles_test and ({h.lower() for _, h in cles.values()} & K.cles_de_test() or any(i.startswith('test') for i in cles)):
        raise K.Erreur('une clé de TEST est dans CLES_PUBLIQUES : jamais dans une version publiée')
    if publication:
        if not cles or not any(r == 'principale' for r, _ in cles.values()) or not any(r == 'secours' for r, _ in cles.values()):
            raise K.Erreur("publication : CLES_PUBLIQUES doit contenir la clé principale et la clé de secours de l'éditeur")
        if valeurs.get('PACKS_URL') != 'https://raw.githubusercontent.com/DaRk-PrOphEt/Kodi/main/v2/packs/':
            raise K.Erreur('publication : PACKS_URL inattendue (%s)' % valeurs.get('PACKS_URL'))
    elif not cles:
        print('ATTENTION : aucune clé publique dans le script (aucune interface ne sera acceptée) ; '
              'à remplir avant toute publication.')
    return racine.get('version')


def controler_tiers():
    with open(os.path.join(K.TIERS, 'PROVENANCE.json'), encoding='utf-8') as source:
        provenance = json.load(source)['archives']
    presents = sorted(f for f in os.listdir(K.TIERS) if f.endswith('.zip'))
    if presents != sorted(provenance):
        raise K.Erreur('dépôts tiers différents de PROVENANCE.json : %s / %s' % (presents, sorted(provenance)))
    for nom, info in provenance.items():
        if K.sha256(os.path.join(K.TIERS, nom)) != info['sha256']:
            raise K.Erreur('%s : empreinte différente de PROVENANCE.json (archive modifiée ?)' % nom)
        with zipfile.ZipFile(os.path.join(K.TIERS, nom)) as archive:
            if any(not i.filename.startswith(info['id'] + '/') for i in archive.infolist()):
                raise K.Erreur('%s : entrée hors du dossier %s' % (nom, info['id']))
            racine = ElementTree.fromstring(archive.read(info['id'] + '/addon.xml'))
        if (racine.get('id'), racine.get('version')) != (info['id'], info['version']):
            raise K.Erreur('%s : addon.xml ne correspond pas (%s %s)' % (nom, racine.get('id'), racine.get('version')))
    return provenance


def fiche_du_depot(adresse):
    texte = open(os.path.join(K.DEPOT, K.ID_DEPOT, 'addon.xml'), encoding='utf-8').read()
    if adresse != K.ADRESSE:
        texte = texte.replace(K.ADRESSE, adresse)
    return texte


def fabriquer(sortie, script, adresse, publication=False, autoriser_cles_test=False):
    """Écrit le dépôt complet dans `sortie` (vide) : zips/, repository.dark-prophet2-<v>.zip, index.html."""
    version_script = controler_script(script, publication, autoriser_cles_test)
    provenance = controler_tiers()
    zips = os.path.join(sortie, 'zips')
    os.makedirs(zips)
    fiches = []

    # Le dépôt : sa fiche (adresse du catalogue) est la seule différence entre la version publiée et celle du banc.
    depot = tempfile.mkdtemp()
    try:
        shutil.copy(os.path.join(K.DEPOT, K.ID_DEPOT, 'icon.png'), depot)
        with open(os.path.join(depot, 'addon.xml'), 'w', encoding='utf-8') as f:
            f.write(fiche_du_depot(adresse))
        for addon_id, dossier in ((K.ID_SCRIPT, script), (K.ID_DEPOT, depot)):
            racine = K.fiche(dossier)
            cible = os.path.join(zips, addon_id)
            os.makedirs(cible)
            K.zipper_dossier(dossier, addon_id, os.path.join(cible, '%s-%s.zip' % (addon_id, racine.get('version'))))
            shutil.copy(os.path.join(dossier, 'icon.png'), cible)
            fiches.append(racine)
        version_depot = K.fiche(depot).get('version')
    finally:
        shutil.rmtree(depot)
    for nom, info in sorted(provenance.items()):
        cible = os.path.join(zips, info['id'])
        os.makedirs(cible)
        shutil.copy(os.path.join(K.TIERS, nom), cible)   # octet pour octet
        with zipfile.ZipFile(os.path.join(K.TIERS, nom)) as archive:
            fiches.append(ElementTree.fromstring(archive.read(info['id'] + '/addon.xml')))
            for image in ('icon.png', 'fanart.jpg', 'resources/icon.png'):
                if info['id'] + '/' + image in archive.namelist():
                    with open(os.path.join(cible, os.path.basename(image)), 'wb') as f:
                        f.write(archive.read(info['id'] + '/' + image))

    ids = [f.get('id') for f in fiches]
    if len(set(ids)) != len(ids):
        raise K.Erreur('catalogue : identifiants en double (%s)' % ids)
    catalogue = ElementTree.Element('addons')
    for f in sorted(fiches, key=lambda f: f.get('id')):
        catalogue.append(f)
    ElementTree.indent(catalogue)
    xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + ElementTree.tostring(catalogue, encoding='unicode') + '\n'
    with open(os.path.join(zips, 'addons.xml'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(xml)
    with open(os.path.join(zips, 'addons.xml.md5'), 'w', newline='\n') as f:
        f.write(hashlib.md5(xml.encode('utf-8')).hexdigest())
    nom_zip = '%s-%s.zip' % (K.ID_DEPOT, version_depot)
    shutil.copy(os.path.join(zips, K.ID_DEPOT, nom_zip), os.path.join(sortie, nom_zip))
    with open(os.path.join(sortie, 'index.html'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('<!DOCTYPE html>\n<a href="%s">%s</a><br>\n' % (nom_zip, nom_zip))
    return version_script, nom_zip


def fichiers(dossier):
    return sorted(os.path.relpath(os.path.join(r, f), dossier) for r, _, fs in os.walk(dossier) for f in fs)


def installer(neuf):
    """Remplace le dépôt publié par celui fabriqué dans `neuf`, en gardant les GARDER dernières versions de chaque
    extension (anciennes archives : dépannage, restauration)."""
    anciens = {}
    if os.path.isdir(K.ZIPS):
        for addon_id in os.listdir(K.ZIPS):
            dossier = os.path.join(K.ZIPS, addon_id)
            if os.path.isdir(dossier):
                anciens[addon_id] = {f: os.path.join(dossier, f) for f in os.listdir(dossier) if f.endswith('.zip')}
    garde = tempfile.mkdtemp()
    try:
        for addon_id, archives in anciens.items():
            os.makedirs(os.path.join(garde, addon_id))
            for nom, chemin in archives.items():
                shutil.copy(chemin, os.path.join(garde, addon_id, nom))
        shutil.rmtree(K.ZIPS, ignore_errors=True)
        shutil.copytree(os.path.join(neuf, 'zips'), K.ZIPS)
        for addon_id in os.listdir(K.ZIPS):
            dossier = os.path.join(K.ZIPS, addon_id)
            if not os.path.isdir(dossier):
                continue
            for nom in os.listdir(os.path.join(garde, addon_id)) if os.path.isdir(os.path.join(garde, addon_id)) else ():
                if not os.path.exists(os.path.join(dossier, nom)):
                    shutil.copy(os.path.join(garde, addon_id, nom), dossier)
            versions = sorted((f for f in os.listdir(dossier) if f.endswith('.zip')),
                              key=lambda f: K.version(f[len(addon_id) + 1:-4]) or (0,))
            for nom in versions[:-GARDER]:
                if addon_id == K.ID_SCRIPT and nom == K.ID_SCRIPT + '-2.0.0.zip':
                    continue  # Archive de référence du test de compatibilité ZIP_200.
                os.remove(os.path.join(dossier, nom))
    finally:
        shutil.rmtree(garde)
    for ancien in os.listdir(K.V2):
        if ancien.startswith(K.ID_DEPOT + '-') and ancien.endswith('.zip'):
            os.remove(os.path.join(K.V2, ancien))
    for nom in os.listdir(neuf):
        if nom != 'zips':
            shutil.copy(os.path.join(neuf, nom), os.path.join(K.V2, nom))


def verifier(neuf):
    """Le dépôt présent est-il celui que les sources produisent ? (versions anciennes gardées exceptées)"""
    differences = []
    for relatif in fichiers(neuf):
        publie = os.path.join(K.DEPOT if relatif.startswith('zips' + os.sep) else K.V2, relatif)
        if not os.path.isfile(publie) or not filecmp.cmp(publie, os.path.join(neuf, relatif), shallow=False):
            differences.append(relatif)
    return differences


def principal(arguments=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--verifier', action='store_true')
    p.add_argument('--publication', action='store_true')
    p.add_argument('--script', default=K.SCRIPT)
    p.add_argument('--sortie')
    p.add_argument('--adresse', default=K.ADRESSE)
    p.add_argument('--autoriser-cles-test', action='store_true')
    a = p.parse_args(arguments)
    if (a.autoriser_cles_test or a.adresse != K.ADRESSE or a.script != K.SCRIPT) and not a.sortie:
        p.error('script, adresse ou clés de test du banc : --sortie obligatoire (jamais dans le dépôt)')
    neuf = tempfile.mkdtemp()
    try:
        cible = os.path.join(neuf, 'depot')
        try:
            version_script, nom_zip = fabriquer(cible, a.script, a.adresse, a.publication, a.autoriser_cles_test)
        except K.Erreur as erreur:
            print('REFUS : %s' % erreur)
            return 1
        if a.verifier:
            differences = verifier(cible)
            print('dépôt 2.x à jour' if not differences else 'dépôt 2.x différent des sources : %s' % differences[:10])
            return 1 if differences else 0
        if a.sortie:
            shutil.rmtree(a.sortie, ignore_errors=True)
            shutil.copytree(cible, a.sortie)
        else:
            installer(cible)
        print('script %s, %s' % (version_script, nom_zip))
        return 0
    finally:
        shutil.rmtree(neuf)


if __name__ == '__main__':
    sys.exit(principal())
