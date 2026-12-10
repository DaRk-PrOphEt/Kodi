# -*- coding: utf-8 -*-
"""Recherche par titre limitée au catalogue d'alkoFlix (rubriques « Rechercher » des pages) et accès à vStream
(menu « Autres »)."""
from urllib.parse import parse_qsl, quote

import xbmc
import xbmcaddon
import xbmcplugin

from dp import constantes as C
from dp import kodi

VSTREAM = {'': 'plugin://%s/' % C.VSTREAM,
           'chercher': 'plugin://%s/?site=cHome&function=showMenuSearch&title=Recherche+directe&sFav=showMenuSearch' % C.VSTREAM}


def tuile(poignee, requete):
    """Tuile ouverte comme un dossier : Kodi n'affiche rien (dossier refusé, sans message), puis la recherche ou vStream
    s'ouvrent comme depuis le menu latéral. Faux si l'adresse ne vise ni l'une ni l'autre (assistant)."""
    xbmcplugin.endOfDirectory(poignee, succeeded=False, updateListing=False, cacheToDisc=False)
    params = dict(parse_qsl(requete.lstrip('?')))
    if params.get('action') == 'recherche':
        rechercher(params.get('genre', ''), params.get('sections', ''))
    elif params.get('action') == 'vstream':
        vstream()
    else:
        return False
    return True


def vstream(page=''):
    """Menu « Autres » : vStream, ou sa recherche. Facultatif : s'il manque, on dit comment l'installer."""
    if page not in VSTREAM:
        return
    if not kodi.installe(C.VSTREAM):
        kodi.dialog().ok(C.TITRE, "vStream n'est pas installé (ou il est désactivé).[CR]Ouvre DaRk-PrOphEt (Options) puis « Installer "
                                  "les extensions manquantes ».")
        return
    xbmc.executebuiltin('ActivateWindow(Videos,"%s",return)' % VSTREAM[page])


def rechercher(genre='', sections=''):
    """Recherche par titre limitée au catalogue d'alkoFlix : on ne propose que
    ce qui a des liens. Lancée par les rubriques « Rechercher » des pages :
    RunScript(script.dark-prophet2,recherche,<movie|tv>,<sections du catalogue>).
    La recherche par titre d'alkoFlix interroge tout TMDb ; seules ses listes
    « Découvrir » respectent le catalogue, on leur passe donc une recherche
    TMDb. Le filtre par section est celui de « Parce que vous avez regardé »."""
    titres = {'movie': 'Rechercher un film', 'tv': 'Rechercher une série'}
    mot = kodi.dialog().input(titres.get(genre, 'Rechercher dans alkoFlix')).strip()
    if not mot:
        return
    cle = xbmcaddon.Addon(C.ALKOFLIX).getSetting('tmdb_api')

    def tmdb(genre_tmdb):
        # alkoFlix pose le numéro de page avec « adresse % page » : les % du mot
        # tapé (espaces, accents encodés) doivent être doublés, sinon plus d'un mot
        # suffit à faire planter la recherche.
        return ('https://api.themoviedb.org/3/search/' + genre_tmdb + '?api_key=' + cle
                + '&language=fr-FR&page=%s&query=' + quote(mot).replace('%', '%%'))

    nom = quote('Recherche : ' + mot)
    if genre in titres:
        mode, action = (('build_movie_list', 'tmdb_movies_discover') if genre == 'movie'
                        else ('build_tvshow_list', 'tmdb_tv_discover'))
        chemin = 'plugin://%s/?mode=%s&action=%s&catalogue_only=true&name=%s' % (C.ALKOFLIX, mode, action, nom)
        if sections:
            chemin += '&because_you_watched=true&recommendation_group=all&recommendation_catalogue_section=' + quote(sections)
        chemin += '&query=' + quote(tmdb(genre), safe='')
    else:
        chemin = ('plugin://%s/?mode=discover.combined_results&movie_query=%s&tv_query=%s&name=%s&catalogue_only=true'
                  % (C.ALKOFLIX, quote(tmdb('movie'), safe=''), quote(tmdb('tv'), safe=''), nom))
    xbmc.executebuiltin('ActivateWindow(Videos,"%s",return)' % chemin)

