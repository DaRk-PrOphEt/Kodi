# -*- coding: utf-8 -*-
"""Saisie des adresses Catch-up TV depuis un téléphone (dp.telephone), sans Kodi : validation, annulation, expiration,
connexions non autorisées, arrêt effectif du serveur. Identifiants fictifs seulement.
    python3 -I v2/tests/test_v2_telephone.py"""
import os
import json
import shutil
import socket
import subprocess
import sys
import threading
import time
import types
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kodi_factice import SANDBOX, d, xbmc   # noqa: E402
from dp import telephone as T   # noqa: E402

COMPTES = ['tf1plus', '6play', 'rmcbfmplay', 'sfrtv', 'abweb']
CHAMPS = [c + s for c in COMPTES for s in ('.login', '.password')]
FICTIF = 'fictif-123@exemple.invalid'
MDP = 'Mdp-fictif [1] é ✓'          # crochets et accents : permis dans un mot de passe
JSON_ = {'Content-Type': 'application/json'}
NODE = shutil.which('node')


def chiffrer(cle, jeton, texte, nonce=b'\x01' * 16):
    """Ce que fait telephone.js (DP.chiffrer), en Python, pour les tests rapides (concordance vérifiée par Node)."""
    clair = texte.encode('utf-8')
    bloc = clair + b' ' * (T.TAILLE_CLAIRE - len(clair))
    kc, ks = T.deriver(cle)
    chiffre = bytes(a ^ b for a, b in zip(bloc, T.flux(kc, nonce, T.TAILLE_CLAIRE)))
    signe = T.hmac.new(ks, b'v1|' + jeton.encode('ascii') + b'|' + nonce + chiffre, T.hashlib.sha256).digest()
    return json.dumps({'v': 1, 'n': T.b64(nonce), 'c': T.b64(chiffre), 't': T.b64(signe)}).encode()


def chiffrer_js(cle, jeton, texte, nonce=b'\x01' * 16):
    """Ce que la page envoie, calculé par le vrai telephone.js (Node)."""
    programme = ('const DP=require(%s);const a=JSON.parse(process.argv[1]);'
                 'process.stdout.write(JSON.stringify(DP.chiffrer(a[0],a[1],a[2],a[3],Uint8Array.from(a[4]))));') % json.dumps(T.JS)
    sortie = subprocess.run([NODE, '-e', programme, json.dumps([T.b64(cle), jeton, texte, T.TAILLE_CLAIRE, list(nonce)])],
                            capture_output=True, text=True, timeout=30)
    if sortie.returncode:
        raise ValueError(sortie.stderr)
    return sortie.stdout.encode()


def corps(session, champs, nonce=b'\x01' * 16):
    return chiffrer(session.cle, session.jeton, json.dumps(champs, ensure_ascii=False), nonce)


class Validation(unittest.TestCase):
    def setUp(self):
        self.recu = []
        self.s = T.Session(lambda champs: self.recu.append(champs) or 'ok', CHAMPS)

    def envoyer(self, champs, session=None, nonce=b'\x01' * 16):
        session = session or self.s
        return session.recevoir(corps(session, champs, nonce))

    def test_adresse_et_mot_de_passe_acceptes_puis_session_terminee(self):
        self.assertEqual(self.envoyer({'tf1plus.login': ' %s ' % FICTIF, 'tf1plus.password': MDP, '6play.login': ''}),
                         (True, 'ok'))
        self.assertEqual(self.recu, [{'tf1plus.login': FICTIF, 'tf1plus.password': MDP, '6play.login': ''}])
        self.assertTrue(self.s.fin.wait(5))   # arrêt dès la saisie enregistrée

    def test_mot_de_passe_jamais_retouche(self):
        self.envoyer({'tf1plus.password': '  espaces autour  '})
        self.assertEqual(self.recu, [{'tf1plus.password': '  espaces autour  '}])

    def test_jamais_en_clair_sur_le_reseau(self):
        message = corps(self.s, {'tf1plus.login': FICTIF, 'tf1plus.password': MDP})
        self.assertNotIn(MDP.encode(), message)
        self.assertNotIn(b'Mdp-fictif', message)
        self.assertNotIn(FICTIF.encode(), message)
        brut = json.dumps({'tf1plus.login': FICTIF}).encode()   # ancien formulaire en clair : refusé
        with self.assertRaises(T.Refus):
            self.s.recevoir(brut)
        with self.assertRaises(T.Refus):
            self.s.recevoir(b'tf1plus.login=x&tf1plus.password=y')

    def test_une_seule_saisie_par_session(self):
        self.envoyer({'tf1plus.login': FICTIF})
        with self.assertRaises(T.Refus):
            self.envoyer({'tf1plus.login': 'autre@exemple.invalid'}, nonce=b'\x05' * 16)
        self.assertEqual(len(self.recu), 1)

    def test_champ_inconnu_refuse(self):
        for faute in ({'inconnu.login': FICTIF}, {'tf1plus': FICTIF}, {'tf1plus.token': 'x'}):
            with self.subTest(faute=faute), self.assertRaises(T.Refus):
                self.envoyer(faute, session=T.Session(lambda champs: self.fail('enregistré'), CHAMPS))
        self.assertEqual(self.recu, [])

    def test_valeurs_controlees(self):
        fautes = [{'tf1plus.login': 'x' * (T.CHAMP_MAX + 1)},          # trop long
                  {'tf1plus.password': 'x' * (T.CHAMP_MAX + 1)},
                  {'tf1plus.login': 'a\nb'},                           # caractère de contrôle
                  {'tf1plus.password': 'a\x00b'},
                  {'tf1plus.login': 5},                                # pas du texte
                  ['tf1plus.login']]                                   # pas un dictionnaire
        for faute in fautes:
            s = T.Session(lambda champs: self.fail('enregistré'), CHAMPS)
            with self.subTest(faute=faute), self.assertRaises(T.Refus):
                s.recevoir(chiffrer(s.cle, s.jeton, json.dumps(faute)))

    def test_ni_invisible_ni_balise_de_kodi_dans_une_adresse(self):
        for faute in ('a\u200bb', 'a\u202eb', 'a\u2028b', '[COLOR red]x[/COLOR]', 'x[CR]y', 'a\x7fb'):
            s = T.Session(lambda champs: self.fail('enregistré'), CHAMPS)
            with self.subTest(faute=faute), self.assertRaises(T.Refus):
                self.envoyer({'tf1plus.login': faute}, session=s)
        for faute in ('a\u200bb', 'a\u202eb'):                   # invisibles refusés aussi dans un mot de passe
            s = T.Session(lambda champs: self.fail('enregistré'), CHAMPS)
            with self.assertRaises(T.Refus):
                self.envoyer({'tf1plus.password': faute}, session=s)
        self.assertEqual(self.envoyer({'tf1plus.login': 'prénom.nom+tv@exemple.invalid'})[0], True)

    def test_rien_d_enregistre_apres_la_fin_de_session(self):
        """Formulaire envoyé pendant que l'on appuie sur Retour (ou à l'expiration) : rien n'est enregistré."""
        self.s.fin.set()
        with self.assertRaises(T.Refus):
            self.envoyer({'tf1plus.login': FICTIF})
        self.assertEqual(self.recu, [])

    def test_message_modifie_ou_d_une_autre_session_refuse(self):
        bon = json.loads(corps(self.s, {'tf1plus.login': 'x'}))
        fautes = []
        c = bytearray(T.deb64(bon['c'])); c[10] ^= 1
        fautes.append(dict(bon, c=T.b64(bytes(c))))                   # texte chiffré modifié
        fautes.append(dict(bon, c=T.b64(T.deb64(bon['c'])[:-1])))     # tronqué
        s = bytearray(T.deb64(bon['t'])); s[0] ^= 1
        fautes.append(dict(bon, t=T.b64(bytes(s))))                   # signature modifiée
        fautes.append(dict(bon, n=T.b64(b'\x09' * 16)))               # autre nonce
        fautes.append(dict(bon, v=2))
        fautes = [json.dumps(f).encode() for f in fautes]
        fautes.append(chiffrer(b'\x07' * 32, self.s.jeton, '{"tf1plus.login": "x"}'))   # mauvaise clé
        fautes.append(chiffrer(self.s.cle, 'autre-jeton', '{"tf1plus.login": "x"}'))     # autre session
        for faute in fautes:
            with self.assertRaises(T.Refus):
                self.s.recevoir(faute)
        self.assertEqual(self.recu, [])

    def test_taille_fixe_quelle_que_soit_la_saisie(self):
        court = json.loads(corps(self.s, {'tf1plus.password': 'x'}))
        long = json.loads(corps(self.s, {'tf1plus.password': 'x' * 180}, nonce=b'\x02' * 16))
        self.assertEqual(len(court['c']), len(long['c']))

    def test_arret_apres_cinq_refus(self):
        for _ in range(T.ESSAIS_MAX):
            self.assertFalse(self.s.fin.is_set())
            with self.assertRaises(T.Refus):
                self.s.recevoir(b'inconnu=1')
        self.assertTrue(self.s.fin.is_set())

    def test_erreur_d_enregistrement_arrete_la_session(self):
        s = T.Session(lambda champs: 1 / 0, CHAMPS)
        reussi, message = self.envoyer({'tf1plus.login': FICTIF}, session=s)
        self.assertFalse(reussi)
        self.assertIn('télécommande', message)
        self.assertTrue(s.fin.wait(5))

    def test_jetons_aleatoires_de_128_bits(self):
        a, b = T.Session(None, CHAMPS), T.Session(None, CHAMPS)
        self.assertNotEqual(a.jeton, b.jeton)
        self.assertGreaterEqual(len(a.jeton), 22)

    def test_reseau_local_seulement(self):
        for ip in ('192.168.1.20', '10.0.0.5', '172.16.3.4', '169.254.10.1'):
            self.assertTrue(T.adresse_locale(ip), ip)
        for ip in ('127.0.0.1', '8.8.8.8', '172.32.0.1', '100.64.0.1', '', '::1', 'fe80::1', 'nimporte'):
            self.assertFalse(T.adresse_locale(ip), ip)


class Page(unittest.TestCase):
    def test_formulaire_adresses_et_mots_de_passe_chiffres_avec_avertissement(self):
        s = T.Session(None, CHAMPS)
        html = T.formulaire(s, 'Titre', 'Consigne', [('TF1+', 'tf1plus', True), ('M6+', '6play', False)]).decode()
        self.assertIn('name="tf1plus.login"', html)
        self.assertIn('name="tf1plus.password" type="password"', html)
        self.assertNotIn('value=', html)              # aucun identifiant ni mot de passe enregistré n'est renvoyé
        self.assertIn('déjà renseigné', html)
        self.assertIn('DP.chiffrer', html)            # chiffré par la page avant tout envoi
        self.assertNotIn('method="post"', html)       # jamais d'envoi direct du formulaire (en clair)
        self.assertNotIn(T.b64(s.cle), html)          # la clé n'est que dans le fragment de l'adresse (QR code)
        self.assertIn('pas protégée comme un site HTTPS', html)


@unittest.skipUnless(NODE, 'Node absent : la page ne peut pas être exécutée')
class PageExecutee(unittest.TestCase):
    """Le vrai telephone.js (repris tel quel de la 2.0 lot 2), exécuté par Node, et le script de Kodi s'accordent."""

    def test_concordance_js_python_accents_compris(self):
        recu = []
        s = T.Session(lambda champs: recu.append(champs) or 'ok', CHAMPS)
        champs = {'tf1plus.login': 'élodie@exemple.invalid', 'tf1plus.password': MDP}
        texte = json.dumps(champs, ensure_ascii=False)
        js, py = json.loads(chiffrer_js(s.cle, s.jeton, texte)), json.loads(chiffrer(s.cle, s.jeton, texte))
        self.assertEqual({k: T.deb64(v) for k, v in js.items() if k != 'v'}, {k: T.deb64(v) for k, v in py.items() if k != 'v'})
        self.assertEqual(s.recevoir(chiffrer_js(s.cle, s.jeton, texte)), (True, 'ok'))
        self.assertEqual(recu, [champs])

    def test_page_complete_sans_erreur_de_syntaxe(self):
        s = T.Session(None, CHAMPS)
        html = T.formulaire(s, 'T', 'C', [('TF1+', 'tf1plus', False)]).decode()
        script = html.split('<script>')[1].split('</script>')[0]
        sortie = subprocess.run([NODE, '--check', '-'], input=script, capture_output=True, text=True, timeout=30)
        self.assertEqual(sortie.returncode, 0, sortie.stderr)


class Serveur(unittest.TestCase):
    """Vrai serveur HTTP, sur 127.0.0.1 seulement."""

    def setUp(self):
        self.recu = []
        self.s = T.Session(lambda champs: self.recu.append(champs) or 'Enregistré', CHAMPS)
        self.serveur = T.fabriquer_serveur(self.s, lambda: T.page('T', '<p>page</p>'), '127.0.0.1')
        threading.Thread(target=self.serveur.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()
        self.port = self.serveur.server_address[1]
        self.base = 'http://127.0.0.1:%d/' % self.port
        xbmc.journal[:] = []

    def tearDown(self):
        self.serveur.shutdown()
        self.serveur.server_close()

    def requete(self, chemin, donnees=None, entetes=None, methode=None):
        try:
            with urllib.request.urlopen(urllib.request.Request(self.base + chemin, donnees, entetes or {}, method=methode),
                                        timeout=5) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, b'', e.headers

    def test_parcours_complet_et_rien_dans_le_journal(self):
        code, page, entetes = self.requete(self.s.jeton)
        self.assertEqual(code, 200)
        self.assertEqual(entetes['Cache-Control'], 'no-store')
        self.assertIn("default-src 'none'", entetes['Content-Security-Policy'])
        self.assertIn("connect-src 'self'", entetes['Content-Security-Policy'])
        code, reponse, _ = self.requete(self.s.jeton, corps(self.s, {'tf1plus.login': FICTIF, 'tf1plus.password': MDP}), JSON_)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(reponse), {'ok': True, 'message': 'Enregistré'})
        self.assertEqual(self.recu, [{'tf1plus.login': FICTIF, 'tf1plus.password': MDP}])
        self.assertFalse(any(x in ligne for ligne in xbmc.journal for x in (FICTIF, 'Mdp-fictif', self.s.jeton, T.b64(self.s.cle))))
        self.assertTrue(self.s.fin.wait(5))
        self.assertEqual(self.requete(self.s.jeton)[0], 410)   # plus rien après la saisie

    def test_mauvaise_adresse_comptee_et_arret(self):
        for _ in range(T.ESSAIS_MAX):
            self.assertEqual(self.requete('devine')[0], 404)
        self.assertTrue(self.s.fin.is_set())
        self.assertEqual(self.requete(self.s.jeton)[0], 410)   # même la bonne adresse ne répond plus

    def test_icones_du_navigateur_jamais_comptees(self):
        for _ in range(3 * T.ESSAIS_MAX):
            self.assertEqual(self.requete('favicon.ico')[0], 404)
            self.requete('apple-touch-icon.png')
        self.assertFalse(self.s.fin.is_set())
        self.assertEqual(self.requete(self.s.jeton)[0], 200)

    def test_requetes_non_conformes_refusees(self):
        self.assertEqual(self.requete(self.s.jeton, b'x' * (T.CORPS_MAX + 1), JSON_)[0], 400)            # trop grosse
        self.assertEqual(self.requete(self.s.jeton, corps(self.s, {'tf1plus.login': FICTIF}),
                                      {'Content-Type': 'application/x-www-form-urlencoded'})[0], 400)   # pas le message de la page
        self.assertEqual(self.requete(self.s.jeton, methode='PUT', donnees=b'x')[0], 405)
        self.assertEqual(self.recu, [])
        self.assertEqual(self.s.refus, 2)

    def test_connexions_simultanees_bornees_et_connexion_muette_coupee(self):
        muettes = [socket.create_connection(('127.0.0.1', self.port)) for _ in range(T.CONNEXIONS_MAX)]
        try:
            time.sleep(0.3)
            en_trop = socket.create_connection(('127.0.0.1', self.port))
            en_trop.settimeout(5)
            en_trop.sendall(b'GET /%s HTTP/1.1\r\nHost: x\r\n\r\n' % self.s.jeton.encode())
            self.assertEqual(en_trop.recv(100), b'')   # refermée sans réponse : toutes les places sont prises
            en_trop.close()
        finally:
            for m in muettes:
                m.close()
        time.sleep(0.3)
        self.assertEqual(self.requete(self.s.jeton)[0], 200)   # les places se libèrent

    def test_une_requete_par_connexion(self):
        c = socket.create_connection(('127.0.0.1', self.port))
        c.settimeout(5)
        c.sendall(b'GET /%s HTTP/1.1\r\nHost: x\r\n\r\nGET /%s HTTP/1.1\r\nHost: x\r\n\r\n' % ((self.s.jeton.encode(),) * 2))
        recu = b''
        while True:
            morceau = c.recv(65536)
            if not morceau:
                break
            recu += morceau
        c.close()
        self.assertEqual(recu.count(b'HTTP/1.0 200') + recu.count(b'HTTP/1.1 200'), 1)


class Fenetre(object):
    """xbmcgui.WindowDialog factice : `pendant(fenetre)` joue le scénario pendant doModal."""
    pendant = None

    def __init__(self):
        self.fermee = threading.Event()
        self.controles = []

    def addControl(self, controle):
        self.controles.append(controle)

    def close(self):
        self.fermee.set()

    def doModal(self):
        Fenetre.pendant(self)
        self.fermee.wait(10)


class Saisie(unittest.TestCase):
    """Le parcours complet de saisir() : la session s'ouvre à la demande et le serveur est réellement arrêté à la
    fin (saisie enregistrée, Retour, expiration), fichiers retirés."""

    def setUp(self):
        xbmcgui = sys.modules['xbmcgui']
        self.vrais = {'gui': {n: getattr(xbmcgui, n, None) for n in ('WindowDialog', 'ControlImage', 'ControlLabel',
                                                                         'ControlTextBox')},
                      'ip': xbmc.getIPAddress, 'locale': T.adresse_locale, 'duree': T.DUREE_MAX, 'NOS_DONNEES': d.NOS_DONNEES}
        textes = self.textes = []
        xbmcgui.WindowDialog = Fenetre
        xbmcgui.ControlImage = lambda *a, **k: ('image', a)
        xbmcgui.ControlLabel = lambda *a, **k: ('texte', a)
        xbmcgui.ControlTextBox = lambda *a, **k: types.SimpleNamespace(setText=textes.append)
        xbmc.getIPAddress = lambda: '127.0.0.1'
        T.adresse_locale = lambda ip: True   # 127.0.0.1 pour le test ; la vraie règle est testée à part
        d.NOS_DONNEES = os.path.join(SANDBOX, 'saisie')
        self.questions = []
        d.dialog = types.SimpleNamespace(ok=lambda *a: self.questions.append(a[-1]),
                                         yesno=lambda *a: self.questions.append(a[-1]) or True)
        self.recu = []
        self.adresse = None

    def tearDown(self):
        xbmcgui = sys.modules['xbmcgui']
        for n, v in self.vrais['gui'].items():
            setattr(xbmcgui, n, v)
        xbmc.getIPAddress, T.adresse_locale, T.DUREE_MAX = self.vrais['ip'], self.vrais['locale'], self.vrais['duree']
        d.NOS_DONNEES = self.vrais['NOS_DONNEES']

    def saisir(self):
        debut = time.time()
        T.saisir('Titre', 'Consigne', 'Geste', lambda: [('TF1+', 'tf1plus', False)],
                 lambda champs: self.recu.append(champs) or 'Enregistré')
        return time.time() - debut

    def adresse_affichee(self):
        texte = self.textes[-1]
        return texte.split('[B]')[1].split('[/B]')[0]   # sans module QR code : l'adresse est écrite

    def arrete(self, adresse):
        port = int(adresse.split(':')[2].split('/')[0])
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', port), timeout=2).close()
        self.assertFalse(os.path.exists(os.path.join(d.NOS_DONNEES, 'qr.png')))
        self.assertFalse(os.path.exists(os.path.join(d.NOS_DONNEES, 'fond-saisie.png')))

    def test_validation_puis_arret(self):
        def pendant(fenetre):
            adresse = self.adresse = self.adresse_affichee()
            page, cle = adresse.split('#')                       # la clé ne part jamais sur le réseau
            jeton = page.rsplit('/', 1)[1]
            message = chiffrer(T.deb64(cle), jeton, json.dumps({'tf1plus.login': FICTIF, 'tf1plus.password': MDP}))
            urllib.request.urlopen(urllib.request.Request(page, message, JSON_), timeout=5).read()
        Fenetre.pendant = pendant
        self.assertLess(self.saisir(), 5)
        self.assertEqual(self.recu, [{'tf1plus.login': FICTIF, 'tf1plus.password': MDP}])
        self.assertIn('réseau Wi-Fi de confiance', self.questions[0])   # avertissement avant d'ouvrir quoi que ce soit
        self.arrete(self.adresse)

    def test_annulation_par_retour(self):
        def pendant(fenetre):
            self.adresse = self.adresse_affichee()
            fenetre.onAction(types.SimpleNamespace(getId=lambda: 92))
        Fenetre.pendant = pendant
        self.saisir()
        self.assertEqual(self.recu, [])
        self.arrete(self.adresse)

    def test_expiration(self):
        T.DUREE_MAX = 1
        Fenetre.pendant = lambda fenetre: setattr(self, 'adresse', self.adresse_affichee())
        self.assertLess(self.saisir(), 5)
        self.assertEqual(self.recu, [])
        self.arrete(self.adresse)

    def test_refus_sans_reseau_local_ni_accord(self):
        T.adresse_locale = self.vrais['locale']
        Fenetre.pendant = lambda fenetre: self.fail('fenêtre ouverte')
        self.saisir()                                       # 127.0.0.1 : pas un réseau local
        self.assertIn('pas connecté à un réseau local', self.questions[-1])
        T.adresse_locale = lambda ip: True
        d.dialog = types.SimpleNamespace(yesno=lambda *a: False)
        self.saisir()                                       # avertissement refusé : rien n'est ouvert

    def test_qr_code_sans_dependance_installee(self):
        faux = types.ModuleType('pyqrcode')
        faux.create = lambda texte, error='M': types.SimpleNamespace(code=[[1, 0], [0, 1]])
        sys.modules['pyqrcode'] = faux
        try:
            fichier = os.path.join(SANDBOX, 'qr-test.png')
            self.assertTrue(T.image_qr('http://192.168.1.20:8765/jeton', fichier))
            with open(fichier, 'rb') as image:
                self.assertEqual(image.read(8), b'\x89PNG\r\n\x1a\n')
        finally:
            del sys.modules['pyqrcode']
        self.assertFalse(T.image_qr('x', os.path.join(SANDBOX, 'absent.png')))   # module absent : adresse en texte


if __name__ == '__main__':
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
