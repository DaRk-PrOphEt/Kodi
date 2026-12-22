# -*- coding: utf-8 -*-
"""Rafraîchissement des rangées de reprise et de favoris (service) : Standard et Full de la 2.0.0 seulement, tant que
le passage à la version unique (sans rangée dynamique) n'est pas fait.

L'habillage ne charge les rangées qu'à l'ouverture d'une page : sans aide, un favori ajouté ou un épisode vu
n'apparaît qu'au redémarrage de Kodi. Règles (le lot 1 a mesuré 3 à 4 appels alkoFlix inutiles au démarrage
avec l'ancienne boucle, qui rechargeait TOUTES les rangées dès qu'une date de fichier changeait) :
- seul un changement de CONTENU compte (empreinte des favoris et lectures, lue en lecture seule) ; une date de
  fichier qui bouge ne fait que provoquer une relecture ;
- rien pendant la période de démarrage ; à sa fin, un seul rafraîchissement si le contenu a changé entre-temps ;
- changements rapprochés regroupés (attente de calme), rien pendant une lecture ;
- au plus un rafraîchissement par INTERVALLE_MIN, au plus MAX_PAR_FENETRE par FENETRE (anti-boucle) ;
- rafraîchissement ciblé : seule la propriété PROPRIETE change ; seules les rangées dont l'adresse la contient
  (&reload=$INFO[Window(Home).Property(DarkProphet.Listes)]) sont rechargées."""
import hashlib
import json
import os
import sqlite3
import time
from urllib.request import pathname2url

from dp import constantes as C
from dp import formules
from dp import kodi

PROPRIETE = 'DarkProphet.Listes'
PAS = 5
DEMARRAGE = 90
CALME = 5
INTERVALLE_MIN = 30
FENETRE = 600
MAX_PAR_FENETRE = 6

ALKO = os.path.join(C.ADDON_DATA, C.ALKOFLIX)
FAVORIS = os.path.join(ALKO, 'favourites.db')
LECTURES = os.path.join(ALKO, 'watched.db')
FAVORIS_CATCHUP = os.path.join(C.ADDON_DATA, C.CATCHUP, 'favourites.json')
# Base en mode WAL : l'écriture va d'abord dans le fichier -wal, la date du .db ne bouge qu'à la recopie.
TEMOINS = (FAVORIS, FAVORIS + '-wal', LECTURES, LECTURES + '-wal', FAVORIS_CATCHUP)
REQUETES = ((FAVORIS, 'SELECT db_type, tmdb_id FROM favourites ORDER BY 1, 2'),
            (LECTURES, 'SELECT db_type, media_id, season, episode FROM watched_status ORDER BY 1, 2, 3, 4'),
            (LECTURES, 'SELECT db_type, media_id, season, episode, resume_point FROM progress ORDER BY 1, 2, 3, 4'))


def dates(temoins=TEMOINS):
    resultat = []
    for fichier in temoins:
        try:
            infos = os.stat(fichier)
            resultat.append((infos.st_mtime_ns, infos.st_size))
        except OSError:
            resultat.append(None)
    return resultat


def empreinte():
    """Empreinte du contenu utile ; None si une base est illisible pour l'instant (écriture en cours) : on ne
    conclut rien. Lecture seule, délai court, connexion refermée aussitôt pour ne jamais gêner alkoFlix."""
    somme = hashlib.sha256()
    for base, requete in REQUETES:
        if not os.path.isfile(base):
            somme.update(b'absente')
            continue
        connexion = None
        try:
            connexion = sqlite3.connect('file:%s?mode=ro' % pathname2url(base), uri=True, timeout=0.5)
            for ligne in connexion.execute(requete):
                somme.update(json.dumps(ligne, default=str).encode('utf-8'))
        except sqlite3.OperationalError as erreur:
            if 'no such table' not in str(erreur):
                kodi.debug('listes : %s illisible pour l\'instant (%s)' % (os.path.basename(base), erreur))
                return None
            somme.update(b'table absente')   # alkoFlix ne la crée qu'au premier usage : contenu vide
        except sqlite3.Error as erreur:
            kodi.debug('listes : %s illisible pour l\'instant (%s)' % (os.path.basename(base), erreur))
            return None
        finally:
            if connexion is not None:
                connexion.close()
        somme.update(b'|')
    try:
        with open(FAVORIS_CATCHUP, 'rb') as source:
            somme.update(hashlib.sha256(source.read()).digest())
    except OSError:
        somme.update(b'absent')
    return somme.hexdigest()


def rafraichir():
    import xbmc
    xbmc.executebuiltin('SetProperty(%s,%d,home)' % (PROPRIETE, int(time.time() * 1000)))


class Surveillance(object):
    """Décide quand rafraîchir. etape() est appelée toutes les PAS secondes par le service ; tout ce qui touche à
    Kodi ou au disque est fourni de l'extérieur (tests)."""

    def __init__(self, lire_dates=dates, lire_empreinte=empreinte, action=rafraichir, horloge=time.monotonic,
                 en_lecture=lambda: False, journal=kodi.log):
        self.lire_dates, self.lire_empreinte, self.action = lire_dates, lire_empreinte, action
        self.horloge, self.en_lecture, self.journal = horloge, en_lecture, journal
        self.debut = horloge()
        self.vues = lire_dates()
        self.reference = lire_empreinte()
        self.signal = None              # instant du dernier changement de date, ou None
        self.demarrage_fini = False
        self.en_attente = False         # contenu changé, rafraîchissement retardé par l'anti-boucle
        self.faits = []                 # instants des rafraîchissements de la FENETRE en cours
        self.pause_annoncee = False
        self.rafraichissements = 0

    def autorise(self, maintenant):
        self.faits = [t for t in self.faits if maintenant - t < FENETRE]
        if self.faits and maintenant - self.faits[-1] < INTERVALLE_MIN:
            return False
        if len(self.faits) >= MAX_PAR_FENETRE:
            if not self.pause_annoncee:
                self.journal('listes : %d rafraîchissements en %d s, pause jusqu\'à la fin de la fenêtre' % (len(self.faits), FENETRE))
                self.pause_annoncee = True
            return False
        self.pause_annoncee = False
        return True

    def etape(self):
        maintenant = self.horloge()
        if self.en_lecture():
            return   # pendant un film, alkoFlix note l'avancement sans arrêt : on attend la fin
        vues = self.lire_dates()
        if vues != self.vues:
            self.vues, self.signal = vues, maintenant
        if not self.demarrage_fini:
            if maintenant - self.debut < DEMARRAGE:
                return
            self.demarrage_fini = True
            if self.signal is not None:
                self.signal = maintenant - CALME   # relecture immédiate : un favori ajouté au démarrage n'est pas perdu
        if self.signal is not None and maintenant - self.signal >= CALME:
            nouvelle = self.lire_empreinte()
            if nouvelle is None:
                return   # illisible pour l'instant (écriture en cours) : le signal reste, on relit à l'étape suivante
            self.signal = None
            if nouvelle == self.reference:
                return   # dates changées sans changement de contenu
            self.reference, self.en_attente = nouvelle, True
        if self.en_attente and self.autorise(maintenant):
            self.en_attente = False
            self.faits.append(maintenant)
            self.rafraichissements += 1
            self.action()
            self.journal('listes : favoris ou lectures modifiés, rangées concernées rechargées')


ATTENTE_FORMULE = 30


def surveiller(lire_formule):
    """Boucle du service. L'installation notée est relue toutes les ATTENTE_FORMULE s : passage d'une Standard ou d'une
    Full de la 2.0.0 à la version unique sans redémarrer Kodi (la surveillance s'arrête alors). Rien n'est surveillé ni
    rafraîchi sans rangées dynamiques (version unique, Allégée). Aucune question à l'interface ici (getCondVisibility…)."""
    import xbmc
    moniteur, lecteur = xbmc.Monitor(), xbmc.Player()
    surveillance, tours = None, 0
    while True:
        # Sans surveillance, chaque tour dure ATTENTE_FORMULE ; avec, PAS : relecture toutes les ATTENTE_FORMULE s.
        if surveillance is None or tours % (ATTENTE_FORMULE // PAS) == 0:
            formule = lire_formule()
            if formule == formules.UNIQUE:
                return
            actif = formule is not None and formule.rangees_dynamiques
            if actif and surveillance is None:
                surveillance = Surveillance(en_lecture=lecteur.isPlaying)
            elif not actif and surveillance is not None:
                kodi.log('listes : formule sans rangées dynamiques, surveillance arrêtée')
                surveillance = None
        if surveillance is not None:
            surveillance.etape()
        tours += 1
        if moniteur.waitForAbort(PAS if surveillance is not None else ATTENTE_FORMULE):
            return
