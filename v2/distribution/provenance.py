#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dépôts tiers copiés dans la 2.x (v2/depot/tiers) :

  python3 v2/distribution/provenance.py           hors ligne : archives présentes = PROVENANCE.json (empreintes, ids)
  python3 v2/distribution/provenance.py --amont   réseau (à la main, avant une publication) : chaque archive est
        retéléchargée à sa source officielle et comparée ; les catalogues de chaque dépôt sont lus pour signaler une
        version plus récente du dépôt ou des extensions dont le script dépend (Arctic Fuse 3, alkoFlix, Catch-up…).
Ne modifie rien : remplacer une archive est un geste volontaire (télécharger, vérifier, refaire PROVENANCE.json)."""
import hashlib
import json
import os
import re
import sys
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import commun as K  # noqa: E402
import generer_depot  # noqa: E402

# Extensions installées par le script, par dépôt (constantes.DEPOTS) : leurs versions servies sont signalées.
SUIVIES = ('skin.arctic.fuse.3', 'script.skinvariables', 'plugin.video.alkoflix', 'plugin.video.catchuptvandmore',
           'plugin.video.vstream', 'plugin.video.tidb', 'plugin.video.themoviedb.helper', 'script.module.dnspython')


def lire(url, maximum=20 * 1024 * 1024):
    with urllib.request.urlopen(url, timeout=30) as reponse:
        return reponse.read(maximum)


def catalogues(archive, addon_id):
    xml = archive.read(addon_id + '/addon.xml').decode('utf-8', 'replace')
    return re.findall(r'<info[^>]*>([^<]+)</info>', xml)


def versions(xml):
    trouvees = {}
    for balise in re.findall(r'<addon\s[^>]*>', xml):
        i, v = re.search(r'\sid="([^"]+)"', balise), re.search(r'\sversion="([^"]+)"', balise)
        if i and v:
            trouvees.setdefault(i.group(1), []).append(v.group(1))
    return trouvees


def amont():
    with open(os.path.join(K.TIERS, 'PROVENANCE.json'), encoding='utf-8') as source:
        provenance = json.load(source)['archives']
    ecarts = 0
    for nom, info in sorted(provenance.items()):
        try:
            octets = lire(info['source'])
            etat = 'identique' if hashlib.sha256(octets).hexdigest() == info['sha256'] else 'DIFFÉRENTE (republiée ?)'
        except OSError as erreur:
            etat = 'indisponible (%s)' % erreur
        ecarts += etat != 'identique'
        print('%-44s source officielle : %s' % (nom, etat))
        with zipfile.ZipFile(os.path.join(K.TIERS, nom)) as archive:
            for url in catalogues(archive, info['id']):
                try:
                    trouvees = versions(lire(url).decode('utf-8', 'replace'))
                except OSError as erreur:
                    print('    catalogue %s : indisponible (%s)' % (url, erreur))
                    continue
                propre = trouvees.get(info['id'])
                if propre and max(propre, key=K.version) != info['version']:
                    print('    %s : version %s annoncée par son catalogue (copie : %s)' % (info['id'], propre, info['version']))
                    ecarts += 1
                for addon_id in SUIVIES:
                    if addon_id in trouvees:
                        print('    %s %s  (%s)' % (addon_id, ', '.join(sorted(set(trouvees[addon_id]))), url.split('/')[-3]))
    return ecarts


def principal(arguments):
    try:
        generer_depot.controler_tiers()
    except K.Erreur as erreur:
        print('REFUS : %s' % erreur)
        return 1
    print('archives tierces conformes à PROVENANCE.json')
    if '--amont' in arguments:
        ecarts = amont()
        print('écarts avec l\'amont : %d' % ecarts)
    return 0


if __name__ == '__main__':
    sys.exit(principal(sys.argv[1:]))
