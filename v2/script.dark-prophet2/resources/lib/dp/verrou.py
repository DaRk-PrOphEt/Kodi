# -*- coding: utf-8 -*-
"""Verrou par opération : un seul lancement à la fois touche aux réglages d'habillage (assistant, service,
deux assistants). Portable : /proc sous Linux et Android, battement ailleurs (Windows)."""
import contextlib
import json
import os
import random
import threading
import time

from dp import constantes as C
from dp import kodi
from dp import transactions

OCCUPE = ("Une autre opération de DaRk-PrOphEt est en cours sur ce profil.[CR]"
          "Attends qu'elle se termine, puis relance. Si ce message revient, redémarre Kodi. "
          "Rien n'a été modifié.")


# Le verrou d'un profil désigne son opération (identifiant) et le processus qui la mène (numéro et
# heure de départ, lus dans /proc). Il n'est repris que sur preuve que l'opération ne peut plus
# rien faire : appareil redémarré, ou ce processus précis disparu. Un processus encore là n'est
# jamais dépossédé, même figé (veille, stockage lent) : un délai ne prouve rien.
# Sans /proc (Windows, macOS…), seul reste le battement : réécrit toutes les BATTEMENT secondes
# par un fil à part, le verrou est jugé abandonné sans battement depuis ABANDON secondes.
BATTEMENT = 5


ABANDON = 120


# Verrou resté vide : son créateur est mort entre la création et l'écriture (un instant en temps normal).
ABANDON_VIDE = 30


def horloge_demarrage():
    """(identifiant du démarrage de l'appareil, secondes depuis ce démarrage) : insensible aux
    changements d'heure et comparable entre processus. Ailleurs que sous Linux/Android : ('', heure)."""
    try:
        with open('/proc/sys/kernel/random/boot_id') as source:
            demarrage = source.read().strip()
        return demarrage, time.clock_gettime(time.CLOCK_BOOTTIME)
    except (OSError, AttributeError, ValueError):
        return '', time.time()


def empreinte_processus(pid):
    """Heure de départ du processus `pid` (lue dans /proc) : avec son numéro, elle désigne ce
    processus précis, même si le numéro est réutilisé ensuite. '' s'il n'existe plus ; None si
    on ne peut pas le savoir (pas de /proc, accès refusé, format inattendu)."""
    try:
        with open('/proc/%d/stat' % int(pid)) as source:
            return source.read().rsplit(')', 1)[1].split()[19]
    except FileNotFoundError:
        return '' if os.path.isfile('/proc/self/stat') else None
    except (OSError, IndexError, ValueError, TypeError):
        return None


def candidats_vivants(fichier, sauf, avant_ns):
    """Nombre d'opérations en train de prendre ce verrou dont le processus existe encore : chacune
    dépose un fichier « candidat » portant son identité AVANT de créer le verrou ou une marque.
    Seuls comptent les candidats déposés au plus tard à `avant_ns` (date du fichier resté vide) :
    les suivants ne peuvent pas l'avoir créé. Les candidats d'un processus disparu, ou d'un autre
    démarrage de l'appareil, sont effacés."""
    dossier, nom = os.path.split(fichier)
    actuel = horloge_demarrage()[0]
    vivants = 0
    for entree in os.listdir(dossier):
        if not entree.startswith(nom + '.candidat.') or entree == '%s.candidat.%s' % (nom, sauf):
            continue
        chemin = os.path.join(dossier, entree)
        try:
            if os.stat(chemin).st_mtime_ns > avant_ns:
                continue
            with open(chemin) as source:
                candidat = json.load(source)
            processus, demarrage = candidat['processus'], candidat['demarrage']
        except (OSError, ValueError, KeyError, TypeError):
            continue   # en cours d'écriture : son auteur n'a pas encore créé de verrou
        present = empreinte_processus(candidat.get('pid'))
        if (demarrage and actuel and demarrage != actuel) or (present is not None and present != processus):
            try:
                os.remove(chemin)
            except OSError:
                pass
        else:
            vivants += 1
    return vivants


def etat_verrou(chemin, principal, sauf):
    """(abandonné ?, identité). Abandonné seulement sur preuve ; dans le doute, False. L'identité
    est l'identifiant de l'opération, ou « vide-<inode> » pour un verrou pas encore écrit.
    principal : le verrou dont dépendent les candidats ; sauf : notre propre identifiant.
    Lève OSError s'il a disparu ou est illisible."""
    with open(chemin) as source:
        contenu = source.read()
        infos = os.fstat(source.fileno())
    try:
        detenteur = json.loads(contenu)
        identifiant, demarrage, battement = detenteur['id'], detenteur['demarrage'], float(detenteur['battement'])
    except (ValueError, KeyError, TypeError):
        # Vide ou incomplet : son créateur a été arrêté entre la création et l'écriture. Abandonné
        # si aucun candidat n'est encore vivant ; sans /proc, si c'est vieux de ABANDON_VIDE.
        identite = 'vide-%d' % infos.st_ino
        if empreinte_processus(os.getpid()) is None:
            return time.time() - infos.st_mtime > ABANDON_VIDE, identite
        return candidats_vivants(principal, sauf, infos.st_mtime_ns) == 0, identite
    actuel, maintenant = horloge_demarrage()
    if demarrage and actuel and demarrage != actuel:
        return True, identifiant   # l'appareil a redémarré depuis
    processus = detenteur.get('processus')
    present = empreinte_processus(detenteur.get('pid')) if processus else None
    if present is not None:
        return present != processus, identifiant
    # Sans /proc : le battement décide.
    if demarrage != actuel:
        return False, identifiant  # horloges non comparables : prudence
    if demarrage and os.path.isdir('/proc/self') and not os.path.exists('/proc/%s' % detenteur.get('pid')):
        return True, identifiant
    return maintenant - battement > ABANDON, identifiant   # écart négatif (heure reculée) : on ne vole pas


def ecrire_verrou(fichier, contenu):
    provisoire = '%s.%s' % (fichier, contenu['id'])
    with open(provisoire, 'w') as sortie:
        json.dump(contenu, sortie)
    os.replace(provisoire, fichier)


def proprietaire_du_verrou(fichier):
    try:
        with open(fichier) as source:
            return json.load(source).get('id')
    except (OSError, ValueError, AttributeError):
        return None


def prendre_marque(fichier, identite, contenu):
    """Marque exclusive pour reprendre le verrou abandonné `identite`. Si le repreneur qui la
    tient a disparu, on passe à la suivante, dont le nom est le même pour tous : une seule
    opération l'obtient. Aucune marque n'est jamais retirée par un concurrent. Renvoie son
    chemin, ou None si un repreneur vivant est déjà dessus."""
    marque = '%s.reprise.%s' % (fichier, identite)
    for _ in range(5):
        try:
            fd = os.open(marque, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                abandonne, autre = etat_verrou(marque, fichier, contenu['id'])
            except OSError:
                return None   # retirée à l'instant : la reprise vient d'aboutir
            if not abandonne:
                return None
            marque = '%s.%s' % (marque, autre)
            continue
        with os.fdopen(fd, 'w') as sortie:
            json.dump(contenu, sortie)
        return marque
    return None


def reprendre_verrou(fichier, identite, contenu):
    """Remplace d'un coup le verrou abandonné `identite` par `contenu`, sous une marque exclusive
    (voir prendre_marque). Le verrou est relu sous la marque : s'il a changé entre-temps, on n'y
    touche pas. Il n'est jamais retiré ni déplacé : personne ne peut prendre sa place pendant la
    reprise. Les marques de ce verrou-là sont effacées ensuite. True si repris."""
    if not prendre_marque(fichier, identite, contenu):
        return False
    try:
        try:
            if etat_verrou(fichier, fichier, contenu['id']) != (True, identite):
                return False
        except OSError:
            return False
        ecrire_verrou(fichier, contenu)
        return True
    finally:
        dossier, nom = os.path.split(fichier)
        prefixe = '%s.reprise.%s' % (nom, identite)
        for entree in os.listdir(dossier):
            if entree == prefixe or entree.startswith(prefixe + '.'):
                try:
                    os.remove(os.path.join(dossier, entree))
                except OSError:
                    pass


PERDU = ("Une autre opération a repris la main sur ce profil.[CR]"
         "Celle-ci s'est arrêtée sans rien modifier de plus.")


@contextlib.contextmanager
def verrou(racine):
    """Un seul lancement à la fois touche aux réglages d'un profil (assistant, service,
    deux assistants). Le verrou porte un identifiant d'opération ; seule cette opération
    le retire. Un verrou abandonné (voir etat_verrou) est repris ; dans le doute,
    on refuse : lève PackNonApplique sans rien modifier. Fournit garde() : à appeler avant
    chaque étape qui modifie des fichiers ; lève PackNonApplique si le verrou a été perdu."""
    dossier = os.path.join(racine, C.ID)
    fichier = os.path.join(dossier, 'verrou')
    identifiant = '%032x' % random.SystemRandom().getrandbits(128)
    candidat = '%s.candidat.%s' % (fichier, identifiant)
    cree = False
    try:
        os.makedirs(dossier, exist_ok=True)
        demarrage, battement = horloge_demarrage()
        contenu = {'id': identifiant, 'pid': os.getpid(), 'processus': empreinte_processus(os.getpid()),
                   'demarrage': demarrage, 'battement': battement}
        with open(candidat, 'w') as sortie:   # avant le verrou : un verrou vide reste attribuable
            json.dump(contenu, sortie)
        for _ in range(3):
            try:
                fd = os.open(fichier, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    abandonne, ancien = etat_verrou(fichier, fichier, identifiant)
                except OSError:
                    continue   # retiré à l'instant (fin de l'autre opération) : on réessaie
                if not abandonne:
                    raise transactions.PackNonApplique(OCCUPE)
                if reprendre_verrou(fichier, ancien, contenu):
                    kodi.log('verrou abandonné repris dans %s' % racine)
                    cree = True
                    break
                continue
            cree = True
            os.close(fd)
            ecrire_verrou(fichier, contenu)
            break
        else:
            raise transactions.PackNonApplique(OCCUPE)
    except OSError as erreur:
        kodi.log('verrou impossible dans %s : %r' % (racine, erreur))
        restes = ['%s.%s' % (fichier, identifiant)]
        if cree and proprietaire_du_verrou(fichier) in (None, identifiant):
            restes.append(fichier)   # le nôtre, vide ou complet
        for reste in restes:
            try:
                os.remove(reste)
            except OSError:
                pass
        raise transactions.PackNonApplique("Les réglages de ce profil ne sont pas modifiables (%s).[CR]"
                              "Rien n'a été modifié." % transactions.cause(erreur))
    finally:
        try:
            os.remove(candidat)
        except OSError:
            pass
    try:
        candidats_vivants(fichier, identifiant, time.time_ns())   # efface ceux des opérations disparues
    except OSError:
        pass
    fin = threading.Event()

    def battre():
        while not fin.wait(BATTEMENT):
            if proprietaire_du_verrou(fichier) != identifiant:
                return   # verrou perdu (jugé abandonné) : ne pas écraser celui d'un autre
            try:
                ecrire_verrou(fichier, dict(contenu, battement=horloge_demarrage()[1]))
            except OSError as erreur:
                kodi.log('battement du verrou : %r' % erreur)

    def garde():
        if proprietaire_du_verrou(fichier) != identifiant:
            kodi.log('verrou perdu dans %s : arrêt sans rien modifier' % racine)
            raise transactions.PackNonApplique(PERDU)

    battant = threading.Thread(target=battre, daemon=True)
    battant.start()
    try:
        yield garde
    finally:
        fin.set()
        battant.join(BATTEMENT + 1)
        if proprietaire_du_verrou(fichier) == identifiant:
            try:
                os.remove(fichier)
            except OSError as erreur:
                kodi.log('verrou non retiré : %r' % erreur)
        else:
            kodi.log('verrou d\'une autre opération laissé en place dans %s' % racine)

