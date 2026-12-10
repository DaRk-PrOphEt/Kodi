# -*- coding: utf-8 -*-
"""Saisie depuis un téléphone du même réseau local : identifiants des comptes Catch-up TV (adresses et mots de passe).
Lancée seulement à la demande (« Mes identifiants Catch-up TV »), jamais au démarrage.

Sécurité (voir v2/ETUDE-SAISIE-TELEPHONE.md) :
- serveur lancé seulement pendant la fenêtre de saisie, arrêté dès la saisie enregistrée, à la fermeture (Retour), à
  l'expiration (DUREE_MAX), après ESSAIS_MAX requêtes refusées ou à la première erreur ;
- adresse = jeton aléatoire de 128 bits, propre à la session ; une seule saisie acceptée ;
- écoute sur l'adresse du réseau local seulement (adresse privée exigée), aucun port ouvert sur la box ;
- requêtes bornées (CORPS_MAX), délai de lecture et durée par connexion, connexions simultanées bornées ;
- champs attendus seulement, valeurs contrôlées ; rien de la saisie ni des adresses n'est journalisé ni conservé.
- la saisie est chiffrée et signée dans le navigateur (resources/telephone.js, reprise telle quelle de la 2.0 lot 2)
  avec une clé de session placée dans le fragment de l'adresse du QR code (#…), que le navigateur n'envoie jamais :
  aucun mot de passe ne passe en clair sur le Wi-Fi.
Limite : la page elle-même est servie en HTTP et Kodi n'est pas authentifié. Le chiffrement protège de l'écoute du
réseau, PAS d'un appareil malveillant du même réseau qui modifierait la page servie : ce n'est pas l'équivalent de
HTTPS. À utiliser seulement sur un réseau de confiance (accepté par l'éditeur le 10/12/2026)."""
import base64
import hashlib
import hmac
import html
import ipaddress
import json
import os
import secrets
import struct
import threading
import unicodedata
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from dp import constantes as C
from dp import kodi

DUREE_MAX = 300
ESSAIS_MAX = 5
CORPS_MAX = 8 * 1024
TAILLE_CLAIRE = 4096       # saisie complétée à cette taille : la longueur des mots de passe ne se devine pas
DELAI_CONNEXION = 10
DUREE_CONNEXION = 30      # durée totale d'une connexion, quoi qu'elle envoie
CONNEXIONS_MAX = 4
CHAMP_MAX = 200
PORTS = range(8765, 8771)
JS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'telephone.js')
# Réseaux privés (RFC 1918) et adresses locales automatiques : jamais une adresse publique.
RESEAUX_LOCAUX = tuple(ipaddress.ip_network(r) for r in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16'))
AVERTISSEMENT = ("À utiliser seulement sur ton réseau Wi-Fi de confiance (maison) : la saisie est chiffrée par le "
                 "téléphone, mais la page n'est pas protégée comme un site HTTPS et Kodi n'est pas authentifié. Un "
                 "appareil malveillant du même réseau pourrait modifier la page.")


class Refus(Exception):
    pass


def b64(octets):
    return base64.urlsafe_b64encode(octets).decode('ascii').rstrip('=')


def deb64(texte):
    texte = str(texte).replace('+', '-').replace('/', '_')
    return base64.urlsafe_b64decode(texte + '=' * (-len(texte) % 4))


def deriver(cle):
    return (hmac.new(cle, b'dp2-chiffrement', hashlib.sha256).digest(),
            hmac.new(cle, b'dp2-signature', hashlib.sha256).digest())


def flux(cle_chiffrement, nonce, taille):
    blocs = (hashlib.sha256(cle_chiffrement + nonce + struct.pack('>I', i)).digest() for i in range((taille + 31) // 32))
    return b''.join(blocs)[:taille]


def adresse_locale(ip):
    try:
        adresse = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return adresse.version == 4 and any(adresse in reseau for reseau in RESEAUX_LOCAUX)


def lisible(valeur):
    """Mot de passe : tout caractère imprimable (crochets compris), aucun caractère de contrôle ou invisible."""
    return not any(unicodedata.category(c)[0] == 'C' or unicodedata.category(c) in ('Zl', 'Zp') for c in valeur)


def conforme(valeur):
    """Texte simple : ni caractère de contrôle ou invisible (catégories C*, séparateurs de ligne), ni balise de mise
    en forme de Kodi ([COLOR], [CR]…), qui s'afficherait ensuite dans les listes."""
    return not any(c in '[]' or unicodedata.category(c)[0] == 'C' or unicodedata.category(c) in ('Zl', 'Zp')
                   for c in valeur)


class Session(object):
    """Une session de saisie : jeton, clé de chiffrement, champs attendus, essais refusés, saisie unique."""

    def __init__(self, enregistrer, champs_attendus):
        self.jeton = secrets.token_urlsafe(16)
        self.cle = secrets.token_bytes(32)
        self.enregistrer = enregistrer
        self.attendus = frozenset(champs_attendus)
        self.refus = 0
        self.acceptee = False
        self.verrou = threading.Lock()
        self.fin = threading.Event()

    def refuser(self, raison):
        with self.verrou:
            self.refus += 1
            if self.refus >= ESSAIS_MAX:
                kodi.log('saisie par téléphone : %d requêtes refusées, serveur arrêté' % self.refus)
                self.fin.set()
        raise Refus(raison)

    def dechiffrer(self, corps):
        """Message chiffré et signé par la page -> texte clair. Lève Refus (et compte l'essai) au moindre défaut."""
        try:
            message = json.loads(corps)
            if message.get('v') != 1:
                raise ValueError('version')
            nonce, chiffre, signe = deb64(message['n']), deb64(message['c']), deb64(message['t'])
            if len(nonce) != 16 or len(chiffre) != TAILLE_CLAIRE or len(signe) != 32:
                raise ValueError('tailles')
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            self.refuser('message illisible')
        kc, ks = deriver(self.cle)
        attendu = hmac.new(ks, b'v1|' + self.jeton.encode('ascii') + b'|' + nonce + chiffre, hashlib.sha256).digest()
        if not hmac.compare_digest(attendu, signe):
            self.refuser('signature fausse')
        return bytes(a ^ b for a, b in zip(chiffre, flux(kc, nonce, TAILLE_CLAIRE)))

    def lire(self, corps):
        """Corps envoyé par la page -> {champ: valeur} contrôlé. Lève Refus (et compte l'essai) au moindre défaut."""
        clair = self.dechiffrer(corps)
        try:
            champs = json.loads(clair.decode('utf-8').rstrip(' '))
            if not isinstance(champs, dict):
                raise ValueError
        except (ValueError, RecursionError):
            self.refuser('saisie illisible')
        propres = {}
        for cle, valeur in champs.items():
            if cle not in self.attendus or not isinstance(valeur, str) or len(valeur) > CHAMP_MAX:
                self.refuser('saisie non conforme')
            if cle.endswith('.password'):
                if not lisible(valeur):
                    self.refuser('saisie non conforme')
                propres[cle] = valeur   # un mot de passe n'est jamais retouché (espaces compris)
            else:
                valeur = valeur.strip()
                if not conforme(valeur):
                    self.refuser('saisie non conforme')
                propres[cle] = valeur
        return propres

    def recevoir(self, corps):
        champs = self.lire(corps)
        with self.verrou:
            if self.acceptee or self.fin.is_set():   # déjà reçue, ou session close (Retour, expiration) entre-temps
                deja = True
            else:
                deja, self.acceptee = False, True
        if deja:
            self.refuser('saisie déjà reçue')
        try:
            message = self.enregistrer(champs)
        except Exception as erreur:   # écriture impossible… : la session s'arrête, comme à toute erreur
            kodi.log('saisie par téléphone : enregistrement impossible (%s)' % type(erreur).__name__)
            message = None
        # Arrêt dès la saisie traitée : le temps que la réponse parte, puis fin de session (fenêtre fermée).
        threading.Timer(1, self.fin.set).start()
        if message is None:
            return False, "L'enregistrement a échoué sur l'appareil Kodi. Recommence avec la télécommande."
        return True, message


PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="referrer" content="no-referrer">
<link rel="icon" href="data:,"><title>%(titre)s</title>
<style>body{font:17px/1.4 system-ui,sans-serif;margin:0;padding:20px;background:#14131c;color:#f0eef8}
h1{font-size:22px;margin:0 0 6px}p{color:#aaa6bd;margin:0 0 18px}fieldset{border:1px solid #33304a;border-radius:10px;margin:0 0 14px;padding:12px}
legend{font-weight:700;padding:0 6px}label{display:block;font-size:14px;color:#aaa6bd;margin-top:8px}
input{width:100%%;box-sizing:border-box;font:inherit;padding:10px;border-radius:8px;border:1px solid #4a4666;background:#1d1b29;color:inherit}
button{width:100%%;font:inherit;font-weight:700;padding:14px;border:0;border-radius:10px;background:#7b5cf0;color:#fff}
.avert{border:1px solid #6b5a1e;background:#2b2612;color:#e9dca8;border-radius:10px;padding:10px}
#etat{display:none;margin-bottom:18px}.ok{background:#17402a;color:#f0eef8;border-radius:10px;padding:14px}.non{background:#4a1d24;color:#f0eef8;border-radius:10px;padding:14px}</style></head><body>
<h1>%(titre)s</h1>%(corps)s</body></html>"""


def page(titre, corps):
    return (PAGE % {'titre': html.escape(titre), 'corps': corps}).encode('utf-8')


SCRIPT = """%(js)s
(function () {
  var etat = document.getElementById('etat'), f = document.getElementById('f');
  function dire(t, ok) { etat.textContent = t; etat.className = ok ? 'ok' : 'non'; etat.style.display = 'block'; }
  var cle = location.hash.slice(1);
  if (!cle || !window.crypto || !crypto.getRandomValues || !window.TextEncoder || !window.fetch) {
    dire('Adresse incomplète ou navigateur trop ancien : scanne de nouveau le code affiché par Kodi.', false); f.style.display = 'none'; return;
  }
  var bouton = f.querySelector('button');
  f.addEventListener('submit', function (e) {
    e.preventDefault();
    if (bouton.disabled) return;
    bouton.disabled = true;
    var champs = {}, entrees = f.querySelectorAll('input');
    for (var i = 0; i < entrees.length; i++) if (entrees[i].value) champs[entrees[i].name] = entrees[i].value;
    var nonce = new Uint8Array(16); crypto.getRandomValues(nonce);
    var message;
    try { message = DP.chiffrer(cle, %(jeton)s, JSON.stringify(champs), %(taille)d, nonce); }
    catch (x) { dire('Saisie trop longue.', false); bouton.disabled = false; return; }
    fetch(location.pathname, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(message)})
      .then(function (r) { return r.json(); })
      .then(function (r) { dire(r.message, r.ok); f.style.display = 'none'; })
      .catch(function () { dire("Kodi ne répond plus : la page de saisie est peut-être fermée.", false); });
  });
})();"""


def formulaire(session, titre, consigne, comptes):
    """comptes : [(libellé, préfixe, déjà renseigné ?)]. Aucun identifiant ni mot de passe n'est renvoyé au téléphone,
    seulement « déjà renseigné »."""
    champs = ''.join('<fieldset><legend>%s%s</legend><label>Adresse ou identifiant</label>'
                     '<input name="%s.login" maxlength="%d" autocapitalize="none" autocomplete="off" placeholder="%s">'
                     '<label>Mot de passe</label>'
                     '<input name="%s.password" type="password" maxlength="%d" autocomplete="new-password" placeholder="%s">'
                     '</fieldset>'
                     % (html.escape(nom), ' (déjà renseigné)' if renseigne else '', html.escape(cle), CHAMP_MAX,
                        'laisser vide pour ne rien changer' if renseigne else '', html.escape(cle), CHAMP_MAX,
                        'laisser vide pour ne rien changer' if renseigne else '')
                     for nom, cle, renseigne in comptes)
    with open(JS, encoding='utf-8') as source:
        script = SCRIPT % {'js': source.read(), 'jeton': json.dumps(session.jeton), 'taille': TAILLE_CLAIRE}
    return page(titre, '<p>%s</p><p class="avert">%s</p><div id="etat"></div><form id="f" autocomplete="off">%s'
                       '<button type="submit">Enregistrer</button></form><script>%s</script>'
                % (html.escape(consigne), html.escape(AVERTISSEMENT), champs, script))


def fabriquer_serveur(session, contenu_page, adresse_ecoute):
    """Serveur HTTP de la session, pas encore démarré. None si aucun port n'est libre."""
    places = threading.BoundedSemaphore(CONNEXIONS_MAX)
    # Demandes automatiques du navigateur (icônes) : jamais comptées comme essais.
    automatiques = ('favicon.ico', 'apple-touch-icon.png', 'apple-touch-icon-precomposed.png')

    class Page(BaseHTTPRequestHandler):
        timeout = DELAI_CONNEXION   # lecture bornée : une connexion muette est coupée
        server_version = 'DP'
        sys_version = ''

        def log_message(self, *arguments):
            pass   # rien de la saisie ni des adresses dans le journal

        def envoyer(self, code, corps, genre='text/html; charset=utf-8'):
            self.send_response(code)
            self.send_header('Content-Type', genre)
            self.send_header('Content-Length', str(len(corps)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                                     "connect-src 'self'; form-action 'none'; base-uri 'none'")
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(corps)

        def send_error(self, code, message=None, explain=None):
            self.close_connection = True
            self.envoyer(code, b'', 'text/plain')

        def setup(self):
            BaseHTTPRequestHandler.setup(self)
            # Une connexion qui envoie un octet de temps en temps ne garde pas sa place plus de DUREE_CONNEXION.
            self.minuteur = threading.Timer(DUREE_CONNEXION, self.couper)
            self.minuteur.daemon = True
            self.minuteur.start()

        def couper(self):
            try:
                self.connection.shutdown(2)
            except OSError:
                pass

        def finish(self):
            self.minuteur.cancel()
            try:
                BaseHTTPRequestHandler.finish(self)
            except OSError:
                pass

        def handle(self):
            """Une seule requête par connexion (pas de connexion gardée ouverte), et CONNEXIONS_MAX à la fois."""
            if not places.acquire(blocking=False):
                return
            try:
                self.close_connection = True
                self.handle_one_request()
            except OSError:
                pass   # connexion coupée par le téléphone : seule cette connexion s'arrête
            except Exception as erreur:   # imprévu : on arrête tout plutôt que de continuer dans un état douteux
                kodi.log('saisie par téléphone : erreur %s, serveur arrêté' % type(erreur).__name__)
                session.fin.set()
            finally:
                places.release()

        def autorise(self):
            chemin = self.path.split('?')[0].strip('/')
            if session.fin.is_set():
                self.send_error(410)
                return False
            if secrets.compare_digest(chemin.encode('utf-8', 'replace'), session.jeton.encode('ascii')):
                return True
            if chemin in automatiques:
                self.send_error(404)
                return False
            try:
                session.refuser('adresse inconnue')
            except Refus:
                pass
            self.send_error(404)
            return False

        def do_GET(self):
            if self.autorise():
                self.envoyer(200, contenu_page())

        def do_POST(self):
            if not self.autorise():
                return
            try:
                longueur = int(self.headers.get('Content-Length') or -1)
            except ValueError:
                longueur = -1
            if not 0 < longueur <= CORPS_MAX or (self.headers.get('Content-Type') or '').split(';')[0].strip() \
                    != 'application/json':
                try:
                    session.refuser('requête non conforme')
                except Refus:
                    pass
                self.send_error(400)
                return
            try:
                reussi, message = session.recevoir(self.rfile.read(longueur))
            except Refus as raison:
                reussi, message = False, 'Saisie refusée (%s). Scanne de nouveau le code affiché par Kodi.' % raison
            self.envoyer(200, json.dumps({'ok': reussi, 'message': message}).encode('utf-8'), 'application/json')

        def do_HEAD(self):
            self.send_error(405)

        do_PUT = do_DELETE = do_OPTIONS = do_PATCH = do_HEAD

    for port in PORTS:
        try:
            serveur = ThreadingHTTPServer((adresse_ecoute, port), Page)
            serveur.daemon_threads = True
            return serveur
        except OSError:
            continue
    return None


def png(lignes):
    """Image PNG en niveaux de gris à partir de lignes d'octets (0 = noir, 255 = blanc)."""
    def bloc(genre, contenu):
        return struct.pack('>I', len(contenu)) + genre + contenu + struct.pack('>I', zlib.crc32(genre + contenu) & 0xffffffff)
    brut = b''.join(b'\x00' + bytes(ligne) for ligne in lignes)
    return (b'\x89PNG\r\n\x1a\n' + bloc(b'IHDR', struct.pack('>IIBBBBB', len(lignes[0]), len(lignes), 8, 0, 0, 0, 0))
            + bloc(b'IDAT', zlib.compress(brut, 9)) + bloc(b'IEND', b''))


def grille_qr(texte):
    """Matrice du QR code (listes de 0/1) par script.module.pyqrcode (pur Python), None s'il manque."""
    try:
        import pyqrcode
        return pyqrcode.create(texte, error='M').code
    except Exception as erreur:   # module absent ou incomplet : on affichera l'adresse seule
        kodi.log('QR code : %s' % type(erreur).__name__)
        return None


def image_qr(texte, fichier, marge=4, pas=8):
    """Écrit le QR code de `texte` (avec sa marge blanche). Renvoie False si le module de QR codes manque."""
    grille = grille_qr(texte)
    if not grille:
        return False
    cote = len(grille) + 2 * marge
    blanc = [0] * cote
    lignes = []
    for rangee in [blanc] * marge + [[0] * marge + list(r) + [0] * marge for r in grille] + [blanc] * marge:
        ligne = b''.join((b'\x00' if case else b'\xff') * pas for case in rangee)
        lignes.extend([ligne] * pas)
    with open(fichier, 'wb') as sortie:
        sortie.write(png(lignes))
    return True


def saisir(titre, consigne, geste, comptes, enregistrer):
    """Ouvre la session : adresse et QR code à l'écran, serveur actif tant que la fenêtre est ouverte (au plus
    DUREE_MAX). comptes() -> [(libellé, préfixe, déjà renseigné ?)] ; enregistrer(champs) -> message, reçoit la saisie
    déchiffrée et contrôlée (seulement <préfixe>.login et <préfixe>.password)."""
    import xbmc
    import xbmcgui
    ip = xbmc.getIPAddress()
    if not adresse_locale(ip):
        kodi.dialog().ok(C.TITRE, "Cet appareil n'est pas connecté à un réseau local (adresse privée) : saisie par "
                                  "téléphone impossible. Utilise la télécommande.")
        return
    if not kodi.dialog().yesno(C.TITRE, AVERTISSEMENT + "[CR]Continuer ?"):
        return
    session = Session(enregistrer, [cle + suffixe for _, cle, _ in comptes() for suffixe in ('.login', '.password')])
    serveur = fabriquer_serveur(session, lambda: formulaire(session, titre, consigne, comptes()), ip)
    if serveur is None:
        kodi.dialog().ok(C.TITRE, "Impossible d'ouvrir la page de saisie sur cet appareil.")
        return
    adresse = 'http://%s:%d/%s#%s' % (ip, serveur.server_address[1], session.jeton, b64(session.cle))
    fil = threading.Thread(target=serveur.serve_forever, kwargs={'poll_interval': 0.2}, daemon=True)
    fil.start()
    fond, qr = os.path.join(C.NOS_DONNEES, 'fond-saisie.png'), os.path.join(C.NOS_DONNEES, 'qr.png')
    try:
        os.makedirs(C.NOS_DONNEES, exist_ok=True)
        with open(fond, 'wb') as sortie:
            sortie.write(png([b'\x12' * 4] * 4))

        class Fenetre(xbmcgui.WindowDialog):
            def onAction(self, action):
                if action.getId() in (10, 92):   # Précédent, Retour : seuls gestes qui ferment la saisie
                    session.fin.set()
                    self.close()

        fenetre = Fenetre()
        fenetre.addControl(xbmcgui.ControlImage(0, 0, 1280, 720, fond))
        fenetre.addControl(xbmcgui.ControlLabel(60, 90, 640, 50, titre, textColor='0xFFFFFFFF'))
        zone = xbmcgui.ControlTextBox(60, 150, 640, 470, textColor='0xFFDDDDDD')
        fenetre.addControl(zone)
        avec_qr = image_qr(adresse, qr)
        zone.setText("Sur un téléphone connecté au même Wi-Fi, %s[CR][CR]%s[CR][CR][COLOR FFE9DCA8]%s[/COLOR][CR][CR]La page "
                     "se ferme seule après %d minutes, une fois la saisie enregistrée, ou avec Retour."
                     % ('scanne le code.' if avec_qr else 'ouvre cette adresse :[CR][B]%s[/B]' % adresse, geste,
                        AVERTISSEMENT, DUREE_MAX // 60))
        if avec_qr:
            fenetre.addControl(xbmcgui.ControlImage(760, 120, 460, 460, qr))

        # La fenêtre se ferme d'elle-même à la fin de la session (saisie, durée, essais, erreur).
        def fermer_a_la_fin(cible=fenetre):
            session.fin.wait(DUREE_MAX)
            session.fin.set()
            cible.close()

        threading.Thread(target=fermer_a_la_fin, daemon=True).start()
        fenetre.doModal()
        session.fin.set()
    finally:
        session.fin.set()
        serveur.shutdown()
        serveur.server_close()
        for fichier in (qr, fond):
            try:
                os.remove(fichier)
            except OSError:
                pass
