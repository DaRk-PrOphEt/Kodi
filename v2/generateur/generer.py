#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Générateur du pack de l'interface unique (2.0.1 et suivantes) à partir de definition.py et du socle.

    python3 v2/generateur/generer.py            fabrique v2/packs/af3-full-<VERSION_PACK>.zip (clé publiée « full »)
    python3 v2/generateur/generer.py --verifier  refabrique en mémoire et compare au pack présent (identique ?)

Les packs 2.0.0 (allegee, standard, full) ne sont plus fabriqués : publiés, ils restent tels quels.

Déterministe : à définition et socle identiques, octets identiques (ordre trié, dates figées, JSON stable).
Chaque pack est contrôlé avant d'être écrit (controler) ; une erreur arrête tout, aucun pack partiel n'est écrit.
Un pack publié ne change plus jamais : toute modification de la définition demande une nouvelle VERSION_PACK
(--verifier le signale). Les anciennes versions restent à côté (v2/distribution/generer_depot.py en garde un nombre
limité) ; les métadonnées signées désignent la version à installer (v2/distribution/publier.py).
"""
import hashlib
import io
import json
import os
import re
import sys
import zipfile
from xml.etree import ElementTree

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import definition as D  # noqa: E402

VERSION_PACK = '2.0.2'
SCRIPT_MIN = '2.0.2'
HABILLAGE = {'skin.arctic.fuse.3': '3.7.2', 'script.skinvariables': '2.3.19'}   # versions avec lesquelles le pack est testé (banc, 2.0.1)
SORTIE = os.path.join(os.path.dirname(ICI), 'packs')
NOEUDS = 'addon_data/script.skinvariables/nodes/%s/' % D.SKIN
REGLAGES = 'addon_data/%s/settings.xml' % D.SKIN
VUES = 'addon_data/script.skinvariables/%s-viewtypes.json' % D.SKIN
MARQUEUR = NOEUDS + 'dark-prophet2.json'
DATE = (2020, 1, 1, 0, 0, 0)
# Ce qui ne doit jamais se trouver dans un pack.
INTERDITS = ('api_key', 'alkodicons.coal', 'script.dark-prophet,', 'script.dark-prophet)', 'LoadProfile', 'rmcbfmplay',
             '/storage/', '/home/', 'C:\\', 'password', 'token', 'mdp', '@')
MEDIAS_SCRIPT = 'special://home/addons/script.dark-prophet2/resources/media/'
# Extensions facultatives : jamais appelées directement depuis l'interface (elles peuvent manquer), toujours par le script.
FACULTATIVES = ('plugin.video.vstream', 'plugin.video.tidb', 'script.module.dnspython')


class PackInvalide(Exception):
    pass


def json_stable(donnees):
    return (json.dumps(donnees, indent=4, ensure_ascii=False, sort_keys=False) + '\n').encode('utf-8')


def reglages(formule):
    """socle/settings.xml avec les réglages de la formule (valeurs remplacées, ou ajoutées si absentes)."""
    with open(os.path.join(ICI, 'socle', 'settings.xml'), encoding='utf-8') as source:
        xml = source.read()
    for cle, valeur in sorted(D.REGLAGES[formule].items()):
        echappee = valeur.replace('&', '&amp;').replace('<', '&lt;')
        motif = re.compile(r'(<setting id="%s"(?: type="\w+")?)(?: default="true")?(?:>[^<]*</setting>| */>)' % re.escape(cle))
        if motif.search(xml):
            xml = motif.sub(lambda m: '%s>%s</setting>' % (m.group(1), echappee), xml, count=1)
        else:
            xml = xml.replace('</settings>', '    <setting id="%s" type="string">%s</setting>\n</settings>' % (cle, echappee))
    return xml.encode('utf-8')


def rubriques():
    hubs = []
    for numero, (fenetre, label, icone, chemin) in enumerate(D.RUBRIQUES):
        hubs.append({'label': label, 'icon': D.icone_skin(icone), 'path': chemin, 'target': 'videos', 'window': fenetre,
                     'slot': fenetre[2:], 'disabled': '', 'guid': 'guid-dphub' + fenetre})
    # Live TV / PVR d'Arctic Fuse 3 : présent mais masqué (aucun PVR installé).
    hubs.insert(5, {'label': '$LOCALIZE[31085] / PVR', 'icon': D.icone_skin('livetv'), 'path': '', 'target': '', 'window': '1107',
                    'slot': '07', 'disabled': 'True', 'guid': 'guid-5ecb16a4'})
    return hubs


def fichiers(formule):
    """{chemin dans le pack : octets} de l'interface, manifeste non compris."""
    sortie = {REGLAGES: reglages(formule)}
    with open(os.path.join(ICI, 'socle', 'viewtypes.json'), 'rb') as source:
        sortie[VUES] = source.read()
    noeud = lambda nom, donnees: sortie.__setitem__(NOEUDS + 'skinvariables-shortcut-%s.json' % nom, json_stable(donnees))
    noeud('hubs', rubriques())
    noeud('powermenu', D.OPTIONS)
    noeud('searchwidgets', D.RECHERCHE)
    rangees = D.rangees(formule)
    menus = D.sous_menus(formule)
    adresses = ''.join(x['path'] for x in [e for r in rangees.values() for e in r] + [e for m in menus.values() for e in m])
    en_tuiles = set(re.findall(r'menu=(\w+)tuilessubmenu&', adresses))
    for menu, entrees in sorted(menus.items()):
        inconnues = [e['icon'] for e in entrees if e['icon'] not in D.TUILES]
        if inconnues:
            raise PackInvalide('sous-menu %s : icônes inconnues %r' % (menu, inconnues))
        if menu in D.MENUS_LATERAUX:
            noeud(menu + 'submenu', D.en_liste(entrees) if D.SOUS_MENUS_LATERAUX else [])
        if menu in en_tuiles:
            noeud(menu + 'tuilessubmenu', entrees)
    for page, r in sorted(rangees.items()):
        noeud(page + 'widgets', r)
    # Marqueur : posé par la même transaction que l'interface, il dit au script quelle interface est réellement en place.
    sortie[MARQUEUR] = json_stable({'formule': formule, 'version_pack': VERSION_PACK})
    return sortie


def controler(formule, contenu):
    """Lève PackInvalide au premier défaut. Règles : racines, interdits, JSON/XML lisibles, renvois vers des menus
    existants, icônes connues ; aucune rangée dynamique ni Spotlight ; aucun appel direct à une extension facultative."""
    for chemin, octets in contenu.items():
        if not (chemin == REGLAGES or chemin == VUES or (chemin.startswith(NOEUDS) and chemin.endswith('.json'))):
            raise PackInvalide('%s : fichier non autorisé' % chemin)
        texte = octets.decode('utf-8')
        # Seule exception à « /home/ » : les images livrées avec notre script (logos), adresse Kodi et non chemin local.
        relatif = texte.replace(MEDIAS_SCRIPT, 'special://')
        if '/../' in texte:
            raise PackInvalide('%s : chemin remontant (..)' % chemin)
        for interdit in INTERDITS:
            if interdit in relatif:
                raise PackInvalide('%s : contient %r' % (chemin, interdit))
        for extension in FACULTATIVES:
            if extension in texte:
                raise PackInvalide('%s : %s appelé directement (extension facultative)' % (chemin, extension))
        if chemin.endswith('.json'):
            json.loads(texte)
        else:
            ElementTree.fromstring(octets)
    menus = {c[len(NOEUDS) + len('skinvariables-shortcut-'):-len('.json')] for c in contenu if c.startswith(NOEUDS)}
    for chemin, octets in contenu.items():
        if not chemin.startswith(NOEUDS) or chemin == MARQUEUR:
            continue
        for e in json.loads(octets):
            icone = e.get('icon', '')
            # Menus en tuiles : seulement les icônes « Default… », lisibles sur la tuile blanche de l'élément choisi.
            if chemin.endswith('tuilessubmenu.json') and icone not in D.TUILES:
                raise PackInvalide('%s : icône illisible au focus ou inconnue %r' % (chemin, icone))
            elif chemin.endswith('submenu.json') and not chemin.endswith('tuilessubmenu.json') and not icone.startswith('special://skin/extras/icons/'):
                raise PackInvalide('%s : icône trop grande dans le menu latéral %r' % (chemin, icone))
            if not (icone.startswith('special://skin/extras/icons/') or icone in D.TUILES):
                raise PackInvalide('%s : icône inattendue %r' % (chemin, icone))
            renvoi = re.search(r'get_shortcuts_node&menu=([\w]+)&', e.get('path', ''))
            if renvoi and renvoi.group(1) not in menus:
                raise PackInvalide('%s : menu %s absent' % (chemin, renvoi.group(1)))
            if chemin.endswith('widgets.json') and 'searchwidgets' not in chemin:
                if not e.get('path', '').startswith('plugin://script.skinvariables/?info=get_shortcuts_node'):
                    raise PackInvalide('%s : rangée dynamique (%s)' % (chemin, e.get('label')))
    valeurs = {s.get('id').lower(): (s.text or '') for s in ElementTree.fromstring(contenu[REGLAGES]).iter('setting')}
    if valeurs.get('homeswitcher.home.spotlight.path') != 'noop' or valeurs.get('homeswitcher.home.spotlight.target'):
        raise PackInvalide('Spotlight à l\'accueil')


def fabriquer(formule):
    contenu = fichiers(formule)
    controler(formule, contenu)
    manifeste = {'format': 1, 'formule': formule, 'version_pack': VERSION_PACK, 'script_min': SCRIPT_MIN, 'habillage': HABILLAGE,
                 'fichiers': {nom: hashlib.sha256(octets).hexdigest() for nom, octets in sorted(contenu.items())}}
    contenu['manifeste.json'] = json_stable(manifeste)
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, 'w', zipfile.ZIP_STORED) as archive:
        for nom in sorted(contenu):
            info = zipfile.ZipInfo(nom, DATE)
            # Sans compression : les octets ne dépendent pas de la version de zlib (pack reproductible sur toute machine).
            info.compress_type, info.external_attr, info.create_system = zipfile.ZIP_STORED, 0o644 << 16, 3
            archive.writestr(info, contenu[nom])
    return tampon.getvalue()


def controler_socle():
    for nom in sorted(os.listdir(os.path.join(ICI, 'socle'))):
        with open(os.path.join(ICI, 'socle', nom), encoding='utf-8') as source:
            texte = source.read()
        for interdit in INTERDITS:
            if interdit in texte:
                raise PackInvalide('socle/%s : contient %r' % (nom, interdit))


def nom_pack(formule, version=VERSION_PACK):
    """Nom publié : celui qu'un script 2.0.0 attend pour la clé (af3-<clé>-<version>.zip)."""
    return 'af3-%s-%s.zip' % (D.CLES_PUBLIEES.get(formule, formule), version)


def principal(arguments):
    controler_socle()
    packs = {f: fabriquer(f) for f in D.FORMULES}   # tout est contrôlé avant d'écrire quoi que ce soit
    if '--verifier' in arguments:
        differents = []
        for formule, octets in packs.items():
            chemin = os.path.join(SORTIE, nom_pack(formule))
            if not os.path.isfile(chemin) or open(chemin, 'rb').read() != octets:
                differents.append(formule)
        print('packs à jour' if not differents else 'packs différents de la définition : %s' % ', '.join(differents))
        return 1 if differents else 0
    os.makedirs(SORTIE, exist_ok=True)
    for formule, octets in packs.items():
        chemin = os.path.join(SORTIE, nom_pack(formule))
        if os.path.isfile(chemin) and open(chemin, 'rb').read() != octets and '--remplacer' not in arguments:
            raise PackInvalide('%s existe déjà avec un autre contenu : un pack publié ne change jamais, monter '
                               'VERSION_PACK (ou --remplacer pour un pack jamais publié)' % os.path.basename(chemin))
        with open(chemin + '.tmp', 'wb') as sortie:
            sortie.write(octets)
        os.replace(chemin + '.tmp', chemin)
        print('%s  %6d octets  sha256 %s' % (nom_pack(formule), len(octets), hashlib.sha256(octets).hexdigest()))
    return 0


if __name__ == '__main__':
    sys.exit(principal(sys.argv[1:]))
