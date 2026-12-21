# -*- coding: utf-8 -*-
"""Définition de l'interface unique de la 2.0.1 (celle de l'Allégée de la 2.0.0, avec les accès à vStream).

Menu latéral, sous-menus (vraies catégories d'alkoFlix), icônes, rangées de menus, menu Options et réglages d'Arctic
Fuse 3. Les packs 2.0.0 (Allégée, Standard, Full) restent publiés tels quels et ne sont plus fabriqués.
Une « rangée de menus » est le sous-menu de la rubrique servi par Skin Variables (natif d'Arctic Fuse 3, lu dans
un fichier local : aucun appel à alkoFlix pour l'afficher).
"""
from urllib.parse import quote, urlencode

ID = 'script.dark-prophet2'
SKIN = 'skin.arctic.fuse.3'
ALKO = 'plugin://plugin.video.alkoflix/?'
CATCHUP = 'plugin://plugin.video.catchuptvandmore/resources/lib/'
VSTREAM = 'plugin://plugin.video.vstream/'
FORMULES = ('unique',)
# Clé de chaque interface dans les métadonnées signées (dp.formules.CLE_PUBLIEE) : un script 2.0.0 n'admet que les
# clés allegee, standard et full ; l'interface unique prend la place de la Full, son manifeste dit « unique ».
CLES_PUBLIEES = {'unique': 'full'}

# Deux icônes par entrée de sous-menu, vérifiées au banc (lot 3) :
# - en rangée de tuiles : une icône d'Arctic Fuse 3 nommée « Default… » (dossier media de l'habillage), que
#   l'habillage dessine en tuile « générique » et assombrit sur la tuile blanche de l'élément choisi. Toute autre
#   image (icône d'alkoFlix, extras/icons) reste blanche et disparaît sur cette tuile blanche ;
# - dans le sous-menu du menu latéral (liste, touche Info) : un glyphe de extras/icons, teinté par l'habillage ;
#   les icônes « Default… » y sont dessinées trop grandes et recouvrent le texte.
ICONES = {   # nom : (tuile, glyphe)
    'chercher': ('DefaultAddonsSearch.png', 'magnifying-glass'), 'reprendre': ('DefaultInProgressShows.png', 'play'),
    'ma-liste': ('DefaultPlaylist.png', 'bookmark'), 'favoris': ('DefaultFavourites.png', 'heart'),
    'tendances': ('DefaultAddonVisualization.png', 'arrow-trend-up'), 'recents': ('DefaultRecentlyAddedMovies.png', 'clock'),
    'populaires': ('DefaultMusicCompilations.png', 'fire'), 'notes': ('DefaultMusicTop100.png', 'star'),
    'genres': ('DefaultGenre.png', 'masks-theater'), 'annees': ('DefaultYear.png', 'calendar'),
    'diffuseurs': ('DefaultStudios.png', 'building'), 'reseaux': ('DefaultNetwork.png', 'satellite-dish'),
    'aleatoires': ('DefaultPartyMode.png', 'shuffle'), 'en-diffusion': ('DefaultAddonTvInfo.png', 'signal'),
    'listes': ('DefaultVideoPlaylists.png', 'list-check'), 'films': ('DefaultMovies.png', 'film'),
    'series': ('DefaultTVShows.png', 'tv'), 'disney': ('DefaultAddonHelper.png', 'wand-magic-sparkles'),
    'pixar': ('DefaultSets.png', 'cubes'), 'documentaires': ('DefaultAddonLibrary.png', 'book-open'),
    'spectacles': ('DefaultGenres.png', 'masks-theater'), 'concerts': ('DefaultAddonLyrics.png', 'microphone-lines'),
    'mangas': ('DefaultAddonImages.png', 'dragon'), 'direct': ('DefaultAddonPVRClient.png', 'livetv'),
    'replay': ('DefaultAddonsRecentlyUpdated.png', 'arrow-rotate-left'), 'chaine': ('DefaultTVShowTitle.png', 'tv'),
    'internet': ('DefaultAddonWebSkin.png', 'globe'), 'extension': ('DefaultAddonVideo.png', 'circle-play'),
    'alkoflix': ('DefaultVideo.png', 'clapperboard'), 'dessins-animes': ('DefaultAddonGame.png', 'child'),
    'qc': ('DefaultCountry.png', 'flag'),
}
TUILES = {tuile for tuile, _ in ICONES.values()}
GLYPHES = {tuile: glyphe for tuile, glyphe in ICONES.values()}
assert len(TUILES) == len(ICONES), 'une icône de tuile par nom (le glyphe en est déduit)'
# Logos des services de TV & Replay, en tuile seulement (le menu latéral garde le glyphe « tv ») ; images locales :
# celles de Catch-up TV (resource.images.catchuptvandmore) quand elles sont lisibles sur les deux tuiles (sombre, et
# blanche quand l'élément est choisi), sinon nos variantes (logo blanc sur bandeau sombre, lot 5) dans le script.
LOGOS = {
    'tf1': 'resource://resource.images.catchuptvandmore/channels/fr/tf1.png',
    'lequipe': 'resource://resource.images.catchuptvandmore/channels/fr/lequipe.png',
    'francetv': 'special://home/addons/script.dark-prophet2/resources/media/chaines/francetv.png',
    '6play': 'special://home/addons/script.dark-prophet2/resources/media/chaines/6play.png',
}
TUILES = TUILES | set(LOGOS.values())
GLYPHES.update({logo: 'tv' for logo in LOGOS.values()})
# Icône de menu de chaque catégorie d'alkoFlix, d'après le nom de l'image qu'alkoFlix lui donne (iconImage).
ICONES_ALKOFLIX = {
    'trending.png': 'tendances', 'recent.png': 'recents', 'popular.png': 'populaires', 'most_voted.png': 'notes',
    'genres.png': 'genres', 'calender.png': 'annees', 'netflix.png': 'diffuseurs', 'networks.png': 'reseaux',
    'shuffle.png': 'aleatoires', 'favourites.png': 'favoris', 'telecommande.png': 'en-diffusion', 'list-check.png': 'listes',
    'movies.png': 'films', 'tv.png': 'series', 'disney.png': 'disney', 'pixar.png': 'pixar', 'genre_documentary.png': 'documentaires',
    'genre_comedy.png': 'spectacles', 'genre_music.png': 'concerts', 'anime.png': 'mangas',
}
# Menu latéral, menu Options et glyphes des sous-menus (listes à icônes, que l'habillage teinte lui-même).
ICONES_SKIN = ('film', 'tv', 'child', 'tower-broadcast', 'book-open', 'masks-theater', 'layer-group', 'livetv',
               'puzzle-piece', 'screwdriver-wrench', 'power', 'bars') + tuple(sorted(set(GLYPHES.values())))
# Sous-menus du menu latéral (touche Info ou Gauche sur une rubrique) ; les autres ne servent qu'en rangée.
MENUS_LATERAUX = ('home', '1101', '1102', '1103', '1104', '1106', '1108', '1109')
# 2.0.2 : sous-menus latéraux retirés (listes vides : Arctic Fuse 3 fait alors comme pour une rubrique sans sous-menu).
# Les remettre : passer à True, rien d'autre à changer.
SOUS_MENUS_LATERAUX = False


def icone(nom):
    """Icône de tuile ; le glyphe du menu latéral en est déduit par en_liste()."""
    return ICONES[nom][0]


def en_liste(entrees):
    """Les mêmes entrées, avec le glyphe du menu latéral à la place de l'icône de tuile."""
    return [dict(e, icon=icone_skin(GLYPHES[e['icon']])) for e in entrees]


def icone_alkoflix(nom):
    return icone(ICONES_ALKOFLIX[nom])


def icone_skin(nom):
    assert nom in ICONES_SKIN, nom
    return 'special://skin/extras/icons/%s.png' % nom


def guid(*morceaux):
    return 'guid-dp2-' + '-'.join(morceaux)


def entree(cle, label, path, icone, target='videos'):
    return {'label': label, 'icon': icone, 'path': path, 'target': target, 'guid': guid(cle)}


def alko(**params):
    """Adresse alkoFlix, paramètres dans l'ordre donné (reproductible)."""
    return ALKO + urlencode(list(params.items()), quote_via=quote)


def liste(cle, label, media, section, tri, fav, icone, **groupes):
    mode = 'build_movie_list' if media == 'film' else 'build_tvshow_list'
    return entree(cle, label, alko(mode=mode, action='alkopaste_catalogue', catalogue_section=section, catalogue_sort=tri,
                                   fav_type=fav, name=label, iconImage=icone, **groupes), icone_alkoflix(icone))


def valeurs(cle, label, section, media, type_valeur, icone):
    return entree(cle, label, alko(mode='catalogue.alkopaste_values', catalogue_section=section, catalogue_media_type=media,
                                   catalogue_value_type=type_valeur, name=label, iconImage=icone), icone_alkoflix(icone))


def section(cle, label, section_, media, image, tuile=None):
    """tuile : nom d'icône (ICONES) quand celle d'alkoFlix ne convient pas à ce libellé."""
    params = dict(mode='catalogue.alkopaste_section', catalogue_section=section_)
    if media:
        params['catalogue_media_type'] = media
    params.update(name=label, iconImage=image)
    return entree(cle, label, alko(**params), icone(tuile) if tuile else icone_alkoflix(image))


def par_le_script(action, **params):
    """Tuile qui passe par notre script, ouverte comme un dossier (la source « plugin » du script) : une tuile de rangée
    sans cible est lue comme une vidéo par Skin Variables, et un RunScript y finit en « erreur de lecture »."""
    return 'plugin://%s/?%s' % (ID, urlencode([('action', action)] + list(params.items()), quote_via=quote))


def recherche(cle, label, genre, sections):
    return entree(cle, label, par_le_script('recherche', genre=genre, sections=sections), icone('chercher'))


def catchup(cle, label, chemin, icone_):
    return entree(cle, label, CATCHUP + chemin, LOGOS.get(cle) or icone(icone_))


# --- Menu latéral : Recherche et Accueil (fixes dans Arctic Fuse 3), les rubriques, puis Options. -------------
RUBRIQUES = (
    ('1101', 'Films', 'film', alko(name='Films', iconImage='movies.png', mode='catalogue.alkopaste_section', catalogue_section='films')),
    ('1102', 'Séries', 'tv', alko(name='Séries', iconImage='tv.png', mode='catalogue.alkopaste_section', catalogue_section='series')),
    ('1103', 'Dessins animés', 'child', alko(name='Dessins animés', iconImage='genre_animation.png', mode='catalogue.alkopaste_folder',
                                             catalogue_folder='animation')),
    ('1104', 'TV & Replay', 'tower-broadcast', CATCHUP + 'main/generic_menu/?_pickle_=8004953a000000000000007d94288c075f7469746c655f948c064672616e6365948c08786d6c74765f6964944e8c076974656d5f6964948c0966725f7265706c617994752e'),
    ('1106', 'Documentaires', 'book-open', alko(mode='catalogue.alkopaste_section', catalogue_section='documentary_movie', name='Documentaires',
                                                 iconImage='genre_documentary.png')),
    ('1108', 'Spectacles', 'masks-theater', alko(mode='catalogue.alkopaste_section', catalogue_section='spectacles', name='Spectacles',
                                                 iconImage='genre_comedy.png')),
    ('1109', 'Autres', 'layer-group', alko(name='Favoris', iconImage='favourites.png', mode='catalogue.alkopaste_global_favourites')),
)

# --- Sous-menus : les vraies catégories d'alkoFlix (et de Catch-up TV). ------------
REPRENDRE = entree('reprendre', 'Reprendre', alko(mode='navigator.in_progress_combined', progress_group='all', name='Reprendre'),
                   icone('reprendre'))
MA_LISTE = entree('ma-liste', 'Ma liste', alko(mode='navigator.watchlist_combined', name='Ma liste', progress_group='all'),
                  icone('ma-liste'))
# Mes favoris : le premier niveau des favoris d'alkoFlix (mêmes adresses que son menu Favoris), servi par Skin Variables
# comme les rangées pour avoir les icônes « Default… » lisibles sur la tuile blanche de l'élément choisi.
FAVORIS = entree('favoris', 'Mes favoris', 'plugin://script.skinvariables/?info=get_shortcuts_node&menu=favoristuilessubmenu&skin='
                 + SKIN, icone_alkoflix('favourites.png'))
FAVORIS_ALKOFLIX = [
    entree('fav-films', 'Films', alko(mode='build_movie_list', action='favourites_movies', name='Favoris (Films)', fav_type='movie'),
           icone('films')),
    entree('fav-series', 'Séries', alko(mode='navigator.favourites_series', name='Favoris (Séries)', fav_group='root'), icone('series')),
    entree('fav-anim', 'Dessins animés', alko(mode='navigator.favourites_animation', name='Favoris dessins animés'),
           icone('dessins-animes')),
    entree('fav-docus', 'Docus & Télé', alko(mode='catalogue.alkopaste_favourites_documentaries', name='Favoris Docus & Télé'),
           icone('documentaires')),
    entree('fav-spectacles', 'Concerts & Spectacles', alko(mode='catalogue.alkopaste_favourites_concerts_spectacles',
                                                           name='Favoris Concerts & Spectacles'), icone('spectacles')),
    entree('fav-qc', 'Contenu QC', alko(mode='navigator.favourites_qc', name='Favoris Contenu QC'), icone('qc')),
    entree('fav-anime', 'Animés japonais', alko(mode='navigator.favourites_anime', name='Favoris animés japonais'), icone('mangas')),
]
ALKOFLIX = entree('alkoflix', 'alkoFlix', 'plugin://plugin.video.alkoflix/', icone('alkoflix'))
EN_DIRECT = catchup('direct', 'En direct', 'main/tv_guide_menu/?_pickle_=80049538000000000000007d94288c075f7469746c655f948c064672616e6365948c08786d6c74765f6964944e8c076974656d5f6964948c0766725f6c69766594752e', 'direct')
REPLAY = catchup('replay', 'Replay', 'main/generic_menu/?_pickle_=8004953a000000000000007d94288c075f7469746c655f948c064672616e6365948c08786d6c74765f6964944e8c076974656d5f6964948c0966725f7265706c617994752e', 'replay')

SOUS_MENUS = {
    'home': [REPRENDRE, MA_LISTE, FAVORIS, recherche('rechercher', 'Rechercher', 'all', ''), EN_DIRECT, REPLAY, ALKOFLIX],
    'favoris': FAVORIS_ALKOFLIX,
    '1101': [recherche('film-chercher', 'Rechercher un film', 'movie', 'films'),
             liste('film-tendances', 'Tendances', 'film', 'films', 'tmdb_trending', 'movie', 'trending.png'),
             liste('film-recents', 'Derniers ajouts', 'film', 'films', 'recent', 'movie', 'recent.png'),
             liste('film-populaires', 'Populaires', 'film', 'films', 'popular', 'movie', 'popular.png'),
             liste('film-notes', 'Les mieux notés', 'film', 'films', 'rated', 'movie', 'most_voted.png'),
             valeurs('film-genres', 'Genres', 'films', 'film', 'genre', 'genres.png'),
             valeurs('film-annees', 'Années', 'films', 'film', 'year', 'calender.png'),
             entree('film-diffuseurs', 'Les TOP par diffuseur', alko(mode='catalogue.alkopaste_providers', catalogue_section='films',
                                                                     catalogue_media_type='film', name='Les TOP par diffuseur', iconImage='netflix.png'),
                    icone_alkoflix('netflix.png')),
             liste('film-aleatoires', 'Aléatoires', 'film', 'films', 'random', 'movie', 'shuffle.png'),
             entree('film-favoris', 'Favoris', alko(mode='build_movie_list', action='favourites_movies', name='Favoris', fav_type='movie',
                                                    iconImage='favourites.png'), icone_alkoflix('favourites.png'))],
    '1102': [recherche('serie-chercher', 'Rechercher une série', 'tv', 'series'),
             liste('serie-tendances', 'Tendances', 'serie', 'series', 'tmdb_trending', 'tvshow', 'trending.png'),
             liste('serie-diffusion', 'En diffusion', 'serie', 'series', 'tmdb_order', 'tvshow', 'telecommande.png',
                   catalogue_group1='__any__', catalogue_group2='Séries en diffusion'),
             liste('serie-recents', 'Derniers ajouts', 'serie', 'series', 'recent', 'tvshow', 'recent.png'),
             liste('serie-populaires', 'Populaires', 'serie', 'series', 'popular', 'tvshow', 'popular.png'),
             liste('serie-notees', 'Les mieux notées', 'serie', 'series', 'rated', 'tvshow', 'most_voted.png'),
             entree('serie-themes', 'Listes thématiques', alko(mode='catalogue.alkopaste_themes', catalogue_section='series',
                                                               catalogue_media_type='serie', name='Listes thématiques', iconImage='list-check.png'),
                    icone_alkoflix('list-check.png')),
             valeurs('serie-genres', 'Genres', 'series', 'serie', 'genre', 'genres.png'),
             valeurs('serie-annees', 'Années', 'series', 'serie', 'year', 'calender.png'),
             valeurs('serie-diffuseurs', 'Diffuseurs', 'series', 'serie', 'network', 'networks.png'),
             entree('serie-favoris', 'Favoris', alko(mode='navigator.favourites_series', name='Favoris', fav_group='root', iconImage='favourites.png'),
                    icone_alkoflix('favourites.png'))],
    # Dessins animés : films et séries bien séparés, chacun avec son menu.
    '1103films': [recherche('anim-film-chercher', "Rechercher un film d'animation", 'movie', 'animation_movie'),
                  section('anim-films', "Tous les films d'animation", 'animation_movie', 'film', 'movies.png'),
                  liste('anim-film-tendances', 'Tendances', 'film', 'animation_movie', 'tmdb_trending', 'movie_animation', 'trending.png'),
                  liste('anim-film-populaires', 'Populaires', 'film', 'animation_movie', 'popular', 'movie_animation', 'popular.png'),
                  liste('anim-disney', 'Disney Classiques', 'film', 'animation_movie', 'date', 'movie_animation', 'disney.png',
                        catalogue_group1='Disney Classiques'),
                  liste('anim-pixar', 'Collection Pixar', 'film', 'animation_movie', 'date', 'movie_animation', 'pixar.png',
                        catalogue_group1='Collection Pixar')],
    '1103series': [recherche('anim-serie-chercher', 'Rechercher une série animée', 'tv', 'animation_series'),
                   section('anim-series', 'Toutes les séries animées', 'animation_series', 'serie', 'tv.png'),
                   liste('anim-serie-tendances', 'Tendances', 'serie', 'animation_series', 'tmdb_trending', 'tv_animation', 'trending.png'),
                   liste('anim-serie-populaires', 'Populaires', 'serie', 'animation_series', 'popular', 'tv_animation', 'popular.png'),
                   entree('anim-favoris', 'Favoris', alko(mode='navigator.favourites_animation', name='Favoris', iconImage='favourites.png'),
                          icone_alkoflix('favourites.png'))],
    # RMC BFM Play absent : il bloque 120 s sans compte (lot 1). Aucune rangée de logos de chaînes : « En direct » les
    # affiche seulement quand on l'ouvre.
    '1104': [EN_DIRECT, REPLAY,
             catchup('tf1', 'TF1+', 'channels/fr/tf1plus/tf1plus_root/?_pickle_=8004952e000000000000007d94288c075f7469746c655f948c045446312b948c08786d6c74765f6964944e8c076974656d5f6964946802752e', 'chaine'),
             catchup('francetv', 'France TV', 'channels/fr/francetv/francetv_root/?_pickle_=8004953c000000000000007d94288c075f7469746c655f948c094672616e6365205456948c08786d6c74765f6964944e8c076974656d5f6964948c086672616e6365747694752e', 'chaine'),
             catchup('6play', '6play', 'channels/fr/6play/sixplay_root/?_pickle_=8004952f000000000000007d94288c075f7469746c655f948c0536706c6179948c08786d6c74765f6964944e8c076974656d5f6964946802752e', 'chaine'),
             catchup('lequipe', "L'Équipe", 'channels/fr/lequipe/list_categories/?_pickle_=8004953b000000000000007d94288c075f7469746c655f948c094c27c3897175697065948c08786d6c74765f6964944e8c076974656d5f6964948c076c65717569706594752e', 'chaine'),
             catchup('sites', 'Sites internet', 'main/generic_menu/?_pickle_=80049541000000000000007d94288c075f7469746c655f948c0e536974657320696e7465726e6574948c08786d6c74765f6964944e8c076974656d5f6964948c08776562736974657394752e', 'internet'),
             catchup('catchup-favoris', 'Mes favoris TV', 'main/favourites/?_pickle_=8004953c000000000000007d94288c075f7469746c655f948c074661766f726973948c08786d6c74765f6964944e8c076974656d5f6964948c0a6661766f75726974657394752e', 'favoris')],
    '1106': [recherche('doc-chercher', 'Rechercher un documentaire', 'movie', 'documentary_movie'),
             recherche('doc-serie-chercher', 'Rechercher une série documentaire', 'tv', 'documentary_series'),
             section('doc-films', 'Films documentaires', 'documentary_movie', None, 'genre_documentary.png'),
             section('doc-series', 'Séries documentaires', 'documentary_series', None, 'genre_documentary.png')],
    '1108': [recherche('spectacle-chercher', 'Rechercher un spectacle', 'movie', 'spectacles|concerts'),
             section('spectacles', 'Spectacles', 'spectacles', None, 'genre_comedy.png'),
             section('concerts', 'Concerts', 'concerts', None, 'genre_music.png')],
    '1109': [section('replay-alkoflix', 'Replay alkoFlix', 'replay', None, 'telecommande.png', tuile='replay'),
             entree('mangas', 'Mangas', alko(name='Animés japonais', iconImage='anime.png', mode='catalogue.alkopaste_folder',
                                             catalogue_folder='anime'), icone_alkoflix('anime.png'))],
}
# Le sous-menu « Dessins animés » du menu latéral réunit les deux.
SOUS_MENUS['1103'] = SOUS_MENUS['1103films'][:2] + SOUS_MENUS['1103series'][:2] + SOUS_MENUS['1103films'][4:6] + SOUS_MENUS['1103series'][4:]
# Accès à vStream dans « Autres », sans rangée de jaquettes : par le script, qui dit quoi faire si vStream (facultatif)
# n'est pas installé au lieu de laisser Kodi afficher une erreur.
# Sa recherche est dans son menu principal.
VSTREAM_ENTREES = [entree('vstream', 'vStream', par_le_script('vstream'), icone('extension'))]
SOUS_MENUS['1109'] = SOUS_MENUS['1109'] + VSTREAM_ENTREES


def menu_natif(cle, label, menu):
    """Rangée de menus cliquables : les entrées du sous-menu `menu` en tuiles (fichier « <menu>tuilessubmenu »,
    icônes de tuile), servies par Skin Variables depuis un fichier local."""
    return {'label': label, 'icon': icone_skin('bars'), 'target': 'videos', 'widget_style': 'Square', 'widget_limit': '25',
            'guid': guid('rangee', cle),
            'path': 'plugin://script.skinvariables/?info=get_shortcuts_node&menu=%stuilessubmenu&skin=%s' % (menu, SKIN)}


# --- Rangées de chaque rubrique : des rangées de menus seulement (aucune rangée dynamique ni Spotlight). -----------
def rangees(formule='unique'):
    return {
        'home': [menu_natif('acces', 'Accès rapides', 'home')],
        '1101': [menu_natif('films', 'Catégories', '1101')],
        '1102': [menu_natif('series', 'Catégories', '1102')],
        '1103': [menu_natif('anim-films', "Films d'animation : catégories", '1103films'),
                 menu_natif('anim-series', 'Séries animées : catégories', '1103series')],
        '1104': [menu_natif('tv', 'TV & Replay', '1104')],
        '1106': [menu_natif('docs', 'Documentaires', '1106')],
        '1108': [menu_natif('spectacles', 'Spectacles', '1108')],
        '1109': [menu_natif('autres', 'Autres', '1109')],
    }


def sous_menus(formule='unique'):
    return {cle: list(v) for cle, v in SOUS_MENUS.items()}


# --- Recherche d'Arctic Fuse 3 (fenêtre Recherche) : le mot tapé est ajouté à la fin de l'adresse. alkoFlix utilise
# sa propre clé TMDb : aucune clé dans le pack. Filtre « catalogue » : seulement ce qui a des liens.
RECHERCHE = [
    {'label': 'Films', 'icon': icone_skin('film'), 'target': 'videos', 'widget_style': 'Poster', 'guid': guid('recherche-films'),
     'path': ALKO + 'mode=build_movie_list&action=tmdb_movies_search&catalogue_only=true&name=Films&query='},
    {'label': 'Séries', 'icon': icone_skin('tv'), 'target': 'videos', 'widget_style': 'Poster', 'guid': guid('recherche-series'),
     'path': ALKO + 'mode=build_tvshow_list&action=tmdb_tv_search&catalogue_only=true&name=S%C3%A9ries&query='},
]

# --- Menu Options. ----------------------------------------------------------
OPTIONS = [entree('extensions', 'Extensions', 'ActivateWindow(addonbrowser)', icone_skin('puzzle-piece'), target=''),
           entree('assistant', 'DaRk-PrOphEt', 'RunScript(%s)' % ID, icone_skin('screwdriver-wrench'), target=''),
           entree('quitter', '$LOCALIZE[13009]', 'Quit()', icone_skin('power'), target='')]

# --- Réglages d'Arctic Fuse 3 de l'interface (le reste vient de socle/settings.xml). ------------------------------
REGLAGES = {'unique': {
    # Contour bleu et texte clair : les logos blancs restent visibles sur la tuile sélectionnée.
    'focuscolor.name': 'ff648feb', 'outlinedfocusedstyle': 'true', 'revertselectedtext': 'true',
    'optionstiles.03.include': 'SystemInfo', 'optionstiles.03.label': '', 'optionstiles.03.path': '', 'optionstiles.03.icon': '',
    'startup.enablehubpreloading': 'false',     # aucun préchargement des rubriques
    'seasonaltheme.enable': 'false',
    'Header.DisableWeather': 'true',
    'skinuserlogin.startuploginscreen': 'false',
    'HomeSwitcher.1101.Spotlight.Path': 'noop', 'HomeSwitcher.1102.Spotlight.Path': 'noop',
    'HomeSwitcher.1103.Spotlight.Path': 'noop', 'HomeSwitcher.1104.Spotlight.Path': 'noop',
    'HomeSwitcher.1106.Spotlight.Path': 'noop', 'HomeSwitcher.1108.Spotlight.Path': 'noop',
    'HomeSwitcher.1109.Spotlight.Path': 'noop',
    # Fenêtre Recherche d'Arctic Fuse 3 retirée du menu latéral : son clavier de lettres lance une recherche à chaque
    # touche (Kodi plantait sur Homatics). La recherche passe par les tuiles « Rechercher » : clavier de Kodi, une seule
    # recherche après validation, limitée au catalogue d'alkoFlix.
    'homeswitcher.disablesearch': 'true',
    # Cible vide : AF3 ne dessine aucune mise en avant et sélectionne d'office la première rangée (accès rapides) au
    # démarrage, sans rien de notre côté (lot 5 ; avec une cible, la sélection restait sur une mise en avant vide et les
    # accès rapides étaient rejetés en bas de l'écran).
    'HomeSwitcher.Home.Spotlight.Target': '',
    'HomeSwitcher.Home.Spotlight.Path': 'noop', 'HomeSwitcher.Home.Spotlight.Label': 'None',
    'HomeSwitcher.home.Spotlight.Limit': '', 'HomeSwitcher.home.Spotlight.icon': '',
    'tmdbhelper.enableblur': 'false', 'background.disablevideo': 'true', 'spotlight.enableslide': 'false',
    'homeswitcher.1103.mode': 'Standard'}}
