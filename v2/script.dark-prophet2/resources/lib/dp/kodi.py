# -*- coding: utf-8 -*-
"""Accès à Kodi : journal, JSON-RPC, attentes bornées, réglages, habillage, dialogues.
N'importe xbmcgui qu'à la demande : le service n'en a pas besoin."""
import contextlib
import json
import re
import time

import xbmc

from dp import constantes as C

# Boutons des fenêtres Oui/Non de Kodi : identifiants fixés par Kodi, les mêmes dans tous les habillages.
BOUTON_OUI = 11
BOUTON_NON = 10

# Une valeur qui ressemble à un secret n'est jamais écrite dans le journal, même par erreur.
_SECRET = re.compile(r'((?:password|passwd|mot_de_passe|token|jeton|api_key|cle|key)["\']?\s*[:=]\s*["\']?)[^"\'&\s,}]+', re.I)

_dialogue = None


def masquer(texte):
    return _SECRET.sub(r'\1***', str(texte))


def log(msg, niveau=None):
    xbmc.log('[%s] %s' % (C.ID, masquer(msg)), xbmc.LOGINFO if niveau is None else niveau)


def debug(msg):
    log(msg, xbmc.LOGDEBUG)


@contextlib.contextmanager
def chrono(etape):
    """Durée d'une étape, au niveau débogage (mesures du banc : coût du service, des imports…)."""
    debut = time.perf_counter()
    try:
        yield
    finally:
        debug('chrono %s : %.3f s' % (etape, time.perf_counter() - debut))


def dialog():
    global _dialogue
    if _dialogue is None:
        import xbmcgui
        _dialogue = xbmcgui.Dialog()
    return _dialogue


def rpc(methode, params=None):
    reponse = xbmc.executeJSONRPC(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': methode, 'params': params or {}}))
    return json.loads(reponse).get('result')


def attendre(condition, secondes):
    """Attend qu'une condition Kodi devienne vraie. Renvoie False si le délai est dépassé."""
    moniteur = xbmc.Monitor()
    for _ in range(secondes * 4):
        if xbmc.getCondVisibility(condition):
            return True
        if moniteur.waitForAbort(0.25):
            return False
    return xbmc.getCondVisibility(condition)


def annoncer(texte):
    """Message de fin. Arctic Fuse 3 recharge l'habillage quand ses réglages changent, ce qui referme
    le message sans qu'on l'ait lu : on le réaffiche."""
    for _ in range(3):
        if dialog().ok(C.TITRE, texte):
            return
        xbmc.sleep(3000)


def installe(addon_id):
    """Installée ET en service. System.HasAddon répond vrai pour une extension éteinte (vérifié sur Kodi 21.3) ;
    System.AddonIsEnabled est faux pour une extension éteinte comme pour une absente."""
    return xbmc.getCondVisibility('System.AddonIsEnabled(%s)' % addon_id)


def regler(reglage, valeur):
    """Change un réglage de Kodi s'il n'a pas déjà cette valeur. Renvoie True s'il a changé."""
    if (rpc('Settings.GetSettingValue', {'setting': reglage}) or {}).get('value') == valeur:
        return False
    rpc('Settings.SetSettingValue', {'setting': reglage, 'value': valeur})
    return True


def changer_habillage(skin):
    if xbmc.getSkinDir() == skin:
        return True
    rpc('Settings.SetSettingValue', {'setting': 'lookandfeel.skin', 'value': skin})
    # Kodi demande « Conserver ce changement ? » et annule seul au bout de quelques secondes : Oui à sa place.
    if attendre('Window.IsVisible(yesnodialog)', 20):
        xbmc.executebuiltin('SendClick(%d)' % BOUTON_OUI)
    moniteur = xbmc.Monitor()
    for _ in range(40):
        if xbmc.getSkinDir() == skin:
            xbmc.sleep(2000)
            # Arctic Fuse 3 rouvre son écran de démarrage et ne le quitte qu'à la fin de son script d'ouverture :
            # un message affiché avant l'en empêche et Kodi reste sur l'image de démarrage (lot 6, banc).
            attendre('!Window.IsVisible(startup)', 20)
            return True
        if moniteur.waitForAbort(0.5):
            return False
    return False
