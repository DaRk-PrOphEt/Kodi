# -*- coding: utf-8 -*-
"""Identifiants, chemins et limites partagés. Aucun traitement ici."""
import os

import xbmcvfs

TITRE = 'DaRk-PrOphEt'
ID = 'script.dark-prophet2'

SKIN = 'skin.arctic.fuse.3'
SKIN_SECOURS = 'skin.estuary'   # habillage d'origine de Kodi : le temps de toucher aux réglages d'Arctic Fuse 3
ALKOFLIX = 'plugin.video.alkoflix'
CATCHUP = 'plugin.video.catchuptvandmore'
VSTREAM = 'plugin.video.vstream'
LANGUE = 'resource.language.fr_fr'
SONS = 'resource.uisounds.androidtv'
# Suggestions du clavier : sans elle, Arctic Fuse 3 propose de l'installer à chaque ouverture du clavier.
SAISIE = 'plugin.program.autocompletion'
# Les replays en ont besoin, les bandes-annonces passent par YouTube : installés d'avance, Kodi ne les
# réclame plus au premier replay ni à la première bande-annonce.
FLUX = 'inputstream.adaptive'
YOUTUBE = 'plugin.video.youtube'
# « Épisode suivant » à la fin d'un épisode : alkoFlix s'en sert d'office, mais ne l'installe pas.
UPNEXT = 'service.upnext'
# Bouton « Passer l'intro / le résumé / le générique » (base communautaire TheIntroDB).
INTRO = 'plugin.video.tidb'
# vStream s'en sert pour joindre les sites que les fournisseurs d'accès bloquent par DNS, dans son
# propre processus, sans toucher aux DNS du système. Hors de tout dépôt : notre dépôt le sert tel quel.
DNS = 'script.module.dnspython'
# QR code de la saisie des identifiants Catch-up TV depuis un téléphone (dp/telephone.py) : pur Python, sans dépendance.
QRCODE = 'script.module.pyqrcode'
TMDBHELPER = 'plugin.video.themoviedb.helper'
LECTEUR = 'alkoflix.select.json'

NOMS = {SKIN: 'Arctic Fuse 3', ALKOFLIX: 'alkoFlix', CATCHUP: 'Catch-up TV & More', LANGUE: 'la langue française',
        SONS: 'les sons Android TV', SAISIE: 'les suggestions du clavier',
        FLUX: 'la lecture des replays (InputStream Adaptive)', YOUTUBE: 'YouTube (bandes-annonces)',
        UPNEXT: "Up Next (l'épisode suivant)", VSTREAM: 'vStream', DNS: 'DNS Python (sites bloqués par le fournisseur)',
        INTRO: "TheIntroDB (passer l'intro)", QRCODE: 'le QR code (saisie depuis un téléphone)',
        'repository.jurialmunkey': "le dépôt d'Arctic Fuse 3", 'repository.alkoflix': "le dépôt d'alkoFlix",
        'catchuptvandmore.kodi.release': 'le dépôt de Catch-up TV', 'repository.vstream': 'le dépôt de vStream',
        'repository.tidb.repo': 'le dépôt de TheIntroDB'}
# Dépôt officiel de chaque extension. Le script les installe lui-même : Kodi refuse d'installer un dépôt
# en tant que dépendance d'une autre extension.
DEPOTS = {SKIN: 'repository.jurialmunkey', ALKOFLIX: 'repository.alkoflix', CATCHUP: 'catchuptvandmore.kodi.release',
          VSTREAM: 'repository.vstream', INTRO: 'repository.tidb.repo'}
# Si l'un d'eux ne s'installe pas (dépôt indisponible…), l'installation continue sans lui et le dit à la fin ;
# « Installer les extensions manquantes » le réessaie plus tard, sans toucher à l'interface.
FACULTATIFS = (LANGUE, SONS, SAISIE, FLUX, YOUTUBE, UPNEXT, INTRO, DNS, VSTREAM, QRCODE, 'repository.tidb.repo',
               'repository.vstream')

PACKS_URL = 'https://raw.githubusercontent.com/DaRk-PrOphEt/Kodi/main/v2/packs/'
# Métadonnées signées : version, nom et empreinte du dernier pack (voir dp/mises_a_jour.py).
METADONNEES = 'derniere.json'
# Clés publiques Ed25519 de l'éditeur : {identifiant: (rôle, clé hex)}. La principale signe les publications ; la
# clé de secours, gardée ailleurs, signe aussi et peut seule révoquer la principale (voir v2/DISTRIBUTION.md).
# Vide tant que l'éditeur n'a pas créé ses clés : aucune mise à jour d'interface n'est alors acceptée. Une clé de
# test n'a jamais sa place ici (contrôlé par la CI et par v2/distribution/generer_depot.py).
CLES_PUBLIQUES = {
    'dp-principale-2026': ('principale', '5194394ed4fe2cb86d816089b40798fadcf1ffede9e46a86ccd8af601439a435'),
    'dp-secours-2026': ('secours', '752f95012a46a566144a8f9e0dbc986ee3990af8087263bfe7f7ac12bcebbd48'),
}
CLES_REVOQUEES = ()   # clés publiques (hex) révoquées : refusées même si une clé neuve reprend leur nom
# Numéro des métadonnées publiées avec cette version du script : jamais moins, même sur un appareil neuf.
NUMERO_MIN = 3
# La 1.x (autre identifiant, autre dépôt) : la 2.0 ne s'installe pas à côté.
ANCIENNE_VERSION = ('script.dark-prophet', 'repository.dark-prophet')
# Limites d'un pack : les vrais font environ 12 Ko compressés, 45 Ko décompressés, 14 fichiers. Large marge,
# mais un fichier détourné ne peut pas saturer la mémoire ni le stockage d'un boîtier modeste.
PACK_MAX_TELECHARGE = 5 * 1024 * 1024   # octets reçus
PACK_MAX_ENTREE = 5 * 1024 * 1024       # un fichier décompressé
PACK_MAX_TOTAL = 20 * 1024 * 1024       # tous les fichiers décompressés
PACK_MAX_ENTREES = 500
IMAGE_MAX_TELECHARGE = 8 * 1024 * 1024  # fond d'écran, image « Plus »

# Seuls ces dossiers de réglages voyagent dans un pack : la mise en page, jamais les réglages d'extensions
# qui contiennent des identifiants.
DOSSIERS = (SKIN, 'script.skinvariables')

# Comptes que Catch-up TV & More sait utiliser (préfixe de ses réglages).
COMPTES = (('TF1+', 'tf1plus'), ('M6+ (6play)', '6play'), ('RMC BFM Play', 'rmcbfmplay'), ('SFR TV', 'sfrtv'),
           ('ABweb', 'abweb'))

PROFIL = xbmcvfs.translatePath('special://profile/')
ADDON_DATA = os.path.join(PROFIL, 'addon_data')
NOS_DONNEES = os.path.join(ADDON_DATA, ID)
SAUVEGARDE = os.path.join(NOS_DONNEES, 'sauvegarde')
FICHIER_FORMULE = os.path.join(NOS_DONNEES, 'formule')
FICHIER_FOND = os.path.join(NOS_DONNEES, 'fond')
# Fonds proposés en plus de celui d'AF3 : (nom affiché, fichier publié dans packs/fonds, vérifié par les
# métadonnées signées). Aucun en 2.0 (choix du lot 5 : le fond natif, sobre et léger) ; le mécanisme reste prêt.
FONDS = ()
ETAT_AVANT = os.path.join(NOS_DONNEES, 'etat_avant.json')
PAQUETS = xbmcvfs.translatePath('special://home/addons/packages/')
# Posé par le pack lui-même (même transaction que l'interface) : l'interface réellement en place.
MARQUEUR_PACK = os.path.join(ADDON_DATA, 'script.skinvariables', 'nodes', SKIN, 'dark-prophet2.json')
# Place à garder libre en plus de ce qu'on écrit : Kodi doit pouvoir enregistrer ses propres fichiers.
MARGE_PLACE = 5 * 1024 * 1024
