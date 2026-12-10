# -*- coding: utf-8 -*-
"""Place nécessaire avant une installation, archives d'installation de Kodi, « Nettoyer Kodi »."""
import glob
import os
import re
import time

import xbmc

from dp import constantes as C
from dp import kodi
from dp import transactions

# Place prise par les gros composants d'Arctic Fuse 3, en Mo, archive téléchargée + fichiers extraits (Kodi
# garde les deux jusqu'au nettoyage). Mesuré au lot 1 de la 2.0 (01/12/2026, AF3 3.6.1, Kodi 21.3) : installation
# neuve 632 à 653 Mo selon la formule, dont 233 à 240 Mo d'archives. Indicatif : tailles et dépendances changent.
TAILLES_ARCTIC = {C.SKIN: 70, 'resource.images.arctic.splash': 160, 'resource.images.studios.coloured': 130,
                  'resource.font.inter.unicode': 40, C.TMDBHELPER: 25}
# Le reste : alkoFlix et ses bases (82 Mo au premier usage), Catch-up TV et ses logos, langue, YouTube, modules.
TAILLE_RESTE = 220
# vStream, DNS Python et TheIntroDB (ancienne Full) : ce qu'ajoute le passage d'une Allégée ou d'une Standard de la
# 2.0.0 à la version unique, ou « Installer les extensions manquantes ». Archives comprises, avec de la marge.
COMPLEMENTS = (C.VSTREAM, C.DNS, C.INTRO)
TAILLE_COMPLEMENTS = 30
ARCHIVE = re.compile(r'^(?P<id>.+)-(?P<version>\d[\w.+~ -]*)\.zip$')   # Kodi écrit « 1.0.0 matrix.1 » pour 1.0.0+matrix.1


def evaluer_place():
    """(verdict, Mo libres, Mo estimés) pour installer ce qui manque. verdict : 'ok', 'inconnue' (l'appareil ne
    donne pas son espace libre), 'juste' (moins de 125 % de l'estimation) ou 'insuffisante' (moins de 75 % :
    l'écart dépasse ce que l'imprécision de l'estimation peut expliquer)."""
    manquants = [addon_id for addon_id in TAILLES_ARCTIC if not kodi.installe(addon_id)]
    besoin = sum(TAILLES_ARCTIC[addon_id] for addon_id in manquants) + (TAILLE_RESTE if manquants else 0)
    if any(not kodi.installe(addon_id) for addon_id in COMPLEMENTS):
        besoin += TAILLE_COMPLEMENTS
    if not besoin:
        return 'ok', None, 0
    libre = transactions.place_libre(C.PAQUETS)
    if libre is None:
        return 'inconnue', None, besoin
    libre //= 1000 * 1000
    if libre < besoin * 0.75:
        return 'insuffisante', libre, besoin
    if libre < besoin * 1.25:
        return 'juste', libre, besoin
    return 'ok', libre, besoin


def controler_place():
    """Avant d'installer : True pour continuer. Rien n'est installé ni effacé ici ; l'utilisateur garde la main
    sauf si la place manque manifestement."""
    verdict, libre, besoin = evaluer_place()
    if verdict == 'ok':
        return True
    if verdict == 'inconnue':
        kodi.dialog().ok(C.TITRE, "L'espace libre de l'appareil n'a pas pu être vérifié. L'installation demande environ "
                                  "%d Mo." % besoin)
        return True
    constat = "Il reste environ %d Mo libres ; l'installation demande environ %d Mo (estimation)." % (libre, besoin)
    if verdict == 'insuffisante':
        kodi.dialog().ok(C.TITRE, constat + "[CR]Elle ne peut pas aboutir : rien n'a été installé. Libère de la place "
                                            "(« Nettoyer Kodi », applications Android inutiles) puis relance.")
        return False
    return kodi.dialog().yesno(C.TITRE, constat + "[CR]L'installation risque d'échouer faute de place. Continuer quand même ?")


def nettoyer_paquets(jours=1):
    """Au démarrage : Kodi garde l'archive de chaque version de chaque extension sans jamais rien effacer (jusqu'à
    60 Mo par version d'Arctic Fuse 3). On retire celles de plus de `jours` jours, sans rien demander."""
    limite = time.time() - jours * 86400
    for fichier in glob.glob(os.path.join(C.PAQUETS, '*.zip')):
        try:
            if os.path.getmtime(fichier) < limite:
                os.remove(fichier)
        except OSError as erreur:
            kodi.log('paquet gardé %s : %r' % (os.path.basename(fichier), erreur))


def nettoyer_paquets_installes():
    """Après une installation réussie : retire les archives des versions désormais installées (Kodi les
    retélécharge s'il en a besoin). Les autres archives (versions différentes, fichiers inconnus) sont gardées ;
    nos propres transactions et sauvegardes n'en dépendent pas. Renvoie les octets libérés."""
    installees = {a.get('addonid'): a.get('version') for a in
                  (kodi.rpc('Addons.GetAddons', {'installed': True, 'properties': ['version']}) or {}).get('addons') or []}
    libere = 0
    for fichier in glob.glob(os.path.join(C.PAQUETS, '*.zip')):
        trouve = ARCHIVE.match(os.path.basename(fichier))
        if not trouve or installees.get(trouve.group('id')) != trouve.group('version').replace(' ', '+'):
            continue
        try:
            taille = os.path.getsize(fichier)
            os.remove(fichier)
            libere += taille
        except OSError as erreur:
            kodi.log('paquet gardé %s : %r' % (os.path.basename(fichier), erreur))
    kodi.log('archives des versions installées retirées : %d Mo' % round(libere / 1048576))
    return libere


def vider(dossier, garder=()):
    """Supprime le contenu d'un dossier (pas le dossier). Renvoie les octets libérés."""
    libere = 0
    for chemin, _, fichiers in os.walk(dossier, topdown=False):
        for fichier in fichiers:
            if fichier.endswith(garder):
                continue
            complet = os.path.join(chemin, fichier)
            try:
                taille = os.path.getsize(complet)
                os.remove(complet)
                libere += taille
            except OSError:
                pass   # fichier en cours d'utilisation : on le laisse
        if chemin != dossier:
            try:
                os.rmdir(chemin)
            except OSError:
                pass
    return libere


def taille_fichier(chemin):
    """Taille d'un fichier, 0 s'il a disparu entre-temps (journal SQLite…)."""
    try:
        return os.path.getsize(chemin)
    except OSError:
        return 0


def taille(dossier, garder=()):
    return sum(taille_fichier(os.path.join(chemin, f)) for chemin, _, fichiers in os.walk(dossier)
               for f in fichiers if not f.endswith(garder))


def categories_nettoyables():
    """[(clé, libellé, octets estimés, cochée par défaut)]. Rien de personnel : ni réglages, ni comptes, ni favoris,
    ni progressions, ni bases d'extensions, ni nos sauvegardes et transactions (toutes dans addon_data)."""
    import xbmcvfs
    vignettes = taille(os.path.join(C.PROFIL, 'Thumbnails')) + sum(
        taille_fichier(b) for b in glob.glob(os.path.join(C.PROFIL, 'Database', 'Textures*.db*')))
    return [('archives', "Archives d'installation des extensions", taille(C.PAQUETS), True),
            ('temporaires', 'Fichiers temporaires de Kodi', taille(xbmcvfs.translatePath('special://temp/'), garder=('.log',)), True),
            ('vignettes', 'Vignettes (se refont en naviguant : réseau sollicité, Kodi plus lent un moment)', vignettes, False)]


def nettoyer():
    """À la demande : l'utilisateur voit chaque catégorie et sa taille, choisit, confirme ; on annonce ce qui a été
    réellement libéré. Les vignettes sont facultatives (décochées) ; Kodi ne se ferme que si elles ont été vidées."""
    import xbmcvfs
    categories = categories_nettoyables()
    choix = kodi.dialog().multiselect('Nettoyer Kodi : que retirer ?',
                                      ['%s — environ %d Mo' % (libelle, round(octets / 1048576)) for _, libelle, octets, _ in categories],
                                      preselect=[i for i, c in enumerate(categories) if c[3]])
    if not choix:
        return
    retenues = [categories[i][0] for i in choix]
    estime = sum(categories[i][2] for i in choix)
    if not kodi.dialog().yesno(C.TITRE, "Retirer environ %d Mo ?[CR]Tes réglages, comptes, favoris et reprises ne sont pas touchés."
                               % round(estime / 1048576)):
        return
    libere = 0
    if 'archives' in retenues:
        libere += vider(C.PAQUETS)
    if 'temporaires' in retenues:
        libere += vider(xbmcvfs.translatePath('special://temp/'), garder=('.log',))
    if 'vignettes' in retenues:
        # Kodi tient la liste de ses vignettes dans une base : on ne vide les vignettes que si la base part avec.
        try:
            for base in glob.glob(os.path.join(C.PROFIL, 'Database', 'Textures*.db*')):
                taille_base = os.path.getsize(base)
                os.remove(base)
                libere += taille_base
            libere += vider(os.path.join(C.PROFIL, 'Thumbnails'))
        except OSError as erreur:
            kodi.log('vignettes gardées : %r' % erreur)
    kodi.log('nettoyage : %s, %d Mo libérés' % (', '.join(retenues), round(libere / 1048576)))
    if 'vignettes' in retenues:
        kodi.dialog().ok(C.TITRE, "%d Mo libérés.[CR]Kodi va se fermer : relance-le. Les images reviendront au fil de la "
                                  "navigation." % round(libere / 1048576))
        xbmc.executebuiltin('Quit')
    else:
        kodi.dialog().ok(C.TITRE, '%d Mo libérés.' % round(libere / 1048576))
