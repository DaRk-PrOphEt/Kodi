# -*- coding: utf-8 -*-
"""Sauvegarde des réglages d'habillage d'avant la première installation, et leur restauration
(« Réinitialiser les réglages »), par les mêmes transactions que l'application d'un pack."""
import os
import shutil
from xml.etree import ElementTree

from dp import constantes as C
from dp import kodi
from dp import transactions
from dp import verrou

def taille_dossiers(racine):
    return sum(taille + 4096 for dossier in C.DOSSIERS
               for taille in transactions.inventaire(os.path.join(racine, dossier)).values())


def sauvegarder_actuel():
    """Copie des réglages d'habillage d'AVANT la première installation : c'est
    elle que « Réinitialiser les réglages » remet. On ne la remplace donc pas
    aux installations et mises à jour suivantes. Elle est copiée à côté puis
    renommée : un dossier « sauvegarde » présent est toujours complet ; une copie
    interrompue (sauvegarde.tmp) est refaite à la tentative suivante. Lève
    PackNonApplique en cas d'échec : il ne faut alors rien remplacer."""
    if os.path.isdir(C.SAUVEGARDE):
        return
    with verrou.verrou(C.ADDON_DATA) as garde:
        _sauvegarder(garde)


def _sauvegarder(garde=lambda: None, cible=None):
    cible = cible or C.SAUVEGARDE
    provisoire = cible + '.tmp'
    try:
        shutil.rmtree(provisoire, ignore_errors=True)
        transactions.verifier_place(C.ADDON_DATA, taille_dossiers(C.ADDON_DATA))
        os.makedirs(provisoire)
        attendu = {}
        for dossier in C.DOSSIERS:
            source = os.path.join(C.ADDON_DATA, dossier)
            if os.path.isdir(source):
                shutil.copytree(source, os.path.join(provisoire, dossier))
                attendu.update({dossier + '/' + relatif: taille for relatif, taille in transactions.inventaire(source).items()})
        if transactions.inventaire(provisoire) != attendu:
            raise OSError('copie incomplète')
        for relatif in attendu:
            transactions.forcer_ecriture(os.path.join(provisoire, *relatif.split('/')))
        garde()
        os.replace(provisoire, cible)
        transactions.forcer_ecriture(os.path.dirname(cible))
    except OSError as erreur:
        kodi.log('sauvegarde impossible : %r' % erreur)
        shutil.rmtree(provisoire, ignore_errors=True)
        raise transactions.PackNonApplique("La sauvegarde de tes réglages actuels n'a pas pu être faite (%s).[CR]"
                              "Rien n'a été modifié." % transactions.cause(erreur))


def remettre_sauvegarde(source=None):
    """Remet les réglages d'habillage sauvegardés dans `source` (par défaut ceux d'avant la
    première installation ; voir remplacer_dossiers). La sauvegarde est copiée, jamais
    déplacée : elle reste intacte si la remise échoue. Lève PackNonApplique dans ce cas."""
    source = source or C.SAUVEGARDE
    attendu = {}
    try:
        for dossier in C.DOSSIERS:
            attendu.update({dossier + '/' + relatif: taille
                            for relatif, taille in transactions.inventaire(os.path.join(source, dossier)).items()})
        # Une sauvegarde d'avant la 1.17.7 n'a jamais été vérifiée : on refuse au moins
        # de remettre des réglages d'habillage illisibles.
        reglages = os.path.join(source, C.SKIN, 'settings.xml')
        if os.path.isfile(reglages):
            ElementTree.parse(reglages)
    except (OSError, ElementTree.ParseError) as erreur:
        kodi.log('sauvegarde illisible : %r' % erreur)
        raise transactions.PackNonApplique("La sauvegarde des réglages d'origine est illisible (%s).[CR]"
                              "Rien n'a été modifié." % transactions.cause(erreur))

    def preparer(nouveau):
        for dossier in C.DOSSIERS:
            origine = os.path.join(source, dossier)
            if os.path.isdir(origine):
                shutil.copytree(origine, os.path.join(nouveau, dossier), dirs_exist_ok=True)
        for relatif in attendu:
            transactions.forcer_ecriture(os.path.join(nouveau, *relatif.split('/')))

    transactions.remplacer_dossiers(C.ADDON_DATA, preparer, attendu)

