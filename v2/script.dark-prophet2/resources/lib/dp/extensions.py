# -*- coding: utf-8 -*-
"""Installation des extensions et de leurs dépôts : catalogue établi par JSON-RPC, attentes bornées,
dépendances obligatoires (on s'arrête) et facultatives (on continue)."""
import xbmc

from dp import constantes as C
from dp import kodi

# Temps laissé au catalogue d'un dépôt pour arriver (dépôt tout juste installé, connexion lente) avant de
# conclure qu'une extension n'y est pas : court pour le confort, long pour l'indispensable.
ATTENTE_CATALOGUE_FACULTATIF = 10
ATTENTE_CATALOGUE_OBLIGATOIRE = 120


def rafraichir_depots():
    # Les dépôts tiers viennent d'être installés : Kodi doit avoir lu leur catalogue avant d'y trouver quoi que ce soit.
    xbmc.executebuiltin('UpdateAddonRepos')
    xbmc.sleep(8000)


def au_catalogue(addon_id):
    """True ou False selon que les dépôts de Kodi proposent l'extension (non installée) ; None si Kodi ne
    donne pas de liste exploitable : l'absence n'est alors pas établie."""
    try:
        proposees = (kodi.rpc('Addons.GetAddons', {'installed': False}) or {}).get('addons') or []
    except (TypeError, ValueError):
        return None
    if not proposees:
        return None
    return any(a.get('addonid') == addon_id for a in proposees)


def attendre_catalogue(addon_id, secondes):
    """Relit la liste des extensions proposées toutes les 5 s tant que l'extension en est absente.
    Renvoie True (proposée), False (toujours absente) ou None (liste illisible)."""
    moniteur = xbmc.Monitor()
    etat = au_catalogue(addon_id)
    for _ in range(secondes // 5):
        if etat is not False or moniteur.waitForAbort(5):
            return etat
        etat = au_catalogue(addon_id)
    return etat


def installer_extension(addon_id):
    """Lance l'installation, confirme à la place de l'utilisateur et attend qu'elle aboutisse."""
    if kodi.installe(addon_id):
        return True
    # Livrée avec Kodi mais éteinte (InputStream Adaptive sur certains appareils), ou éteinte par un passage
    # de la Full à une autre formule : on l'allume.
    kodi.rpc('Addons.SetAddonEnabled', {'addonid': addon_id, 'enabled': True})
    if kodi.attendre('System.HasAddon(%s)' % addon_id, 2):
        return True
    # Kodi ne fait rien (ni question ni message) pour une extension que ses dépôts ne proposent pas encore :
    # on attend qu'elle y figure avant de la demander.
    delai = ATTENTE_CATALOGUE_FACULTATIF if addon_id in C.FACULTATIFS else ATTENTE_CATALOGUE_OBLIGATOIRE
    if attendre_catalogue(addon_id, delai) is False:
        kodi.log('%s absent des catalogues des dépôts (attendu %d s) : installation non lancée' % (addon_id, delai))
        return False
    # Une question déjà à l'écran vient d'ailleurs (installation précédente) : jamais de « Oui » tardif alors.
    tardive_possible = addon_id not in (C.SKIN, C.LANGUE) and not xbmc.getCondVisibility('Window.IsVisible(yesnodialog)')
    xbmc.executebuiltin('InstallAddon(%s)' % addon_id)
    question = kodi.attendre('Window.IsVisible(yesnodialog)', 15)
    if question:
        xbmc.executebuiltin('SendClick(%d)' % kodi.BOUTON_OUI)
    elif not kodi.installe(addon_id):
        kodi.log('%s : pas encore de question de Kodi, on attend (installation lente ou silencieuse)' % addon_id)
    moniteur = xbmc.Monitor()
    for tour in range(600):
        if kodi.installe(addon_id):
            break
        if not question and tardive_possible and tour < 120 and xbmc.getCondVisibility('Window.IsVisible(yesnodialog)'):
            # Question arrivée en retard (appareil lent), dans la minute. Pas pour l'habillage et la langue : leur
            # question d'après installation (« basculer tout de suite ? ») attend un Non.
            question = True
            xbmc.executebuiltin('SendClick(%d)' % kodi.BOUTON_OUI)
        if xbmc.getCondVisibility('Window.IsVisible(okdialog)'):
            xbmc.executebuiltin('Dialog.Close(okdialog)')   # Kodi annonce un échec (dépendance introuvable…)
            kodi.log('%s : échec annoncé par Kodi' % addon_id)
            return False
        if moniteur.waitForAbort(0.5):
            return False
    else:
        kodi.log('%s : toujours pas installé après cinq minutes' % addon_id)
        return False
    xbmc.sleep(5000)   # les dépendances finissent de s'installer juste après
    if addon_id in (C.SKIN, C.LANGUE) and kodi.attendre('Window.IsVisible(yesnodialog)', 5):
        # Kodi propose de basculer tout de suite : non, le script s'en charge au bon moment.
        xbmc.executebuiltin('SendClick(%d)' % kodi.BOUTON_NON)
        xbmc.sleep(1000)
    return True


def installer_tout(addon_ids):
    """Installe ce qui manque. Renvoie False (après l'avoir dit) au premier échec d'une extension obligatoire."""
    manquants = []
    for addon_id in addon_ids:
        if not kodi.installe(addon_id):
            depot = C.DEPOTS.get(addon_id)
            if depot and not kodi.installe(depot):
                manquants.append(depot)
            manquants.append(addon_id)
    if not manquants:
        return True
    # Arctic Fuse 3 demande des versions de ses dépendances plus récentes que celles du dépôt officiel de Kodi :
    # sans « Mettre à jour les extensions officielles depuis : Tous les dépôts », Kodi refuse de l'installer.
    kodi.rpc('Settings.SetSettingValue', {'setting': 'addons.updatemode', 'value': 1})
    import xbmcgui
    progression = xbmcgui.DialogProgressBG()
    progression.create(C.TITRE, 'Lecture des dépôts…')
    try:
        rafraichir_depots()
        for numero, addon_id in enumerate(manquants):
            progression.update(int(100 * numero / len(manquants)), C.TITRE, 'Installation de %s…' % C.NOMS[addon_id])
            if numero and manquants[numero - 1] in C.DEPOTS.values():
                rafraichir_depots()   # un dépôt vient d'arriver : Kodi doit lire son catalogue
            # Sur un Kodi tout neuf, les catalogues arrivent parfois après la première tentative : on réessaie une fois.
            if not installer_extension(addon_id) and not (rafraichir_depots() or installer_extension(addon_id)):
                if addon_id in C.FACULTATIFS:
                    kodi.log('%s (facultatif) non installé après deux essais, on continue sans' % addon_id)
                    continue
                kodi.log('%s (obligatoire) non installé : formule arrêtée' % addon_id)
                if addon_id == C.SKIN:
                    kodi.dialog().ok(C.TITRE, "Arctic Fuse 3 n'a pas pu être installé.[CR]Son dépôt ne propose peut-être pas "
                                              "de version pour ce Kodi (testé avec Kodi 21.3 Omega), ou la connexion a coupé. "
                                              "L'habillage actuel n'a pas changé.")
                else:
                    kodi.dialog().ok(C.TITRE, "%s n'a pas pu être installé.[CR]Vérifie la connexion puis relance "
                                              "(testé avec Kodi 21.3 Omega)." % C.NOMS[addon_id])
                return False
    finally:
        progression.close()
    return True


def utilisateurs(addon_id, sauf=()):
    """Extensions activées (hors `sauf`) qui ont besoin de `addon_id`."""
    toutes = (kodi.rpc('Addons.GetAddons', {'enabled': True, 'properties': ['dependencies']}) or {}).get('addons') or []
    return sorted(a['addonid'] for a in toutes if a.get('addonid') not in sauf and addon_id != a.get('addonid')
                  and any(dep.get('addonid') == addon_id and not dep.get('optional') for dep in a.get('dependencies') or []))


def activer(addon_ids, actif):
    """Allume ou éteint des extensions installées (passage d'une formule à l'autre). Kodi n'a pas de
    désinstallation par JSON-RPC ; une extension éteinte ne lance plus de service ni de menu, ses données restent
    (retour à la Full sans rien perdre). Une extension dont une autre extension activée a besoin n'est pas éteinte."""
    gardees = set()
    if not actif:
        # Jusqu'à stabilité : une extension gardée allumée (utilisée ailleurs) garde à son tour ses dépendances.
        while True:
            eteintes = set(addon_ids) - gardees
            nouvelles = {a for a in eteintes if utilisateurs(a, sauf=eteintes)}
            if not nouvelles:
                break
            gardees |= nouvelles
        for addon_id in sorted(gardees):
            kodi.log('%s gardé activé : nécessaire à %s' % (addon_id, ', '.join(utilisateurs(addon_id, sauf=set(addon_ids) - gardees))))
    for addon_id in addon_ids:
        details = (kodi.rpc('Addons.GetAddonDetails', {'addonid': addon_id, 'properties': ['enabled']}) or {}).get('addon')
        if not details or details.get('enabled') == actif or addon_id in gardees:
            continue
        kodi.rpc('Addons.SetAddonEnabled', {'addonid': addon_id, 'enabled': actif})
        kodi.log('%s %s' % (addon_id, 'activé' if actif else 'désactivé (hors de la formule)'))


def etat(addon_ids):
    """{extension : activée ?} ; None si elle n'est pas installée."""
    resultat = {}
    for addon_id in addon_ids:
        details = (kodi.rpc('Addons.GetAddonDetails', {'addonid': addon_id, 'properties': ['enabled']}) or {}).get('addon')
        resultat[addon_id] = details.get('enabled') if details else None
    return resultat
