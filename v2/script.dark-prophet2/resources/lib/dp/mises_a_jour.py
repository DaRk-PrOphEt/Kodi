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
import time
import zipfile
from http.client import HTTPException
from io import BytesIO
from urllib.error import HTTPError, URLError

from dp import archives
from dp import constantes as C
from dp import kodi
from dp import signature
from dp import verification as V

CONFIANCE = os.path.join(C.NOS_DONNEES, 'confiance.json')
FORMULES = ('allegee', 'standard', 'full')
VERSION = re.compile(r'^\d{1,4}\.\d{1,4}\.\d{1,4}$')
SHA256 = re.compile(r'^[0-9a-f]{64}$')
DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
# Des métadonnées valent au plus ce temps : au-delà, plus d'installation depuis elles (Kodi reste utilisable).
VALIDITE_MAX = 400
SAUT_MAX = 1000   # écart maximal entre deux numéros de publication acceptés
OUVERTURE_MAX = 6   # secondes d'attente au plus à l'ouverture de l'assistant
# Une version bloquée l'est au plus ce temps : une dépendance ne peut jamais bloquer indéfiniment.
BLOCAGE_MAX = 120
DELAI_RESEAU = 10
REPORT = 30      # minutes : la vérification en arrière-plan attend la fin d'une lecture ou d'une opération
REPORTS_MAX = 4


class Refus(Exception):
    """Mise à jour refusée avant toute modification ; le message s'adresse à l'utilisateur."""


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
        raise Refus('Mise à jour refusée : %s.' % erreur)
    valider(contenu)
    empreinte = hashlib.sha256(charge).hexdigest()
    plancher = max(etat['numero'], C.NUMERO_MIN)
    if contenu['numero'] < plancher:
        raise Refus('Mise à jour refusée : publication plus ancienne que celle déjà acceptée (%d < %d).'
                    % (contenu['numero'], plancher))
    if contenu['numero'] > plancher + SAUT_MAX:
        # Une clé volée ne peut pas pousser les appareils hors d'atteinte des publications suivantes.
        raise Refus('Mise à jour refusée : numéro de publication invraisemblable (%d après %d).' % (contenu['numero'], plancher))
    if contenu['numero'] == etat['numero'] and etat.get('empreinte') and empreinte != etat['empreinte']:
        raise Refus('Mise à jour refusée : contenu différent pour une publication déjà acceptée (n° %d).' % contenu['numero'])
    if (aujourdhui or aujourd_hui()) > date(contenu['expire']):
        raise Refus("Les informations de mise à jour publiées sont trop anciennes (valables jusqu'au %s). Vérifie la "
                    "date de l'appareil ; sinon attends une nouvelle publication. Kodi reste utilisable." % contenu['expire'])
    # Seule la clé de secours peut révoquer, et seulement une clé principale : une clé principale volée ne peut
    # pas écarter celle qui sert à la remplacer.
    if 'secours' in signature.roles(valides, cles):
        # Retenue par sa clé publique : une clé neuve qui reprendrait le même nom n'est pas touchée.
        revoquees |= {cles[r][1].lower() for r in contenu.get('cles_revoquees', []) if r in cles and cles[r][0] == 'principale'}
    try:
        V.ecrire_json(CONFIANCE, {'numero': contenu['numero'], 'empreinte': empreinte, 'revoquees': sorted(revoquees),
                                  'contenu': contenu})
    except OSError as erreur:
        # Sans numéro retenu, pas de protection contre un retour arrière ultérieur : on n'installe pas.
        kodi.log('confiance.json : %r' % erreur)
        raise Refus("Impossible d'enregistrer les informations de mise à jour (stockage plein ?). Libère de la place "
                    "puis relance.")
    return contenu


def telecharger_metadonnees(delai=DELAI_RESEAU, cles=None):
    """Télécharge et accepte les métadonnées ; lève Refus (réseau compris)."""
    try:
        fichier = archives.telecharger(C.PACKS_URL + C.METADONNEES, signature.FICHIER_MAX, delai)
    except HTTPError as erreur:
        raise Refus('Informations de mise à jour indisponibles (erreur %s).' % erreur.code)
    except (URLError, OSError, HTTPException) as erreur:
        kodi.log('métadonnées : %r' % erreur)
        raise Refus('Téléchargement impossible. Vérifie la connexion puis relance.')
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


def choisir_pack(contenu, formule, version_script):
    """Entrée du pack de `formule` ; lève Refus s'il demande un script plus récent ou si une dépendance est bloquée."""
    pack = contenu['packs'].get(formule)
    if pack is None:
        raise Refus("Aucune interface n'est publiée pour cette formule.")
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
        raise Refus("L'interface n'a pas pu être téléchargée (erreur %s)." % erreur.code)
    except (URLError, OSError, HTTPException) as erreur:
        kodi.log('pack %s : %r' % (pack['fichier'], erreur))
        raise Refus("Téléchargement de l'interface interrompu. Relance plus tard.")
    if donnees is None or len(donnees) != pack['taille'] or hashlib.sha256(donnees).hexdigest() != pack['sha256']:
        kodi.log('pack %s : taille ou empreinte différente de celles publiées' % pack['fichier'])
        raise Refus("L'interface téléchargée ne correspond pas à celle publiée (fichier incomplet ou modifié).")
    try:
        return zipfile.ZipFile(BytesIO(donnees))
    except zipfile.BadZipFile:
        raise Refus("L'interface téléchargée est illisible.")


def obtenir_pack(formule, version_script):
    """Métadonnées signées puis pack vérifié : (archive, entrée du pack, contenu signé). Lève Refus ; rien n'est
    écrit ailleurs que dans confiance.json (numéro accepté)."""
    contenu = telecharger_metadonnees()
    pack = choisir_pack(contenu, formule, version_script)
    archive = telecharger_pack(pack)
    try:
        raison = archives.verifier_pack(archive, formule, version_script, pack['version'])
    except zipfile.BadZipFile as erreur:
        raison = str(erreur)
    if raison:
        kodi.log('pack %s refusé : %s' % (pack['fichier'], raison))
        raise Refus("La configuration téléchargée est inutilisable (%s)." % raison)
    kodi.log('pack %s accepté (n° %d, sha256 %s)' % (pack['fichier'], contenu['numero'], pack['sha256'][:16]))
    return archive, pack, contenu


def disponible(formule):
    """Sans réseau : version d'interface plus récente que celle en place, d'après les dernières métadonnées
    acceptées. (version, script_min) ou None."""
    contenu = lire_confiance().get('contenu')
    if not isinstance(contenu, dict) or formule is None:
        return None
    pack = (contenu.get('packs') or {}).get(formule.cle)
    if not isinstance(pack, dict) or version(pack.get('version')) is None:
        return None
    installee = version_installee()
    if installee is not None and version(pack['version']) <= installee:
        return None
    return pack['version'], pack.get('script_min')


# ---------------------------------------------------------------- vérification en arrière-plan

def occupe():
    """Lecture en cours, assistant ouvert, opération ou transaction en cours : on ne dérange pas."""
    import xbmc
    from dp import transactions
    return (xbmc.Player().isPlaying() or xbmc.getCondVisibility('Window.IsActive(fullscreenvideo)')
            or xbmc.getInfoLabel('Window(Home).Property(DarkProphet.Assistant)') == '1'
            or os.path.exists(os.path.join(C.ADDON_DATA, C.ID, 'verrou'))
            or transactions.transaction_en_attente(C.ADDON_DATA))


def verifier_a_l_ouverture(formule, version_script, limite=OUVERTURE_MAX):
    """Même vérification, dans un fil : l'assistant n'attend jamais plus de `limite` secondes au total (la
    recherche du nom du serveur n'est pas couverte par le délai réseau), avec l'indicateur d'attente de Kodi."""
    if formule is None:
        return
    import threading
    import xbmc
    fil = threading.Thread(target=_verifier_a_l_ouverture, args=(formule, version_script), daemon=True)
    xbmc.executebuiltin('ActivateWindow(busydialognocancel)')
    try:
        fil.start()
        fil.join(limite)
    finally:
        xbmc.executebuiltin('Dialog.Close(busydialognocancel)')
    if fil.is_alive():
        kodi.log('vérification à l\'ouverture : plus de %d s, le menu s\'affiche sans attendre' % limite)


def _verifier_a_l_ouverture(formule, version_script):
    """Assistant : une requête courte (5 s au plus) pour proposer la nouvelle interface dans le menu. Une panne
    réseau ne fait que passer cette étape."""
    if formule is None:
        return
    etat = V.lire_verification()
    etat.update(tentative=int(time.time()), version_script=version_script)
    try:
        telecharger_metadonnees(delai=5)
        etat['reussie'] = etat['tentative']
    except Refus as erreur:
        kodi.log('vérification des mises à jour : %s' % erreur)
    try:
        V.ecrire_json(V.VERIFICATION, etat)
    except OSError as erreur:
        kodi.log('vérification des mises à jour : %r' % erreur)


def noter(etat):
    """verification.json ; un stockage plein ne doit pas faire échouer le script lancé par l'alarme."""
    try:
        V.ecrire_json(V.VERIFICATION, etat)
        return True
    except OSError as erreur:
        kodi.log('vérification des mises à jour : %r' % erreur)
        return False


def verifier_en_arriere_plan(reports, version_script, formule):
    """Lancée par l'alarme. Reportée (30 min, 4 fois au plus) pendant une lecture ou une opération. Une seule
    requête, délai de 10 s ; prévient une seule fois par version, sans rien télécharger d'autre."""
    import xbmc
    if occupe():
        if reports < REPORTS_MAX:
            xbmc.executebuiltin('AlarmClock(%s,RunScript(%s,maj_auto,%d),%d,silent)' % (V.ALARME, C.ID, reports + 1, REPORT))
        return
    etat = V.lire_verification()
    etat.update(tentative=int(time.time()), version_script=version_script)
    if not noter(etat):
        return   # tentative non mémorisée : pas de requête, sinon elle se répéterait à chaque démarrage
    try:
        telecharger_metadonnees()
    except Refus as erreur:
        kodi.log('vérification des mises à jour : %s' % erreur)
        return
    etat['reussie'] = int(time.time())
    noter(etat)
    trouvee = disponible(formule)
    if trouvee is None:
        return
    nouvelle, script_min = trouvee
    attente = (archives.version(version_script) or ()) < version(script_min)
    cle = '%s-%s-%s' % (formule.cle, nouvelle, 'attente' if attente else 'prete')
    if etat.get('prevenu') == cle:
        return
    if attente:
        message = "Nouvelle interface %s : Kodi doit d'abord mettre DaRk-PrOphEt à jour" % nouvelle
    else:
        message = "Nouvelle interface %s disponible : ouvre DaRk-PrOphEt pour l'installer" % nouvelle
    import xbmcgui
    xbmcgui.Dialog().notification(C.TITRE, message, 'special://home/addons/%s/icon.png' % C.ID, 8000, False)
    etat['prevenu'] = cle
    noter(etat)
