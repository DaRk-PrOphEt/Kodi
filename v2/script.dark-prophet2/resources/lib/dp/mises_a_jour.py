# -*- coding: utf-8 -*-
"""Mises à jour de l'interface : métadonnées signées, protection contre les retours arrière, téléchargement vérifié
du pack, vérification hebdomadaire en arrière-plan.

Ordre des contrôles, tous faits AVANT la moindre écriture dans l'interface :
  1. signature des métadonnées (clé connue, non révoquée) ;
  2. contenu signé bien formé, pas expiré ;
  3. numéro au moins égal au dernier accepté (et même contenu s'il est égal) ;
  4. pack prévu pour cette version du script, dépendances non bloquées ;
  5. archive téléchargée : taille et SHA-256 annoncés ;
  6. manifeste interne du pack (formule, version, empreinte de chaque fichier : dp/archives.py).

Le dernier numéro accepté est gardé dans addon_data (confiance.json, écrit de façon atomique). Une sauvegarde locale
se remet sans passer par ici : la restauration volontaire reste toujours possible.
Rien ici ne télécharge un pack de lui-même : la vérification en arrière-plan ne fait que prévenir."""
import datetime
import hashlib
import json
import os
import re
import socket
import time
import zipfile
from http.client import HTTPException
from io import BytesIO
from urllib.error import HTTPError, URLError

from dp import archives
from dp import constantes as C
from dp import formules
from dp import kodi
from dp import signature
from dp import verification as V

CONFIANCE = os.path.join(C.NOS_DONNEES, 'confiance.json')
# Clés de pack admises dans les métadonnées signées : celles de la 2.0.0 (qui rejette toute autre clé). La 2.0.1 publie
# l'interface unique sous la clé « full » (formules.CLE_PUBLIEE) et garde les entrées 2.0.0 pour les scripts 2.0.0.
FORMULES = ('allegee', 'standard', 'full')
VERSION = re.compile(r'^\d{1,4}\.\d{1,4}\.\d{1,4}$')
SHA256 = re.compile(r'^[0-9a-f]{64}$')
NOM_FOND = re.compile(r'^[a-z0-9][a-z0-9-]{0,60}\.jpg$')
DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
# Des métadonnées valent au plus ce temps : au-delà, plus d'installation depuis elles (Kodi reste utilisable).
VALIDITE_MAX = 400
SAUT_MAX = 1000   # écart maximal entre deux numéros de publication acceptés
OUVERTURE_INTERVALLE = 3600   # secondes : à l'ouverture de l'assistant, au plus une vérification par heure
# Une version bloquée l'est au plus ce temps : une dépendance ne peut jamais bloquer indéfiniment.
BLOCAGE_MAX = 120
DELAI_RESEAU = 10
REPORT = 30      # minutes : la vérification en arrière-plan attend la fin d'une lecture ou d'une opération
REPORTS_MAX = 4


class Refus(Exception):
    """Le message est destiné à l'utilisateur. Seul le code est retenu pour le diagnostic."""

    def __init__(self, message, code='refus'):
        super().__init__(message)
        self.code = code


def _erreur_reseau(erreur, message):
    cause = erreur.reason if isinstance(erreur, URLError) else erreur
    if isinstance(cause, socket.gaierror):
        return Refus("Nom du serveur introuvable. Vérifie la connexion et le DNS.", 'dns')
    if isinstance(cause, TimeoutError):
        return Refus("Le serveur n’a pas répondu à temps. Vérifie la connexion puis réessaie.", 'delai')
    return Refus(message, 'reseau')


# ---------------------------------------------------------------- contenu signé

def version(texte):
    return archives.version(texte) if isinstance(texte, str) and VERSION.match(texte) else None


def date(texte):
    if not isinstance(texte, str) or not DATE.match(texte):
        return None
    try:
        return datetime.date.fromisoformat(texte)
    except ValueError:
        return None


def aujourd_hui():
    return datetime.datetime.now(datetime.timezone.utc).date()


def valider(contenu):
    """Contrôle la forme du contenu signé ; lève Refus. Une signature valide ne dispense pas de ce contrôle : une
    erreur de l'éditeur ne doit pas casser un appareil."""
    numero = contenu.get('numero')
    if type(numero) is not int or numero < 1:
        raise Refus('numéro de publication invalide')
    emis, expire = date(contenu.get('emis')), date(contenu.get('expire'))
    if emis is None or expire is None or not emis <= expire or (expire - emis).days > VALIDITE_MAX:
        raise Refus('dates de publication invalides')
    script = contenu.get('script')
    if not isinstance(script, dict) or version(script.get('version')) is None:
        raise Refus('version du script publiée invalide')
    packs = contenu.get('packs')
    if not isinstance(packs, dict) or not packs or not set(packs) <= set(FORMULES):
        raise Refus('liste des packs invalide')
    for formule, pack in packs.items():
        if not isinstance(pack, dict) or version(pack.get('version')) is None or version(pack.get('script_min')) is None:
            raise Refus('pack %s : version invalide' % formule)
        if version(pack['script_min']) > version(script['version']):
            raise Refus('pack %s : demande un script qui n\'est pas publié' % formule)
        if pack.get('fichier') != 'af3-%s-%s.zip' % (formule, pack['version']):
            raise Refus('pack %s : nom de fichier inattendu' % formule)
        if not isinstance(pack.get('sha256'), str) or not SHA256.match(pack['sha256']):
            raise Refus('pack %s : empreinte invalide' % formule)
        if type(pack.get('taille')) is not int or not 0 < pack['taille'] <= C.PACK_MAX_TELECHARGE:
            raise Refus('pack %s : taille invalide' % formule)
    fonds = contenu.get('fonds', {})
    if not isinstance(fonds, dict) or not all(
            isinstance(nom, str) and NOM_FOND.match(nom) and isinstance(f, dict) and isinstance(f.get('sha256'), str)
            and SHA256.match(f['sha256']) and type(f.get('taille')) is int and 0 < f['taille'] <= C.IMAGE_MAX_TELECHARGE
            for nom, f in fonds.items()):
        raise Refus('liste des fonds invalide')
    bloques = contenu.get('bloques', [])
    if not isinstance(bloques, list) or not all(
            isinstance(b, dict) and isinstance(b.get('id'), str) and isinstance(b.get('versions'), list)
            and all(isinstance(v, str) for v in b['versions']) and date(b.get('jusqu_au')) is not None for b in bloques):
        raise Refus('liste des versions bloquées invalide')
    revoquees = contenu.get('cles_revoquees', [])
    if not isinstance(revoquees, list) or not all(isinstance(r, str) for r in revoquees):
        raise Refus('liste des clés révoquées invalide')


def lire_confiance():
    """État gardé sur l'appareil : dernier numéro accepté, empreinte de son contenu, clés révoquées, contenu."""
    try:
        with open(CONFIANCE, encoding='utf-8') as source:
            etat = json.load(source)
        if isinstance(etat, dict) and type(etat.get('numero')) is int:
            return etat
    except (OSError, ValueError):
        pass
    return {'numero': 0, 'empreinte': None, 'revoquees': [], 'contenu': None}


def accepter(fichier, cles=None, aujourdhui=None):
    """Vérifie le fichier de métadonnées téléchargé et, s'il est acceptable, retient son numéro. Renvoie le contenu
    signé. Lève Refus sans rien retenir sinon."""
    cles = C.CLES_PUBLIQUES if cles is None else cles
    etat = lire_confiance()
    revoquees = set(etat.get('revoquees') or ()) | {h.lower() for h in C.CLES_REVOQUEES}
    try:
        contenu, charge, valides = signature.ouvrir(fichier, cles, revoquees)
    except signature.Refus as erreur:
        raise Refus('Mise à jour refusée : %s.' % erreur, 'signature')
    valider(contenu)
    empreinte = hashlib.sha256(charge).hexdigest()
    plancher = max(etat['numero'], C.NUMERO_MIN)
    if etat['numero'] <= contenu['numero'] < C.NUMERO_MIN:
        # Publication d'avant ce script, encore servie par un cache de GitHub (quelques minutes après une publication).
        raise Refus("Les informations de mise à jour ne sont pas encore à jour sur le serveur. Réessaie dans quelques "
                    "minutes.", 'ancienne')
    if contenu['numero'] < plancher:
        raise Refus('Mise à jour refusée : publication plus ancienne que celle déjà acceptée (%d < %d).'
                    % (contenu['numero'], plancher))
    secours = 'secours' in signature.roles(valides, cles)
    if contenu['numero'] > plancher + SAUT_MAX and not secours:
        # Une clé principale volée ne pousse les appareils que de SAUT_MAX à la fois ; la clé de secours (hors ligne)
        # n'a pas cette limite : elle peut toujours repasser au-dessus, quel que soit le nombre de sauts subis.
        raise Refus('Mise à jour refusée : numéro de publication invraisemblable (%d après %d).' % (contenu['numero'], plancher))
    if contenu['numero'] == etat['numero'] and etat.get('empreinte') and empreinte != etat['empreinte']:
        raise Refus('Mise à jour refusée : contenu différent pour une publication déjà acceptée (n° %d).' % contenu['numero'])
    if (aujourdhui or aujourd_hui()) > date(contenu['expire']):
        raise Refus("Les informations de mise à jour publiées sont trop anciennes (valables jusqu'au %s). Vérifie la "
                    "date de l'appareil ; sinon attends une nouvelle publication. Kodi reste utilisable." % contenu['expire'], 'expiration')
    # Seule la clé de secours peut révoquer, et seulement une clé principale : une clé principale volée ne peut
    # pas écarter celle qui sert à la remplacer.
    if secours:
        # Retenue par sa clé publique : une clé neuve qui reprendrait le même nom n'est pas touchée.
        revoquees |= {cles[r][1].lower() for r in contenu.get('cles_revoquees', []) if r in cles and cles[r][0] == 'principale'}
    try:
        V.ecrire_json(CONFIANCE, {'numero': contenu['numero'], 'empreinte': empreinte, 'revoquees': sorted(revoquees),
                                  'contenu': contenu})
    except OSError as erreur:
        # Sans numéro retenu, pas de protection contre un retour arrière ultérieur : on n'installe pas.
        kodi.log('confiance.json : écriture impossible (%s)' % type(erreur).__name__)
        raise Refus("Impossible d'enregistrer les informations de mise à jour (stockage plein ?). Libère de la place "
                    "puis relance.", 'stockage')
    return contenu


def telecharger_metadonnees(delai=DELAI_RESEAU, cles=None):
    """Télécharge et accepte les métadonnées ; lève Refus (réseau compris)."""
    try:
        fichier = archives.telecharger(C.PACKS_URL + C.METADONNEES, signature.FICHIER_MAX, delai)
    except HTTPError as erreur:
        raise Refus('Informations de mise à jour indisponibles (erreur %s).' % erreur.code, 'http')
    except (URLError, OSError, HTTPException) as erreur:
        raise _erreur_reseau(erreur, 'Téléchargement impossible. Vérifie la connexion puis relance.') from None
    if fichier is None:
        raise Refus('Mise à jour refusée : fichier de métadonnées trop gros.')
    return accepter(fichier, cles)


# ---------------------------------------------------------------- pack

def version_installee():
    """Version du pack en place (marqueur posé par le pack lui-même), None si inconnue."""
    try:
        with open(C.MARQUEUR_PACK, encoding='utf-8') as source:
            return version(json.load(source).get('version_pack'))
    except (OSError, ValueError, AttributeError):
        return None


def bloquees(contenu, aujourdhui=None):
    """Dépendances installées dans une version signalée incompatible : [(nom, version, raison)]. Un blocage n'a
    d'effet que jusqu'à sa date de fin, et jamais plus de BLOCAGE_MAX jours après la publication."""
    jour, emis, trouvees = aujourdhui or aujourd_hui(), date(contenu['emis']), []
    for bloc in contenu.get('bloques', []):
        fin = min(date(bloc['jusqu_au']), emis + datetime.timedelta(days=BLOCAGE_MAX))
        if jour > fin or not kodi.installe(bloc['id']):
            continue
        installee = (kodi.rpc('Addons.GetAddonDetails', {'addonid': bloc['id'], 'properties': ['version']}) or {}).get('addon', {}).get('version')
        if installee in bloc['versions']:
            trouvees.append((C.NOMS.get(bloc['id'], bloc['id']), installee, bloc.get('raison', '')))
    return trouvees


def script_trop_ancien(script_min, version_script):
    return archives.version(version_script) is None or archives.version(version_script) < version(script_min)


def message_script(version_pack, script_min, version_script):
    return ("La nouvelle interface (%s) demande d'abord la mise à jour de DaRk-PrOphEt (%s minimum, tu as la %s).[CR]"
            "Kodi la fait de lui-même ; pour l'accélérer : Extensions > Mes extensions > Programmes > DaRk-PrOphEt > "
            "Mettre à jour. Relance ensuite DaRk-PrOphEt pour l'interface." % (version_pack, script_min, version_script))


def choisir_pack(contenu, version_script):
    """Entrée du pack de l'interface unique ; lève Refus s'il demande un script plus récent ou si une dépendance est
    bloquée."""
    pack = contenu['packs'].get(formules.CLE_PUBLIEE)
    if pack is None:
        raise Refus("Aucune interface n'est publiée.")
    if script_trop_ancien(pack['script_min'], version_script):
        raise Refus(message_script(pack['version'], pack['script_min'], version_script))
    probleme = bloquees(contenu)
    if probleme:
        nom, installee, raison = probleme[0]
        raise Refus("%s %s pose problème avec l'interface%s : la mise à jour attend sa correction."
                    % (nom, installee, (' (%s)' % raison) if raison else ''))
    return pack


def telecharger_pack(pack):
    """Archive du pack, vérifiée contre la taille et l'empreinte signées. Lève Refus."""
    try:
        donnees = archives.telecharger(C.PACKS_URL + pack['fichier'], pack['taille'])
    except HTTPError as erreur:
        raise Refus("L'interface n'a pas pu être téléchargée (erreur %s)." % erreur.code, 'http')
    except (URLError, OSError, HTTPException) as erreur:
        raise _erreur_reseau(erreur, "Téléchargement de l'interface interrompu. Relance plus tard.") from None
    if donnees is None or len(donnees) != pack['taille'] or hashlib.sha256(donnees).hexdigest() != pack['sha256']:
        kodi.log('pack %s : taille ou empreinte différente de celles publiées' % pack['fichier'])
        raise Refus("L'interface téléchargée ne correspond pas à celle publiée (fichier incomplet ou modifié).")
    try:
        return zipfile.ZipFile(BytesIO(donnees))
    except zipfile.BadZipFile:
        raise Refus("L'interface téléchargée est illisible.")


def obtenir_pack(version_script):
    """Métadonnées signées puis pack de l'interface unique vérifié : (archive, entrée du pack, contenu signé). Lève
    Refus ; rien n'est écrit ailleurs que dans confiance.json (numéro accepté)."""
    contenu = telecharger_metadonnees()
    pack = choisir_pack(contenu, version_script)
    archive = telecharger_pack(pack)
    try:
        raison = archives.verifier_pack(archive, formules.UNIQUE.cle, version_script, pack['version'])
    except zipfile.BadZipFile as erreur:
        raison = str(erreur)
    if raison:
        kodi.log('pack %s refusé : %s' % (pack['fichier'], raison))
        raise Refus("La configuration téléchargée est inutilisable (%s)." % raison)
    kodi.log('pack %s accepté (n° %d, sha256 %s)' % (pack['fichier'], contenu['numero'], pack['sha256'][:16]))
    return archive, pack, contenu


def fond_publie(fichier):
    """Entrée signée (taille, SHA-256) du fond `fichier` : métadonnées déjà acceptées, sinon relues (5 s au plus).
    None si le fond n'est pas publié ou si les métadonnées sont indisponibles."""
    contenu = lire_confiance().get('contenu')
    if not isinstance(contenu, dict) or fichier not in (contenu.get('fonds') or {}):
        try:
            contenu = telecharger_metadonnees(delai=5)
        except Refus as erreur:
            kodi.log('fond %s : %s' % (fichier, erreur))
            return None
    return (contenu.get('fonds') or {}).get(fichier)


def disponible(formule):
    """Sans réseau : version de l'interface unique plus récente que celle en place (pour une formule de la 2.0.0 :
    le passage à la version unique), d'après les dernières métadonnées acceptées, si elles sont au moins celles
    publiées avec ce script. (version, script_min) ou None."""
    contenu = lire_confiance().get('contenu')
    if not isinstance(contenu, dict) or formule is None or not isinstance(contenu.get('numero'), int) \
            or contenu['numero'] < C.NUMERO_MIN:
        return None
    pack = (contenu.get('packs') or {}).get(formules.CLE_PUBLIEE)
    if not isinstance(pack, dict) or version(pack.get('version')) is None:
        return None
    installee = version_installee()
    if installee is not None and version(pack['version']) <= installee:
        return None
    return pack['version'], pack.get('script_min')


# ---------------------------------------------------------------- vérification en arrière-plan

def occupe(assistant_compte=True):
    """Lecture en cours, assistant ouvert, opération ou transaction en cours : on ne dérange pas."""
    import xbmc
    from dp import transactions
    return (xbmc.Player().isPlaying() or xbmc.getCondVisibility('Window.IsActive(fullscreenvideo)')
            or (assistant_compte and xbmc.getInfoLabel('Window(Home).Property(DarkProphet.Assistant)') == '1')
            or os.path.exists(os.path.join(C.ADDON_DATA, C.ID, 'verrou'))
            or transactions.transaction_en_attente(C.ADDON_DATA))


def lancer_a_l_ouverture(formule):
    """Assistant : le menu s'affiche tout de suite, d'après les dernières métadonnées acceptées. La vérification
    réseau part dans un script séparé (Kodi le lance en parallèle) : rien n'attend, même hors ligne. Au plus une
    fois par heure ; une nouveauté trouvée est signalée par la notification habituelle."""
    if formule is None:
        return False
    if time.time() - V.lire_verification().get('tentative', 0) < OUVERTURE_INTERVALLE:
        return False
    import xbmc
    xbmc.executebuiltin('RunScript(%s,maj_ouverture)' % C.ID)
    return True


def noter(etat):
    """verification.json ; un stockage plein ne doit pas faire échouer le script lancé par l'alarme."""
    try:
        V.ecrire_json(V.VERIFICATION, etat)
        return True
    except OSError as erreur:
        kodi.log('verification.json : écriture impossible (%s)' % type(erreur).__name__)
        return False


def verifier_en_arriere_plan(reports, version_script, formule, ouverture=False):
    """Lancée par l'alarme (ou, `ouverture`, par l'assistant qui s'ouvre). Reportée (30 min, 4 fois au plus)
    pendant une lecture ou une opération. Une seule requête, délai de 10 s ; prévient une seule fois par version,
    sans rien télécharger d'autre. Kodi peut rester allumé des semaines : l'alarme se repose d'elle-même pour la
    vérification suivante (une semaine après une réussite, un jour après un échec)."""
    if occupe(assistant_compte=not ouverture):
        if not ouverture:
            if reports < REPORTS_MAX:
                V.alarme(REPORT, reports + 1)
            else:
                V.alarme(V.APRES_ECHEC // 60)
        return
    etat = V.lire_verification()
    etat.update(tentative=int(time.time()), version_script=version_script, resultat='attente')
    if not noter(etat):
        return   # tentative non mémorisée : pas de requête, sinon elle se répéterait à chaque démarrage
    try:
        telecharger_metadonnees()
    except Refus as erreur:
        etat['resultat'] = erreur.code
        noter(etat)
        kodi.log('vérification des mises à jour : %s' % erreur.code)
        if not ouverture:
            V.alarme(V.APRES_ECHEC // 60)
        return
    etat.update(reussie=int(time.time()), resultat='ok')
    noter(etat)
    if not ouverture:
        V.alarme(V.SEMAINE // 60)
    trouvee = disponible(formule)
    if trouvee is None:
        return
    nouvelle, script_min = trouvee
    attente = (archives.version(version_script) or ()) < version(script_min)
    migration = formules.a_migrer(formule)
    cle = '%s-%s-%s' % ('migration' if migration else formule.cle, nouvelle, 'attente' if attente else 'prete')
    if etat.get('prevenu') == cle:
        return
    if attente:
        message = "Nouvelle interface %s : Kodi doit d'abord mettre DaRk-PrOphEt à jour" % nouvelle
    elif migration:
        # Une seule fois : ensuite, l'entrée « Passer à la version unique » de l'assistant reste là.
        message = "Version unique %s disponible : ouvre DaRk-PrOphEt pour y passer quand tu veux" % nouvelle
    else:
        message = "Nouvelle interface %s disponible : ouvre DaRk-PrOphEt pour l'installer" % nouvelle
    import xbmcgui
    xbmcgui.Dialog().notification(C.TITRE, message, 'special://home/addons/%s/icon.png' % C.ID, 8000, False)
    etat['prevenu'] = cle
    noter(etat)
