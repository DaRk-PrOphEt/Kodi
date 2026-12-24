"""Changement local de présentation, sans téléchargement ni réinstallation."""
import json
import shutil
import time
from pathlib import Path
from xml.etree import ElementTree

import xbmc

from dp import constantes as C
from dp import kodi
from dp import transactions

NOEUDS = Path('script.skinvariables', 'nodes', C.SKIN)
ETAT = NOEUDS / 'dark-prophet2-jaquettes.json'
RUBRIQUES = {'1101': 'Derniers ajouts', '1102': 'Derniers ajouts', '1103': 'Tendances'}


def actif(racine):
    return (Path(racine) / ETAT).is_file()


def _reglage(xml, nom, valeur):
    element = next((x for x in xml if x.get('id', '').lower() == nom.lower()), None)
    if element is None:
        element = ElementTree.SubElement(xml, 'setting', id=nom, type='string')
    element.text = valeur


def _modifier(racine, activer):
    """Dans la copie de préparation seulement. Sauver les modes, jamais les listes personnelles."""
    etat = racine / ETAT
    ancien = {} if activer else json.loads(etat.read_text(encoding='utf-8'))
    fichier = racine / C.SKIN / 'settings.xml'
    arbre = ElementTree.parse(fichier)
    xml = arbre.getroot()
    if xml.tag != 'settings' or not isinstance(ancien, dict):
        raise ValueError
    for hub, libelle in RUBRIQUES.items():
        chemin = racine / NOEUDS / ('skinvariables-shortcut-%swidgets.json' % hub)
        lignes = json.loads(chemin.read_text(encoding='utf-8'))
        if not isinstance(lignes, list) or not all(isinstance(x, dict) for x in lignes):
            raise ValueError
        guid = 'guid-dp2-jaquettes-' + hub
        cible = 'plugin://%s/?action=jaquettes&hub=%s' % (C.ID, hub)
        autres = [x for x in lignes if x.get('guid') != guid or x.get('path') != cible]
        nom = 'homeswitcher.%s.mode' % hub
        mode = next((x for x in xml if x.get('id', '').lower() == nom), None)
        if activer:
            if any(x.get('guid') == guid for x in lignes):
                raise ValueError
            ancien[hub] = None if mode is None else mode.text or ''
            _reglage(xml, nom, 'Simple')
            autres.append(dict(label=libelle, icon='special://skin/extras/icons/bars.png',
                               target='videos', widget_style='Poster', widget_limit='10', guid=guid, path=cible))
        elif mode is not None and mode.text == 'Simple':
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
        etat.write_text(json.dumps(ancien), encoding='utf-8')
    else:
        etat.unlink()


def preparer_mode(dossier, activer, attendu):
    racine = Path(dossier)
    try:
        _modifier(racine, activer)
    except (ValueError, ElementTree.ParseError, LookupError) as erreur:
        raise OSError('réglages illisibles') from erreur
    fichiers = [Path(C.SKIN, 'settings.xml')]
    fichiers.extend(NOEUDS / ('skinvariables-shortcut-%swidgets.json' % hub) for hub in RUBRIQUES)
    if activer:
        fichiers.append(ETAT)
    else:
        attendu.pop(ETAT.as_posix())
    for relatif in fichiers:
        attendu[relatif.as_posix()] = (racine / relatif).stat().st_size
        transactions.forcer_ecriture(racine / relatif)


def appliquer(racine, activer):
    racine = Path(racine)
    attendu = {dossier + '/' + nom: taille for dossier in C.DOSSIERS
               for nom, taille in transactions.inventaire(racine / dossier).items()}

    def preparer(nouveau):
        copie = Path(nouveau)
        if actif(racine) == activer:
            raise OSError('mode déjà modifié')
        for dossier in C.DOSSIERS:
            source = racine / dossier
            if source.is_symlink() or any(p.is_symlink() for p in source.rglob('*')):
                raise OSError('lien dans les réglages')
            shutil.copytree(source, copie / dossier, dirs_exist_ok=True)
        if transactions.inventaire(copie) != attendu:
            raise OSError('copie incomplète ou réglages modifiés')
        preparer_mode(copie, activer, attendu)
        for relatif in attendu:
            transactions.forcer_ecriture(copie / relatif)

    transactions.remplacer_dossiers(str(racine), preparer, attendu)


def selection(courant=False):
    modes = ['Classique — catégories seules', 'Jaquettes — jusqu’à 10 affiches par rubrique']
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
