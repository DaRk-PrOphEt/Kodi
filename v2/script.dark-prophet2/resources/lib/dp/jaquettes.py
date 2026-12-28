"""Changement local de présentation, sans téléchargement ni réinstallation."""
import json
import shutil
import time
from pathlib import Path
from urllib.parse import urlencode
from xml.etree import ElementTree

import xbmc

from dp import constantes as C
from dp import kodi
from dp import transactions

NOEUDS = Path('script.skinvariables', 'nodes', C.SKIN)
ETAT = NOEUDS / 'dark-prophet2-jaquettes.json'
ACCUEIL = NOEUDS / 'skinvariables-shortcut-homewidgets.json'
DIFFUSEURS = NOEUDS / 'skinvariables-shortcut-dp2diffuseurs.json'
PLATEFORMES = [('8', 'Netflix'), ('119', 'Prime Video'), ('337', 'Disney+'), ('350', 'Apple TV'),
               ('1899', 'HBO Max'), ('531', 'Paramount+'), ('58:FR', 'Canal VOD')]
RUBRIQUES = {
    'home': [('homefilms', 'Tendances Films', 'diffuseurs'), ('homeseries', 'Tendances Séries', 'diffuseurs')],
    '1101': [('1101', 'Derniers ajouts', 'films')],
    '1102': [('1102', 'Derniers ajouts', 'series')],
    '1103': [('1103', 'Tendances Films d’animation', 'anim-films'),
             ('1103series', 'Tendances Séries animées', 'anim-series')],
}


def _diffuseurs(racine, lignes):
    fichier = racine / DIFFUSEURS
    chemin = 'plugin://script.skinvariables/?info=get_shortcuts_node&menu=dp2diffuseurs&skin=' + C.SKIN
    guid = 'guid-dp2-rangee-diffuseurs'
    existantes = [x for x in lignes if x.get('guid') == guid]
    if existantes:
        if len(existantes) != 1 or existantes[0].get('path') != chemin:
            raise ValueError
        if fichier.is_file():
            return
    else:
        if fichier.exists():
            raise ValueError
        position = next((i + 1 for i, x in enumerate(lignes) if x.get('guid') == 'guid-dp2-rangee-acces'), len(lignes))
        lignes.insert(position, dict(label='Films par diffuseur', icon='special://skin/extras/icons/bars.png',
                                     target='videos', widget_style='Square', widget_limit='25', guid=guid, path=chemin))
    tuiles = []
    for identifiant, nom in PLATEFORMES:
        numero = identifiant.split(':')[0]
        icone = 'special://home/addons/%s/resources/media/diffuseurs/%s.png' % (C.ID, numero)
        requete = urlencode(dict(mode='build_movie_list', action='alkopaste_catalogue', catalogue_section='films',
                                 catalogue_sort='date', fav_type='movie', catalogue_filter_type='provider',
                                 catalogue_filter_value=identifiant, name=nom))
        tuiles.append(dict(label=nom, target='videos', icon=icone, guid='guid-dp2-diffuseur-' + numero,
                           path='plugin://%s/?%s' % (C.ALKOFLIX, requete)))
    fichier.write_text(json.dumps(tuiles, ensure_ascii=False, indent=2), encoding='utf-8')


def ancienne(racine):
    if not actif(racine):
        return (Path(racine) / ACCUEIL).is_file() and not (Path(racine) / DIFFUSEURS).is_file()
    try:
        etat = json.loads((Path(racine) / ETAT).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    return isinstance(etat, dict) and (RUBRIQUES.keys() - {'home'}) <= etat.keys() and 'tendances' not in etat


def _rangees(lignes, hub, activer, actualiser):
    autres = lignes[:]
    # Les deux rangées de l’accueil sont insérées après la même ancre.
    for identifiant, libelle, categorie in reversed(RUBRIQUES[hub]) if hub == 'home' else RUBRIQUES[hub]:
        guid = 'guid-dp2-jaquettes-' + identifiant
        cible = 'plugin://%s/?action=jaquettes&hub=%s' % (C.ID, identifiant)
        existantes = [x for x in autres if x.get('guid') == guid]
        if activer and existantes and (not actualiser or len(existantes) != 1 or existantes[0].get('path') != cible):
            raise ValueError
        autres = [x for x in autres if x.get('guid') != guid or x.get('path') != cible]
        if activer:
            ancre = 'guid-dp2-rangee-' + categorie
            position = next((i + 1 for i, x in enumerate(autres) if x.get('guid') == ancre), len(autres))
            autres.insert(position, dict(label=libelle, icon='special://skin/extras/icons/bars.png',
                                         target='videos', widget_style='Poster', widget_limit='11', guid=guid, path=cible))
    return autres


def actif(racine):
    return (Path(racine) / ETAT).is_file()


def _reglage(xml, nom, valeur):
    element = next((x for x in xml if x.get('id', '').lower() == nom.lower()), None)
    if element is None:
        element = ElementTree.SubElement(xml, 'setting', id=nom, type='string')
    element.text = valeur


def _modifier(racine, activer, actualiser=False):
    """Dans la copie de préparation seulement. Sauver les modes, jamais les listes personnelles."""
    etat = racine / ETAT
    ancien = json.loads(etat.read_text(encoding='utf-8')) if etat.is_file() else {}
    fichier = racine / C.SKIN / 'settings.xml'
    arbre = ElementTree.parse(fichier)
    xml = arbre.getroot()
    if xml.tag != 'settings' or not isinstance(ancien, dict):
        raise ValueError
    classique = not activer and not etat.is_file()
    for hub in RUBRIQUES:
        if classique and hub != 'home':
            continue
        chemin = racine / NOEUDS / ('skinvariables-shortcut-%swidgets.json' % hub)
        lignes = json.loads(chemin.read_text(encoding='utf-8'))
        if not isinstance(lignes, list) or not all(isinstance(x, dict) for x in lignes):
            raise ValueError
        if hub == 'home':
            _diffuseurs(racine, lignes)
        autres = _rangees(lignes, hub, activer, actualiser)
        nom = 'homeswitcher.%s.mode' % hub
        mode = next((x for x in xml if x.get('id', '').lower() == nom), None)
        if hub == 'home':
            if mode is None or mode.text == 'Standard':
                _reglage(xml, nom, 'Simple')
        elif activer and not actualiser:
            ancien[hub] = None if mode is None else mode.text or ''
            _reglage(xml, nom, 'Simple')
        elif not activer and mode is not None and mode.text == 'Simple':
            if hub not in ancien or not isinstance(ancien[hub], (str, type(None))):
                raise ValueError
            if ancien[hub] is None:
                xml.remove(mode)
            else:
                mode.text = ancien[hub]
        chemin.write_text(json.dumps(autres, ensure_ascii=False, indent=2), encoding='utf-8')
    _reglage(xml, 'Shortcuts.RebuildDateTime', time.strftime('%Y-%m-%d_%H:%M:%S'))
    arbre.write(fichier, encoding='utf-8')
    if activer:
        ancien["tendances"] = True
        etat.write_text(json.dumps(ancien), encoding='utf-8')
    elif etat.is_file():
        etat.unlink()


def preparer_mode(dossier, activer, attendu, actualiser=False):
    racine = Path(dossier)
    try:
        _modifier(racine, activer, actualiser)
    except (ValueError, ElementTree.ParseError, LookupError) as erreur:
        raise OSError('réglages illisibles') from erreur
    fichiers = [Path(C.SKIN, 'settings.xml'), DIFFUSEURS]
    fichiers.extend(NOEUDS / ('skinvariables-shortcut-%swidgets.json' % hub) for hub in RUBRIQUES)
    if activer:
        fichiers.append(ETAT)
    else:
        attendu.pop(ETAT.as_posix(), None)
    for relatif in fichiers:
        attendu[relatif.as_posix()] = (racine / relatif).stat().st_size
        transactions.forcer_ecriture(racine / relatif)


def appliquer(racine, activer, *, actualiser=False):
    racine = Path(racine)
    attendu = {dossier + '/' + nom: taille for dossier in C.DOSSIERS
               for nom, taille in transactions.inventaire(racine / dossier).items()}

    def preparer(nouveau):
        copie = Path(nouveau)
        if actualiser:
            if activer != actif(racine) or not ancienne(racine):
                raise OSError('présentation déjà actualisée')
        elif actif(racine) == activer:
            raise OSError('mode déjà modifié')
        for dossier in C.DOSSIERS:
            source = racine / dossier
            if source.is_symlink() or any(p.is_symlink() for p in source.rglob('*')):
                raise OSError('lien dans les réglages')
            shutil.copytree(source, copie / dossier, dirs_exist_ok=True)
        if transactions.inventaire(copie) != attendu:
            raise OSError('copie incomplète ou réglages modifiés')
        preparer_mode(copie, activer, attendu, actualiser)
        for relatif in attendu:
            transactions.forcer_ecriture(copie / relatif)

    transactions.remplacer_dossiers(str(racine), preparer, attendu)


def selection(courant=False):
    modes = ['Classique — accès rapides et diffuseurs', 'Jaquettes — diffuseurs, tendances et derniers ajouts']
    return kodi.dialog().select('Présentation des rubriques', modes, preselect=int(courant))


def choisir():
    from dp import installation, packs
    courant = actif(C.ADDON_DATA)
    choix = selection(courant)
    if choix not in (0, 1) or choix == int(courant):
        return
    if installation.lecture_en_cours() or xbmc.getSkinDir() != C.SKIN:
        kodi.dialog().ok(C.TITRE, 'Arrête la lecture et active Arctic Fuse 3 avant de changer de présentation.')
        return
    if not kodi.dialog().yesno(C.TITRE, 'Passer en mode %s ?[CR]Kodi va recharger l’habillage. '
                              'Tu peux revenir à l’autre mode ici à tout moment.' % ('Jaquettes' if choix else 'Classique')):
        return
    if packs.hors_de_l_habillage(lambda: appliquer(C.ADDON_DATA, bool(choix))):
        kodi.annoncer('Mode %s activé.' % ('Jaquettes' if choix else 'Classique'))
    elif actif(C.ADDON_DATA) == bool(choix):
        kodi.dialog().ok(C.TITRE, 'Choix enregistré. Réactive Arctic Fuse 3 dans les paramètres de Kodi.')


def actualiser():
    from dp import installation, packs
    if installation.lecture_en_cours() or xbmc.getSkinDir() != C.SKIN:
        kodi.dialog().ok(C.TITRE, 'Arrête la lecture et active Arctic Fuse 3 avant de mettre à jour les jaquettes.')
        return
    courant = actif(C.ADDON_DATA)
    message = ('Ajouter les diffuseurs et les tendances à l’accueil, puis actualiser les jaquettes des rubriques ?'
               if courant else 'Ajouter les diffuseurs sous les accès rapides de l’accueil ?')
    if kodi.dialog().yesno(C.TITRE, message + '[CR]Kodi va recharger l’habillage.'):
        if packs.hors_de_l_habillage(lambda: appliquer(C.ADDON_DATA, courant, actualiser=True)):
            kodi.annoncer('Accueil actualisé.')
