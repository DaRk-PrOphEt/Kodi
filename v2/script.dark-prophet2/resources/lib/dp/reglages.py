# -*- coding: utf-8 -*-
"""Réglages de Kodi et des extensions : français, confort, touches, lecteurs de TMDb Helper.
Relève aussi, une seule fois, l'état de Kodi d'avant la première installation."""
import json
import os
import shutil

import xbmc
import xbmcaddon
import xbmcvfs

from dp import constantes as C
from dp import kodi

# Réglages de Kodi relevés avant la première installation, remis par « Réinitialiser ».
REGLAGES_KODI = ('lookandfeel.skin', 'lookandfeel.soundskin', 'locale.keyboardlayouts', 'locale.country',
                 'addons.updatemode', 'locale.audiolanguage', 'videoplayer.preferdefaultflag',
                 'locale.subtitlelanguage', 'subtitles.languages', 'filelists.showparentdiritems', 'videoscreen.limitgui',
                 'myvideos.selectaction', 'myvideos.playaction',
                 'locale.language')   # la langue en dernier : Kodi recharge tout

# Touche Retour pendant un film : arrête la lecture (d'origine, elle revient aux menus en laissant le film tourner).
# Avec les commandes à l'écran ouvertes, Retour ne fait que les refermer.
REPRENDRE = 2   # valeur de « Reprendre » dans les réglages Vidéos de Kodi
NOM_TOUCHES = 'dark-prophet.xml'
TOUCHES = """<?xml version="1.0" encoding="UTF-8"?>
<keymap>
    <FullscreenVideo>
        <keyboard>
            <backspace>Stop</backspace>
        </keyboard>
        <remote>
            <back>Stop</back>
        </remote>
    </FullscreenVideo>
</keymap>
"""
# Bandes-annonces en français d'abord : langue et région de YouTube (valeurs de sa liste intégrée ; son écran de réglage
# les demande à l'API YouTube, qui exige une clé), et langue de TMDb Helper (fr-FR, 27e de sa liste) : ses bandes-annonces
# viennent de TMDb en français, puis sans langue, puis en anglais. Remis au passage à la 2.0.2 seulement si l'utilisateur
# n'a rien choisi (valeurs d'origine en anglais).
FRANCAIS = {C.YOUTUBE: {'youtube.language': ('fr', ('', 'en-US', 'en_US')), 'youtube.region': ('FR', ('', 'US'))},
            C.TMDBHELPER: {'language': ('27', ('', '18'))}}
# YouTube : pas d'assistant à la première bande-annonce ; sans MPEG-DASH et en 1080p/720p au plus, les
# bandes-annonces ne se figent plus au bout de quelques secondes.
REGLAGES_EXTENSIONS = {
    C.SAISIE: {'autocomplete_lang': 'fr'},
    C.YOUTUBE: {'kodion.setup_wizard': 'false', 'kodion.setup_wizard.forced_runs': '2147483647',
                'kodion.mpd.videos': 'false', 'kodion.video.quality': '4',
                **{cle: v for cle, (v, _) in FRANCAIS[C.YOUTUBE].items()}},
    # L'épisode suivant s'enchaîne aussi dans une liste de lecture et sur une série déjà vue.
    C.UPNEXT: {'enablePlaylist': 'true', 'includeWatched': 'true'},
    # Conseil des auteurs d'alkoFlix : sans ce réglage, la lecture lancée depuis une fiche de l'habillage
    # peut faire planter Kodi sur certains appareils.
    # « Jamais » pour la synchronisation (Trakt…) : sans cela, TMDb Helper ouvre de lui-même une fenêtre « Fournisseur
    # de synchronisation » au premier affichage d'une liste (vu au banc, lot 3). Écrit seulement si rien n'est choisi
    # (SI_VIDES) : un compte Trakt branché par l'utilisateur reste branché.
    C.TMDBHELPER: {'only_resolve_strm': 'true', 'sync_provider_watched': 'never', 'sync_provider_watchlist': 'never',
                   'sync_provider_collection': 'never', 'sync_provider_scrobbling': 'never',
                   **{cle: v for cle, (v, _) in FRANCAIS[C.TMDBHELPER].items()}},
    C.INTRO: {'anonymous_usage_reporting': 'false'},
    # « Info & Extra » ouvre la fenêtre d'information d'Arctic Fuse 3 ; recherche de liens plus courte, sans
    # toucher à la qualité (la 4K reste proposée).
    C.ALKOFLIX: {'info_extra.window': 'false', 'search.finish.early': 'true',
                 'results.max_total': '15', 'results.max_per_resolution': '6'},
}
SI_VIDES = ('sync_provider_watched', 'sync_provider_watchlist', 'sync_provider_collection', 'sync_provider_scrobbling')


def franciser():
    """Kodi en français (langue, pays, clavier AZERTY, audio et sous-titres forcés) avec les sons d'Android TV."""
    if kodi.installe(C.LANGUE) and kodi.regler('locale.language', C.LANGUE):
        xbmc.sleep(4000)   # Kodi recharge ses textes et l'habillage
        kodi.regler('locale.country', 'France')
        xbmc.sleep(1000)
    kodi.regler('locale.keyboardlayouts', ['French AZERTY'])
    # La piste audio française plutôt que celle marquée « par défaut » (souvent l'anglais), et seulement les
    # sous-titres forcés (passages en langue étrangère).
    kodi.regler('locale.audiolanguage', 'French')
    kodi.regler('videoplayer.preferdefaultflag', False)
    kodi.regler('locale.subtitlelanguage', 'forced_only')
    kodi.regler('subtitles.languages', ['French'])
    if kodi.installe(C.SONS):
        kodi.regler('lookandfeel.soundskin', C.SONS)


def franciser_bandes_annonces():
    """Passage à la 2.0.2 : bandes-annonces en français si la langue de YouTube et de TMDb Helper n'a jamais été choisie
    (rien d'autre n'est touché)."""
    for addon_id, valeurs in FRANCAIS.items():
        if not kodi.installe(addon_id):
            continue
        try:
            extension = xbmcaddon.Addon(addon_id)
            for cle, (valeur, origine) in valeurs.items():
                if extension.getSetting(cle) in origine:
                    extension.setSetting(cle, valeur)
        except RuntimeError as erreur:
            kodi.log('langue de %s : %r' % (addon_id, erreur))


def regler_confort(seulement=None):
    """Pas de ligne « .. » en tête des listes, une seule question « reprendre ? », interface en 1080p sur
    Android, Retour arrête le film, réglages de confort des extensions installées. `seulement` : les réglages de
    ces extensions-là, rien d'autre (extensions ajoutées par le passage à la version unique ou par « Installer les
    extensions manquantes » : les réglages de Kodi et des extensions déjà là, peut-être changés depuis, restent)."""
    for addon_id, valeurs in REGLAGES_EXTENSIONS.items():
        if (seulement is not None and addon_id not in seulement) or not kodi.installe(addon_id):
            continue
        try:
            extension = xbmcaddon.Addon(addon_id)
            for cle, valeur in valeurs.items():
                if cle not in SI_VIDES or not extension.getSetting(cle):
                    extension.setSetting(cle, valeur)
        except RuntimeError as erreur:
            kodi.log('réglages de %s : %r' % (addon_id, erreur))
    if seulement is not None:
        return
    kodi.regler('filelists.showparentdiritems', False)
    kodi.regler('myvideos.selectaction', REPRENDRE)
    kodi.regler('myvideos.playaction', REPRENDRE)
    # Android seulement : l'interface plafonnée à 1080p (les films restent en 4K). Ailleurs le réglage n'existe pas.
    kodi.regler('videoscreen.limitgui', 1080)
    try:
        cible = os.path.join(C.PROFIL, 'keymaps', NOM_TOUCHES)
        os.makedirs(os.path.dirname(cible), exist_ok=True)
        with open(cible, 'w', encoding='utf-8') as sortie:
            sortie.write(TOUCHES)
        xbmc.executebuiltin('Action(reloadkeymaps)')
    except OSError as erreur:
        kodi.log('touches : %r' % erreur)


def retirer_touches():
    try:
        os.remove(os.path.join(C.PROFIL, 'keymaps', NOM_TOUCHES))
        xbmc.executebuiltin('Action(reloadkeymaps)')
    except OSError:
        pass


def noter_etat_avant():
    """Relève, une seule fois, les réglages de Kodi que l'installation va changer."""
    if os.path.isfile(C.ETAT_AVANT):
        return
    etat = {cle: (kodi.rpc('Settings.GetSettingValue', {'setting': cle}) or {}).get('value') for cle in REGLAGES_KODI}
    os.makedirs(os.path.dirname(C.ETAT_AVANT), exist_ok=True)
    with open(C.ETAT_AVANT, 'w', encoding='utf-8') as sortie:
        json.dump(etat, sortie)


def lire_etat_avant():
    try:
        with open(C.ETAT_AVANT, encoding='utf-8') as source:
            return json.load(source)
    except (OSError, ValueError) as erreur:
        kodi.log("état d'avant : %r" % erreur)
        return {}


def remettre_etat_avant(etat):
    """Les réglages de Kodi relevés avant la première installation, sauf l'habillage (remis à part)."""
    for cle in REGLAGES_KODI[1:]:
        if etat.get(cle) is not None and kodi.regler(cle, etat[cle]) and cle == 'locale.language':
            xbmc.sleep(4000)


def relier_alkoflix():
    """Les fiches et la recherche d'Arctic Fuse 3 passent par TMDb Helper : sans les lecteurs d'alkoFlix, un
    film choisi là ne propose que « Lire avec UPnP ». On installe ces lecteurs (fournis par alkoFlix) et on prend
    celui qui affiche la liste des liens comme lecteur par défaut."""
    source = xbmcvfs.translatePath('special://home/addons/%s/resources/players/json/' % C.ALKOFLIX)
    cible = os.path.join(C.ADDON_DATA, C.TMDBHELPER, 'players')
    try:
        lecteurs = [f for f in os.listdir(source) if f.endswith('.json')]
        os.makedirs(cible, exist_ok=True)
        for lecteur in lecteurs:
            shutil.copy(os.path.join(source, lecteur), cible)
        if C.LECTEUR in lecteurs:
            reglages = xbmcaddon.Addon(C.TMDBHELPER)
            reglages.setSetting('default_player_movies', C.LECTEUR + ' play_movie')
            reglages.setSetting('default_player_episodes', C.LECTEUR + ' play_episode')
    except (OSError, RuntimeError) as erreur:
        kodi.log('lecteurs alkoFlix : %r' % erreur)


def couper_doublons_vstream():
    """vStream range les résultats source par source : une source qui en copie une autre (« French-stream
    (Clone) ») ne fait que doubler les lignes. On la désactive ; le fichier de l'utilisateur est créé à partir
    de celui de l'extension s'il n'existe pas encore."""
    cible = os.path.join(C.ADDON_DATA, C.VSTREAM, 'sites.json')
    modele = xbmcvfs.translatePath('special://home/addons/%s/resources/sites.json' % C.VSTREAM)
    try:
        with open(cible if os.path.isfile(cible) else modele, encoding='utf-8') as source:
            sites = json.load(source)
        if sites['sites']['french_stream_clone'].get('active') == 'False':
            return
        sites['sites']['french_stream_clone']['active'] = 'False'
        os.makedirs(os.path.dirname(cible), exist_ok=True)
        with open(cible, 'w', encoding='utf-8') as sortie:
            json.dump(sites, sortie, indent=4)    # ASCII pur : vStream relit le fichier sans préciser l'encodage
    except (OSError, ValueError, KeyError) as erreur:
        kodi.log('doublons vStream : %r' % erreur)


def relier_vstream(avec):
    """vStream installé : il devient un second lecteur de TMDb Helper (appui long sur une fiche : « Lire avec… ») ;
    alkoFlix reste le lecteur par défaut. Sans vStream (ou à la réinitialisation), ce lecteur est retiré."""
    cible = os.path.join(C.ADDON_DATA, C.TMDBHELPER, 'players', 'vstream.json')
    try:
        if avec:
            couper_doublons_vstream()
            os.makedirs(os.path.dirname(cible), exist_ok=True)
            shutil.copy(xbmcvfs.translatePath('special://home/addons/%s/resources/players/vstream.json' % C.ID), cible)
        elif os.path.isfile(cible):
            os.remove(cible)
    except OSError as erreur:
        kodi.log('lecteur vStream : %r' % erreur)
