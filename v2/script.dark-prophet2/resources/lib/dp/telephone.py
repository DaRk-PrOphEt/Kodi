# -*- coding: utf-8 -*-
"""Saisie depuis un téléphone du même réseau, pour des données sensibles (identifiants de replay).

Sécurité (voir ARCHITECTURE.md) :
- serveur lancé seulement pendant la fenêtre de saisie, arrêté à sa fermeture et au plus tard après DUREE_MAX ;
- adresse = jeton aléatoire de 128 bits ; écoute sur l'adresse du réseau local seulement ;
- ESSAIS_MAX requêtes refusées (mauvaise adresse, signature fausse, rejeu…) : arrêt immédiat ;
- une seule saisie acceptée par session ; requêtes bornées (CORPS_MAX), délai de lecture par connexion,
  serveur à fils et nombre de connexions simultanées borné : une connexion lente ou muette ne bloque rien ;
- la saisie est chiffrée et signée dans le navigateur avec une clé placée dans le fragment de l'adresse (jamais
  envoyé sur le réseau) : protège de l'écoute du Wi-Fi, PAS d'un attaquant actif qui modifierait la page servie ;
- les identifiants déjà enregistrés ne sont jamais renvoyés au téléphone ; rien de la saisie n'est journalisé."""
import base64
import hashlib
import hmac
import html
import json
import os
import secrets
import struct
import threading
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from dp import constantes as C
from dp import kodi

DUREE_MAX = 600
ESSAIS_MAX = 5
CORPS_MAX = 16 * 1024
DELAI_CONNEXION = 10
DUREE_CONNEXION = 30      # durée totale d'une connexion, quoi qu'elle envoie
CONNEXIONS_MAX = 4
TAILLE_CLAIRE = 4096       # saisie complétée à cette taille : la longueur des mots de passe ne se devine pas
CHAMP_MAX = 200
PORTS = range(8765, 8771)
JS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'telephone.js')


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


class Refus(Exception):
    pass


class Session(object):
    """Une session de saisie : jeton, clé, nonces déjà vus, essais refusés, saisie unique."""

    def __init__(self, enregistrer):
        self.jeton = secrets.token_urlsafe(16)
        self.cle = secrets.token_bytes(32)
        self.enregistrer = enregistrer
        self.nonces = set()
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
        """Corps JSON de la page -> dict des champs. Lève Refus (et compte l'essai) au moindre défaut."""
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
        with self.verrou:
            if nonce in self.nonces or self.acceptee:
                rejeu = True
            else:
                rejeu = False
                self.nonces.add(nonce)
        if rejeu:
            self.refuser('saisie déjà reçue')
        clair = bytes(a ^ b for a, b in zip(chiffre, flux(kc, nonce, TAILLE_CLAIRE)))
        try:
            champs = json.loads(clair.decode('utf-8').rstrip(' '))
            if not isinstance(champs, dict) or any(not isinstance(v, str) or len(v) > CHAMP_MAX for v in champs.values()):
                raise ValueError
            if any(not cle.endswith('.login') for cle in champs):
                raise ValueError   # jamais de secret par le téléphone, même si une page modifiée en envoyait
        except (ValueError, RecursionError):
            self.refuser('contenu illisible')
        return champs

    def recevoir(self, corps):
        champs = self.dechiffrer(corps)
        reussi, message = self.enregistrer(champs)
        if reussi:
            with self.verrou:
                self.acceptee = True
            # Arrêt automatique après usage : le temps que la réponse parte, puis fin de session (fenêtre fermée).
            threading.Timer(3, self.fin.set).start()
        return reussi, message


PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="referrer" content="no-referrer">
<link rel="icon" href="data:,"><title>%(titre)s</title>
<style>body{font:17px/1.4 system-ui,sans-serif;margin:0;padding:20px;background:#14131c;color:#f0eef8}
h1{font-size:22px;margin:0 0 6px}p{color:#aaa6bd;margin:0 0 18px}fieldset{border:1px solid #33304a;border-radius:10px;margin:0 0 14px;padding:12px}
legend{font-weight:700;padding:0 6px}label{display:block;font-size:14px;color:#aaa6bd;margin-top:8px}
input{width:100%%;box-sizing:border-box;font:inherit;padding:10px;border-radius:8px;border:1px solid #4a4666;background:#1d1b29;color:inherit}
button{width:100%%;font:inherit;font-weight:700;padding:14px;border:0;border-radius:10px;background:#7b5cf0;color:#fff}
#etat{border-radius:10px;padding:14px;margin-bottom:18px;display:none}.ok{background:#17402a}.non{background:#4a1d24}</style></head><body>
<h1>%(titre)s</h1><p>%(consigne)s</p><div id="etat"></div>
<form id="f" autocomplete="off">%(champs)s<button type="submit">Enregistrer</button></form>
<script>%(js)s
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
    for (var i = 0; i < entrees.length; i++) champs[entrees[i].name] = entrees[i].value;
    var nonce = new Uint8Array(16); crypto.getRandomValues(nonce);
    var message;
    try { message = DP.chiffrer(cle, %(jeton)s, JSON.stringify(champs), %(taille)d, nonce); }
    catch (x) { dire('Saisie trop longue.', false); bouton.disabled = false; return; }
    fetch(location.pathname, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(message)})
      .then(function (r) { return r.json(); })
      .then(function (r) { dire(r.message, r.ok); if (r.ok) f.style.display = 'none'; else bouton.disabled = false; })
      .catch(function () { dire("Kodi ne répond plus : la page de saisie est peut-être fermée.", false); bouton.disabled = false; });
  });
})();</script></body></html>"""


def page(session, titre, consigne, comptes):
    """comptes : [(libellé, préfixe, déjà renseigné ?)]. Aucun identifiant n'est renvoyé, seulement « renseigné »."""
    # Aucun champ de mot de passe : tant qu'aucune solution éprouvée n'authentifie l'appareil Kodi auprès du
    # téléphone, aucun secret ne transite par le réseau (voir v2/ETUDE-SAISIE-TELEPHONE.md). Les mots de passe se
    # saisissent dans Kodi (« Mes identifiants Catch-up TV »).
    champs = ''.join('<fieldset><legend>%s%s</legend><label>Adresse ou identifiant</label>'
                     '<input name="%s.login" maxlength="%d" autocapitalize="none" autocomplete="off" placeholder="%s"></fieldset>'
                     % (html.escape(nom), ' (déjà renseigné)' if renseigne else '', cle, CHAMP_MAX,
                        'laisser vide pour ne rien changer' if renseigne else '')
                     for nom, cle, renseigne in comptes)
    with open(JS, encoding='utf-8') as source:
        js = source.read()
    return (PAGE % {'titre': html.escape(titre), 'consigne': html.escape(consigne), 'champs': champs, 'js': js,
                    'jeton': json.dumps(session.jeton), 'taille': TAILLE_CLAIRE}).encode('utf-8')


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

        def envoyer(self, code, corps, genre):
            self.send_response(code)
            self.send_header('Content-Type', genre)
            self.send_header('Content-Length', str(len(corps)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.end_headers()
            self.wfile.write(corps)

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

        def handle_one_request(self):
            if not places.acquire(blocking=False):
                self.close_connection = True
                return
            try:
                BaseHTTPRequestHandler.handle_one_request(self)
            finally:
                places.release()

        def autorise(self):
            chemin = self.path.split('?')[0].strip('/')
            if chemin == session.jeton and not session.fin.is_set():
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
                self.envoyer(200, contenu_page(), 'text/html; charset=utf-8')

        def do_POST(self):
            if not self.autorise():
                return
            try:
                longueur = int(self.headers.get('Content-Length') or -1)
            except ValueError:
                longueur = -1
            if not 0 < longueur <= CORPS_MAX:
                self.send_error(413)
                return
            try:
                reussi, message = session.recevoir(self.rfile.read(longueur))
            except Refus as raison:
                reussi, message = False, 'Saisie refusée (%s). Recharge la page depuis le code affiché par Kodi.' % raison
            self.envoyer(200, json.dumps({'ok': reussi, 'message': message}).encode('utf-8'), 'application/json')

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


def image_qr(texte, fichier):
    """Écrit le QR code de `texte`. Renvoie False si le module de QR codes manque."""
    try:
        import qrcode
        code = qrcode.QRCode(border=3, error_correction=qrcode.constants.ERROR_CORRECT_M)
        code.add_data(texte)
        code.make(fit=True)
        grille = code.get_matrix()
    except Exception as erreur:   # module absent ou incomplet : on affichera l'adresse seule
        kodi.log('QR code : %r' % type(erreur).__name__)
        return False
    pas, lignes = 6, []
    for rangee in grille:
        ligne = b''.join((b'\x00' if case else b'\xff') * pas for case in rangee)
        lignes.extend([ligne] * pas)
    with open(fichier, 'wb') as sortie:
        sortie.write(png(lignes))
    return True


def saisir(titre, consigne, geste, comptes, enregistrer):
    """Ouvre la session : adresse et QR code à l'écran, serveur actif tant que la fenêtre est ouverte (au plus
    DUREE_MAX). enregistrer(champs) -> (réussi, message) reçoit la saisie déchiffrée."""
    import xbmc
    import xbmcgui
    session = Session(enregistrer)
    ip = xbmc.getIPAddress()
    if not ip or ip.startswith('127.'):
        kodi.dialog().ok(C.TITRE, "Cet appareil n'est pas connecté au réseau local : saisie par téléphone impossible.")
        return
    serveur = fabriquer_serveur(session, lambda: page(session, titre, consigne, comptes()), ip)
    if serveur is None:
        kodi.dialog().ok(C.TITRE, "Impossible d'ouvrir la page de saisie sur cet appareil.")
        return
    adresse = 'http://%s:%d/%s#%s' % (ip, serveur.server_address[1], session.jeton, b64(session.cle))
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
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
        fenetre.addControl(xbmcgui.ControlLabel(60, 110, 640, 50, titre, textColor='0xFFFFFFFF'))
        zone = xbmcgui.ControlTextBox(60, 170, 640, 420, textColor='0xFFDDDDDD')
        fenetre.addControl(zone)
        avec_qr = image_qr(adresse, qr)
        zone.setText("Sur un téléphone connecté au même Wi-Fi, %s[CR][CR]%s[CR][CR]La page se ferme seule après %d minutes "
                     "ou après %d essais refusés."
                     % ('scanne le code.' if avec_qr else 'ouvre cette adresse :[CR][B]%s[/B]' % adresse, geste,
                        DUREE_MAX // 60, ESSAIS_MAX))
        if avec_qr:
            fenetre.addControl(xbmcgui.ControlImage(760, 120, 460, 460, qr))
        # La fenêtre se ferme d'elle-même à la fin de la session (durée, essais, Retour).
        def fermer_a_la_fin(cible=fenetre):
            session.fin.wait(DUREE_MAX)
            cible.close()

        threading.Thread(target=fermer_a_la_fin, daemon=True).start()
        fenetre.doModal()
        session.fin.set()
    finally:
        serveur.shutdown()
        serveur.server_close()
        for fichier in (qr, fond):
            try:
                os.remove(fichier)
            except OSError:
                pass
