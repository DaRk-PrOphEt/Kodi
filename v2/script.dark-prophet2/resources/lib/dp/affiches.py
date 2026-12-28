"""Listes publiques à la demande. Aucune URL de lecture dans le cache."""
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

from dp import constantes as C
from dp import jaquettes
from dp import kodi
from dp import recherche

CATALOGUES = {
    'homefilms': ('films', 'tmdb_trending', 'movie', 'FILM'),
    'homeseries': ('series', 'tmdb_trending', 'tvshow', 'SÉRIE'),
    '1101': ('films', 'recent', 'movie', 'FILM'),
    '1102': ('series', 'recent', 'tvshow', 'SÉRIE'),
    '1103series': ('animation_series', 'tmdb_trending', 'tv_animation', 'SÉRIE ANIMÉE'),
    '1103': ('animation_movie', 'tmdb_trending', 'movie_animation', 'ANIMATION'),
}
SERIES = ('1102', '1103series', 'homeseries')
ALKO = 'plugin://%s/?' % C.ALKOFLIX
DUREE = 30 * 60


def adresse(hub):
    section, tri, type_favori, _ = CATALOGUES[hub]
    mode = 'build_tvshow_list' if hub in SERIES else 'build_movie_list'
    libelle = 'Derniers%20ajouts&iconImage=recent.png' if tri == 'recent' else 'Tendances&iconImage=trending.png'
    return (ALKO + 'mode=%s&action=alkopaste_catalogue&catalogue_section=%s&catalogue_sort=%s&fav_type=%s&name=%s'
            % (mode, section, tri, type_favori, libelle))


def image(valeur):
    if not isinstance(valeur, str):
        return ''
    if valeur.startswith('image://'):
        valeur = unquote(valeur[8:].rstrip('/'))
    if re.fullmatch(r'https://image\.tmdb\.org/t/p/(?:w[0-9]+|original)/[A-Za-z0-9_-]+\.(?:jpg|png|webp)', valeur):
        return valeur.replace('/w780/', '/w342/')
    return ''


def texte(valeur):
    return isinstance(valeur, str) and not re.search(r'://|@|\[|api[_-]?key|token|[?&]\w+=', valeur, re.I)


def publique(entree):
    if not isinstance(entree, dict):
        return None
    chemin = entree.get('file')
    if not isinstance(chemin, str) or not chemin.startswith(ALKO):
        return None
    numero = parse_qs(urlsplit(chemin).query).get('tmdb_id', [''])[0]
    titre = entree.get('title') or entree.get('label')
    art = entree.get('art')
    poster = image(art.get('poster') if isinstance(art, dict) else None) or image(entree.get('thumbnail'))
    if not (poster and texte(titre) and 0 < len(titre) < 180 and re.fullmatch('[1-9][0-9]{0,9}', numero)):
        return None
    annee = entree.get('year')
    resume = entree.get('plot')
    return [titre, poster, int(numero), annee if type(annee) is int and 0 < annee < 10000 else 0,
            resume[:440] if texte(resume) else '']


def valide(ligne):
    if not isinstance(ligne, list) or len(ligne) != 5:
        return False
    titre, poster, numero, annee, resume = ligne
    return (texte(titre) and 0 < len(titre) < 180 and bool(image(poster)) and type(numero) is int
            and 0 < numero < 10**10 and type(annee) is int and 0 <= annee < 10000
            and texte(resume) and len(resume) <= 440)


def lire_cache(chemin, *, verifier_date=False):
    """Le clic peut encore viser une affiche visible après expiration de la rangée."""
    try:
        etat = chemin.stat()
        if verifier_date:
            if not 0 <= time.time() - etat.st_mtime < DUREE:
                return []
            if etat.st_mtime < (Path(C.ADDON_DATA) / jaquettes.ETAT).stat().st_mtime:
                return []
        if etat.st_size <= 100000:
            lignes = json.loads(chemin.read_text(encoding='utf-8'))
            if isinstance(lignes, list) and 0 < len(lignes) <= 10 and all(map(valide, lignes)):
                return lignes
    except (OSError, ValueError):
        pass
    return []


def enregistrer(chemin, lignes):
    import tempfile
    temporaire = None
    try:
        with tempfile.NamedTemporaryFile(dir=chemin.parent, mode='w', encoding='utf-8', delete=False) as sortie:
            temporaire = sortie.name
            json.dump(lignes, sortie, ensure_ascii=False)
        os.replace(temporaire, chemin)
    except OSError:
        if temporaire:
            try:
                os.remove(temporaire)
            except OSError:
                pass


def catalogue(hub, chemin):
    donnees = lire_cache(chemin, verifier_date=True)
    if donnees:
        return donnees
    champs = ['art', 'title', 'thumbnail']
    if hub not in SERIES:  # Séries ouvre directement les saisons, sans aperçu local.
        champs.extend(['plot', 'year'])
    resultat = kodi.rpc('Files.GetDirectory', dict(directory=adresse(hub), media='video', properties=champs)) or {}
    lignes = []
    for entree in resultat.get('files') or []:
        ligne = publique(entree)
        if ligne:
            lignes.append(ligne)
        if len(lignes) == 10:
            break
    if lignes:
        enregistrer(chemin, lignes)
    return lignes


def fiche(genre, numero):
    return 'RunPlugin(%smode=extras_menu_choice&media_type=%s&tmdb_id=%d&is_widget=true)' % (ALKO, genre, numero)


def rangee(poignee, hub, lignes):
    serie = hub in SERIES
    xbmcplugin.setContent(poignee, 'tvshows' if serie else 'movies')
    for titre, poster, numero, _, _ in lignes:
        item = xbmcgui.ListItem(label=titre, offscreen=True)
        item.setArt(dict(poster=poster, thumb=poster, icon=poster))
        info = item.getVideoInfoTag()
        info.setMediaType('tvshow' if serie else 'movie')
        info.setTitle(titre)
        if serie:
            cible = ALKO + 'mode=build_season_list&tmdb_id=%d' % numero
            item.addContextMenuItems([('Fiche alkoFlix', fiche('tvshow', numero))])
        else:
            cible = 'plugin://%s/?action=apercu&hub=%s&id=%d' % (C.ID, hub, numero)
        xbmcplugin.addDirectoryItem(poignee, cible, item, True)
    if lignes:
        suite = xbmcgui.ListItem(label='Voir plus', offscreen=True)
        icone = 'special://home/addons/%s/resources/media/voir-plus.png' % C.ID
        suite.setArt(dict(icon=icone, thumb=icone, poster=icone))
        xbmcplugin.addDirectoryItem(poignee, adresse(hub), suite, True)
    xbmcplugin.endOfDirectory(poignee, cacheToDisc=False)


def apercu(hub, ligne):
    titre, poster, numero, annee, resume = ligne

    class Fiche(xbmcgui.WindowXMLDialog):
        complete = False

        def onInit(self):
            self.getControl(401).setImage(poster)
            self.getControl(402).setLabel(titre)
            self.getControl(403).setText(resume if len(resume) < 390 else resume[:385].rsplit(' ', 1)[0] + '…')
            self.getControl(404).setLabel(CATALOGUES[hub][3] + ('    •    %d' % annee if annee else ''))

        def onAction(self, action):
            if action.getId() in (9, 10, 92):
                self.close()

        def onClick(self, controle):
            if controle == 501:
                self.complete = True
                self.close()

    fenetre = Fiche('Jaquette.xml', xbmcaddon.Addon(C.ID).getAddonInfo('path'), 'Default', '1080i')
    fenetre.doModal()
    complete = fenetre.complete
    del fenetre
    if complete:
        xbmc.executebuiltin(fiche('movie', numero))


def ouvrir(poignee, params):
    hub = params.get('hub')
    if hub not in CATALOGUES or not jaquettes.actif(C.ADDON_DATA) or not kodi.installe(C.ALKOFLIX):
        xbmcplugin.endOfDirectory(poignee, cacheToDisc=False)
        return
    chemin = Path(C.NOS_DONNEES) / ('jaquettes-%s.json' % hub)
    if params['action'] == 'jaquettes':
        rangee(poignee, hub, catalogue(hub, chemin))
        return
    xbmcplugin.endOfDirectory(poignee, succeeded=False, cacheToDisc=False)
    if hub in SERIES:
        return
    recherche.refermer_fenetre_vide()
    for ligne in lire_cache(chemin):
        if str(ligne[2]) == params.get('id'):
            apercu(hub, ligne)
            return
    kodi.dialog().ok(C.TITRE, 'Cette liste a changé. Rouvre la rubrique pour la rafraîchir.')
