# -*- coding: utf-8 -*-
"""Faux modules Kodi pour tester la 2.0 sans Kodi, dans un dossier temporaire.

`d` est une façade sur tous les modules de dp : `d.installe` lit la fonction là où elle est définie, et
`d.installe = faux` la remplace dans ce module, donc pour tout le code (qui appelle toujours `kodi.installe`).
"""
import importlib
import os
import sys
import tempfile
import types

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(RACINE, 'script.dark-prophet2')
SANDBOX = tempfile.mkdtemp(prefix='kodi2-tests-')
SKIN = 'skin.arctic.fuse.3'

xbmc = types.ModuleType('xbmc')
xbmc.LOGDEBUG, xbmc.LOGINFO = 0, 1
xbmc.journal = []
xbmc.log = lambda message, niveau=1: xbmc.journal.append(message)
xbmc.habillage = SKIN
xbmc.getSkinDir = lambda: xbmc.habillage
xbmc.commandes = []
xbmc.executebuiltin = lambda commande, *a: xbmc.commandes.append(commande)
xbmc.sleep = lambda ms: None
xbmc.getCondVisibility = lambda condition: False   # aucune extension installée
xbmc.executeJSONRPC = lambda requete: '{"jsonrpc": "2.0", "id": 1, "result": {}}'   # Kodi sans extension proposée
xbmc.getIPAddress = lambda: '192.168.1.50'


class Moniteur(object):
    def waitForAbort(self, secondes=0):
        return False

    def abortRequested(self):
        return False


xbmc.Monitor = Moniteur
xbmc.Player = type('Player', (), {'isPlaying': lambda self: False})
xbmcvfs = types.ModuleType('xbmcvfs')
xbmcvfs.translatePath = lambda chemin: os.path.join(SANDBOX, chemin.split('://', 1)[-1])
xbmcgui = types.ModuleType('xbmcgui')
xbmcgui.Dialog = type('Dialog', (), {})
xbmcgui.WindowDialog = type('WindowDialog', (), {})
xbmcgui.ALPHANUM_HIDE_INPUT = 2
xbmcaddon = types.ModuleType('xbmcaddon')
xbmcplugin = types.ModuleType('xbmcplugin')
xbmcplugin.endOfDirectory = lambda *a, **k: None
sys.modules.update({'xbmc': xbmc, 'xbmcvfs': xbmcvfs, 'xbmcgui': xbmcgui, 'xbmcaddon': xbmcaddon, 'xbmcplugin': xbmcplugin})
sys.path.insert(0, os.path.join(SOURCE, 'resources', 'lib'))

MODULES = ('constantes', 'kodi', 'formules', 'extensions', 'reglages', 'archives', 'transactions', 'verrou', 'sauvegardes',
           'packs', 'interface', 'listes', 'stockage', 'catchup', 'recherche', 'signature', 'verification',
           'mises_a_jour', 'installation', 'menu')
modules = [importlib.import_module('dp.' + nom) for nom in MODULES]


class Facade(object):
    def _ou(self, nom):
        for module in modules:
            valeur = vars(module).get(nom, Facade)
            if valeur is not Facade and not isinstance(valeur, types.ModuleType):
                return module
        return None

    def __getattr__(self, nom):
        module = self._ou(nom)
        if module is None:
            raise AttributeError(nom)
        return getattr(module, nom)

    def __setattr__(self, nom, valeur):
        if nom == 'dialog':   # les tests donnent un faux dialogue ; le code l'obtient par kodi.dialog()
            modules[1]._dialogue = valeur
            return
        module = self._ou(nom)
        if module is None:
            raise AttributeError('%s : défini dans aucun module' % nom)
        setattr(module, nom, valeur)


d = Facade()
default = d   # nom employé par les tests 1.x


def manifeste(entrees, formule='standard', script_min='2.0.0'):
    """manifeste.json d'un pack de test : empreinte de chaque fichier de `entrees` {nom : contenu}."""
    import hashlib
    import json
    fichiers = {nom.replace('\\', '/'): hashlib.sha256(c if isinstance(c, bytes) else c.encode('utf-8')).hexdigest()
                for nom, c in entrees.items() if not nom.endswith('/') and nom != 'manifeste.json'}
    return json.dumps({'format': 1, 'formule': formule, 'version_pack': 'test', 'script_min': script_min,
                       'fichiers': fichiers})
