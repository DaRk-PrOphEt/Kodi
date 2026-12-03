# -*- coding: utf-8 -*-
"""Fond d'écran de l'interface (une image fixe : aucun effet sur la fluidité). Le choix est retenu pour les
mises à jour. Le reste de l'interface (menus, rubriques, menu Options) vient des packs de chaque formule."""
import hashlib
import os
import re
from http.client import HTTPException
from urllib.error import URLError

import xbmc

from dp import archives
from dp import constantes as C
from dp import kodi

FOND_HABILLAGE = 'special://skin/extras/backgrounds/blur/purple_blur.jpg'   # celui des packs, natif d'AF3
SANS = 'aucun'


def telecharger_fond(fichier):
    """Télécharge un fond d'écran publié, vérifié contre la taille et l'empreinte signées (métadonnées). Renvoie son
    chemin ; sinon l'image déjà en place s'il y en a une, ou None."""
    from dp import mises_a_jour
    cible = os.path.join(C.NOS_DONNEES, fichier)
    publie = mises_a_jour.fond_publie(fichier)
    try:
        if publie is None:
            raise OSError('fond absent des métadonnées signées')
        donnees = archives.telecharger(C.PACKS_URL + 'fonds/' + fichier, publie['taille'])
        if donnees is None or len(donnees) != publie['taille'] or hashlib.sha256(donnees).hexdigest() != publie['sha256']:
            raise OSError('image différente de celle publiée')
        os.makedirs(C.NOS_DONNEES, exist_ok=True)
        # Reçu en entier, écrit à côté puis renommé : une coupure ne laisse pas une image tronquée.
        with open(cible + '.tmp', 'wb') as sortie:
            sortie.write(donnees)
        os.replace(cible + '.tmp', cible)
    except (URLError, OSError, HTTPException) as erreur:
        kodi.log('fond %s : %r' % (fichier, erreur))
        return cible if os.path.isfile(cible) else None
    return cible


def _demander():
    numero = kodi.dialog().select("Quel fond d'écran ?", [nom for nom, _ in C.FONDS] + ["Celui d'Arctic Fuse 3"])
    if numero < 0:
        return None
    return C.FONDS[numero][1] if numero < len(C.FONDS) else SANS


def _retenir(choix):
    os.makedirs(C.NOS_DONNEES, exist_ok=True)
    with open(C.FICHIER_FOND, 'w') as sortie:
        sortie.write(choix)


def choisir_fond(redemander=True):
    """Chemin de l'image choisie (téléchargée), ou None pour garder celui du pack (seul choix quand aucun fond
    n'est distribué : rien n'est demandé)."""
    if not C.FONDS:
        _retenir(SANS)
        return None
    choix = open(C.FICHIER_FOND).read().strip() if os.path.isfile(C.FICHIER_FOND) else ''
    if redemander or (choix not in [f for _, f in C.FONDS] and choix != SANS):
        choix = _demander() or SANS
        _retenir(choix)
    return None if choix == SANS else telecharger_fond(choix)


def changer_fond():
    """Change le fond à tout moment, sans rien réinstaller."""
    choix = _demander()
    if choix is None:
        return
    image = FOND_HABILLAGE if choix == SANS else telecharger_fond(choix)
    if image is None:
        kodi.dialog().ok(C.TITRE, 'Téléchargement impossible. Vérifie la connexion puis relance.')
        return
    _retenir(choix)
    xbmc.executebuiltin('Skin.SetString(Background.Image,%s)' % image)
    xbmc.executebuiltin('Skin.SetString(Startup.ImageFolder,%s)' % image)


def poser_reglage_habillage(nom, valeur, racine=None):
    """Pose un réglage texte de l'habillage pendant qu'il n'est pas actif (Kodi réécrirait le fichier)."""
    fichier = os.path.join(racine or C.ADDON_DATA, C.SKIN, 'settings.xml')
    if not os.path.isfile(fichier):
        return
    with open(fichier, encoding='utf-8') as source:
        xml = source.read()
    ligne = '<setting id="%s" type="string">%s</setting>' % (nom, valeur.replace('&', '&amp;'))
    motif = re.compile(r'<setting id="%s" type="string">.*?</setting>|<setting id="%s" type="string" */>'
                       % ((re.escape(nom),) * 2), re.I | re.S)
    xml = motif.sub(lambda m: ligne, xml) if motif.search(xml) else xml.replace('</settings>', '    %s\n</settings>' % ligne)
    with open(fichier + '.tmp', 'w', encoding='utf-8') as sortie:
        sortie.write(xml)
    os.replace(fichier + '.tmp', fichier)


def poser_fond(image):
    """Le fond sert aussi d'écran de démarrage fixe (réglage natif d'AF3 Startup.ImageFolder) : la scène animée
    d'AF3 (calques 1920x1080) coûtait environ 160 Mo de mémoire à l'accueil de l'Allégée (lot 5, banc)."""
    poser_reglage_habillage('background.image', image)
    poser_reglage_habillage('startup.imagefolder', image)
