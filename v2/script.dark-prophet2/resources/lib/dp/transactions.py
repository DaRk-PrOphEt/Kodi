# -*- coding: utf-8 -*-
"""Remplacement sûr des dossiers d'habillage (DOSSIERS) d'un profil : jamais à moitié écrits.
Tout se passe dans <addon_data>/<notre extension>/transaction (même stockage que les réglages, donc des
renommages simples) :
  1. « preparation » : le nouveau contenu est écrit dans transaction/nouveau, puis contrôlé ;
  2. « bascule » (noté sur disque) : chaque dossier actuel part dans transaction/ancien, le nouveau prend sa place ;
  3. le dossier de transaction est effacé.
Après une coupure : en « preparation », rien n'avait été touché, on jette la préparation ; en « bascule », le
nouveau contenu est complet et vérifié : on termine la bascule ; en « annulation » (échec pendant la bascule),
on termine le retour aux anciens réglages ; en « terminee », il ne reste qu'à effacer le dossier de transaction."""
import errno
import os
import shutil
import zipfile
import zlib

from dp import constantes as C
from dp import kodi
from dp import verrou

class PackNonApplique(Exception):
    """Les réglages n'ont pas été remplacés : ceux d'avant sont intacts (le message le dit)."""


def cause(erreur):
    if getattr(erreur, 'errno', None) == errno.ENOSPC:
        return 'stockage plein'
    if getattr(erreur, 'errno', None) == errno.EXDEV:
        return 'dossiers sur des stockages différents'
    return getattr(erreur, 'strerror', None) or str(erreur)


def place_libre(chemin):
    """Octets disponibles là où `chemin` sera écrit, ou None si l'appareil ne le dit pas."""
    while not os.path.isdir(chemin) and os.path.dirname(chemin) != chemin:
        chemin = os.path.dirname(chemin)
    try:
        return shutil.disk_usage(chemin).free
    except (OSError, ValueError):
        return None


def verifier_place(chemin, octets):
    """Refuse AVANT toute écriture s'il manque de la place. Si l'appareil ne donne pas
    l'espace libre, on continue : rien n'est supprimé avant que la copie soit complète,
    un stockage plein ne fait qu'interrompre la préparation."""
    libre, besoin = place_libre(chemin), octets + C.MARGE_PLACE
    if libre is None:
        kodi.log('espace libre inconnu pour %s : on continue' % chemin)
    elif libre < besoin:
        raise PackNonApplique("Pas assez de place sur l'appareil (il faut environ %d Mo de libre).[CR]"
                              "Tes réglages actuels n'ont pas été modifiés. Lance « Nettoyer Kodi » puis réessaie."
                              % (besoin // 1048576 + 1))


def inventaire(dossier):
    """{chemin relatif : taille} des fichiers sous `dossier` ({} s'il n'existe pas).
    Lève OSError si un sous-dossier est illisible, au lieu de l'ignorer."""
    if not os.path.isdir(dossier):
        return {}
    contenu = {}

    def illisible(erreur):
        raise erreur

    for chemin, _, fichiers in os.walk(dossier, onerror=illisible):
        for fichier in fichiers:
            complet = os.path.join(chemin, fichier)
            contenu[os.path.relpath(complet, dossier).replace(os.sep, '/')] = os.path.getsize(complet)
    return contenu


def forcer_ecriture(chemin):
    """Fait écrire réellement un fichier ou un dossier sur le stockage, pour qu'une coupure
    de courant ne laisse pas un fichier vide derrière un renommage. Au mieux : certains
    systèmes refusent (dossiers sous Windows), sans gravité."""
    try:
        fd = os.open(chemin, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def dossier_transaction(racine):
    return os.path.join(racine, C.ID, 'transaction')


def transaction_en_attente(racine):
    transaction = dossier_transaction(racine)
    return os.path.isdir(transaction) or os.path.isdir(transaction + '.fin')


def noter_etape(transaction, etape):
    provisoire = os.path.join(transaction, 'etape.tmp')
    with open(provisoire, 'w') as sortie:
        sortie.write(etape)
        sortie.flush()
        os.fsync(sortie.fileno())
    os.replace(provisoire, os.path.join(transaction, 'etape'))
    forcer_ecriture(transaction)


def lire_etape(transaction):
    try:
        with open(os.path.join(transaction, 'etape')) as source:
            return source.read().strip()
    except OSError:
        return ''


def chemins_du_dossier(racine, transaction, dossier):
    return (os.path.join(racine, dossier), os.path.join(transaction, 'nouveau', dossier),
            os.path.join(transaction, 'ancien', dossier))


def basculer(racine, transaction, garde=lambda: None):
    """Met les dossiers préparés en place. Chaque pas peut être rejoué après une coupure."""
    for dossier in C.DOSSIERS:
        garde()
        actuel, nouveau, ancien = chemins_du_dossier(racine, transaction, dossier)
        if os.path.isdir(nouveau):
            if os.path.lexists(actuel):
                if os.path.lexists(ancien):
                    # L'ancien est déjà de côté : `actuel` a été recréé entre-temps (Kodi,
                    # réglages par défaut). Le nouveau contenu, complet, le remplace.
                    shutil.rmtree(actuel)
                else:
                    os.makedirs(os.path.dirname(ancien), exist_ok=True)
                    os.replace(actuel, ancien)
            os.replace(nouveau, actuel)
        elif not os.path.lexists(actuel) and os.path.isdir(ancien):
            os.replace(ancien, actuel)   # ne devrait pas arriver : on ne laisse jamais un dossier manquer
    forcer_ecriture(racine)


def annuler(racine, transaction):
    """Échec pendant la bascule : remet les dossiers d'avant. L'étape « annulation » est
    notée d'abord : une annulation interrompue est terminée à la reprise (on ne réinstalle
    pas ce qui vient d'échouer). Chaque pas peut être rejoué ; le nouveau contenu retourne
    dans `nouveau`."""
    noter_etape(transaction, 'annulation')
    for dossier in C.DOSSIERS:
        actuel, nouveau, ancien = chemins_du_dossier(racine, transaction, dossier)
        if os.path.lexists(nouveau):
            if os.path.lexists(actuel) and os.path.lexists(ancien):
                shutil.rmtree(actuel)   # recréé entre-temps
        elif os.path.lexists(actuel):
            os.replace(actuel, nouveau)   # le nouveau était en place : on le remet de côté
        if os.path.isdir(ancien):
            os.replace(ancien, actuel)
    noter_etape(transaction, 'annulee')


def jeter(transaction):
    """Efface un dossier de transaction terminé : renommé d'abord, pour qu'un effacement
    interrompu ne soit jamais pris pour une transaction à reprendre."""
    fin = transaction + '.fin'
    shutil.rmtree(fin, ignore_errors=True)
    if os.path.isdir(transaction):
        os.replace(transaction, fin)
    shutil.rmtree(fin, ignore_errors=True)


def reprendre(racine):
    """Termine ou annule une application interrompue dans ce profil (coupure, arrêt de
    Kodi). Renvoie 'terminee', 'annulee', 'abandonnee' ou None (rien en attente). À n'appeler que
    lorsque l'habillage n'est pas chargé dans ce profil. Lève OSError en cas d'échec :
    la transaction reste alors intacte pour une nouvelle tentative."""
    transaction = dossier_transaction(racine)
    resultat = None
    if os.path.isdir(transaction):
        etape = lire_etape(transaction)
        if etape == 'bascule':
            basculer(racine, transaction)
            noter_etape(transaction, 'terminee')
            resultat = 'terminee'
        elif etape == 'annulation':
            annuler(racine, transaction)
            resultat = 'annulee'
        elif etape == 'terminee':
            resultat = 'terminee'
        else:
            resultat = 'abandonnee'
        kodi.log('application interrompue dans %s : %s' % (racine, resultat))
    jeter(transaction)
    return resultat


def remplacer_dossiers(racine, preparer, attendu):
    with verrou.verrou(racine) as garde:
        _remplacer_dossiers(racine, preparer, attendu, garde)


def _remplacer_dossiers(racine, preparer, attendu, garde=lambda: None):
    """Remplace les dossiers C.DOSSIERS de `racine` sans jamais les laisser à moitié écrits.
    preparer(dossier) écrit le nouveau contenu dans `dossier` (un sous-dossier par entrée
    de C.DOSSIERS, déjà créé). attendu : {chemin relatif : taille} de ce qui doit en sortir.
    Lève PackNonApplique si les réglages n'ont pas été remplacés."""
    transaction = dossier_transaction(racine)
    try:
        reprendre(racine)
    except OSError as erreur:
        kodi.log('reprise impossible dans %s : %r' % (racine, erreur))
        raise PackNonApplique("Une installation précédente n'a pas pu être terminée (%s).[CR]"
                              "Rien de plus n'a été modifié." % cause(erreur))
    try:
        verifier_place(racine, sum(attendu.values()) + 4096 * len(attendu))
        os.makedirs(transaction)
        noter_etape(transaction, 'preparation')
        nouveau = os.path.join(transaction, 'nouveau')
        for dossier in C.DOSSIERS:
            os.makedirs(os.path.join(nouveau, dossier))
        preparer(nouveau)
        if inventaire(nouveau) != attendu:
            raise OSError('contenu préparé incomplet')
        # Les renommages ne déplacent rien que si tout est sur le même stockage.
        if os.stat(nouveau).st_dev != os.stat(racine).st_dev:
            raise OSError(errno.EXDEV, os.strerror(errno.EXDEV))
        garde()   # perdu : on laisse la préparation à celui qui a repris (sa reprise la jettera)
        noter_etape(transaction, 'bascule')
    except (OSError, zipfile.BadZipFile, zlib.error) as erreur:
        kodi.log('préparation abandonnée dans %s : %r' % (racine, erreur))
        try:
            jeter(transaction)
        except OSError:
            pass   # rien n'a été basculé : la prochaine reprise jettera la préparation
        raise PackNonApplique("Les nouveaux réglages n'ont pas pu être préparés (%s).[CR]"
                              "Tes réglages actuels n'ont pas été modifiés." % cause(erreur))
    try:
        basculer(racine, transaction, garde)
    except OSError as erreur:
        kodi.log('bascule interrompue dans %s : %r' % (racine, erreur))
        garde()
        try:
            annuler(racine, transaction)
            jeter(transaction)
        except OSError as autre:
            kodi.log('annulation impossible : %r' % autre)
            if lire_etape(transaction) == 'annulation':
                raise PackNonApplique("Les nouveaux réglages n'ont pas pu être mis en place (%s).[CR]"
                                      "Tes réglages précédents seront remis au prochain lancement de DaRk-PrOphEt."
                                      % cause(erreur))
            raise PackNonApplique("La mise en place des réglages a été interrompue (%s).[CR]"
                                  "Elle sera terminée au prochain lancement de DaRk-PrOphEt." % cause(erreur))
        raise PackNonApplique("Les nouveaux réglages n'ont pas pu être mis en place (%s).[CR]"
                              "Tes réglages précédents ont été remis." % cause(erreur))
    try:
        noter_etape(transaction, 'terminee')
        jeter(transaction)
    except OSError as erreur:
        kodi.log('transaction gardée, effacée au prochain lancement : %r' % erreur)

