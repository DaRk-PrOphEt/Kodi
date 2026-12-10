# -*- coding: utf-8 -*-
"""Saisie des adresses Catch-up TV depuis un téléphone (dp.telephone), sans Kodi : validation, annulation, expiration,
connexions non autorisées, arrêt effectif du serveur. Identifiants fictifs seulement.
    python3 -I v2/tests/test_v2_telephone.py"""
import os
import shutil
import socket
import sys
import threading
import time
import types
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kodi_factice import SANDBOX, d, xbmc   # noqa: E402
from dp import telephone as T   # noqa: E402

CHAMPS = ['tf1plus.login', '6play.login', 'rmcbfmplay.login', 'sfrtv.login', 'abweb.login']
FICTIF = 'fictif-123@exemple.invalid'
FORMULAIRE = {'Content-Type': 'application/x-www-form-urlencoded'}


def corps(**champs):
    return urllib.parse.urlencode(champs).encode()


class Validation(unittest.TestCase):
    def setUp(self):
        self.recu = []
        self.s = T.Session(lambda champs: self.recu.append(champs) or 'ok', CHAMPS)

    def test_saisie_conforme_acceptee_puis_session_terminee(self):
        self.assertEqual(self.s.recevoir(corps(**{'tf1plus.login': ' %s ' % FICTIF, '6play.login': ''})), (True, 'ok'))
        self.assertEqual(self.recu, [{'tf1plus.login': FICTIF, '6play.login': ''}])
        self.assertTrue(self.s.fin.wait(5))   # arrêt dès la saisie enregistrée

    def test_une_seule_saisie_par_session(self):
        self.s.recevoir(corps(**{'tf1plus.login': FICTIF}))
        with self.assertRaises(T.Refus):
            self.s.recevoir(corps(**{'tf1plus.login': 'autre@exemple.invalid'}))
        self.assertEqual(len(self.recu), 1)

    def test_jamais_de_mot_de_passe_ni_champ_inconnu(self):
        for faute in ({'tf1plus.login': FICTIF, 'tf1plus.password': 'motdepasse-fictif'}, {'inconnu.login': FICTIF},
                      {'tf1plus': FICTIF}):
            with self.subTest(faute=faute):
                with self.assertRaises(T.Refus):
                    self.s.recevoir(corps(**faute))
        self.assertEqual(self.recu, [])

    def test_valeurs_controlees(self):
        fautes = [corps(**{'tf1plus.login': 'x' * (T.CHAMP_MAX + 1)}),            # trop long
                  corps(**{'tf1plus.login': 'a\nb'}),                              # caractère de contrôle
                  b'tf1plus.login=a&tf1plus.login=b',                              # champ en double
                  b'\xff\xfe',                                                      # pas de l'UTF-8
                  b'&'.join(b'%s=x' % c.encode() for c in CHAMPS) + b'&abweb.login=y']   # trop de champs
        for faute in fautes:
            s = T.Session(lambda champs: self.fail('enregistré'), CHAMPS)
            with self.assertRaises(T.Refus, msg=faute):
                s.recevoir(faute)

    def test_ni_invisible_ni_balise_de_kodi(self):
        for faute in ('a\u200bb', 'a\u202eb', 'a\u2028b', '[COLOR red]x[/COLOR]', 'x[CR]y', 'a\x7fb'):
            s = T.Session(lambda champs: self.fail('enregistré'), CHAMPS)
            with self.subTest(faute=faute), self.assertRaises(T.Refus):
                s.recevoir(corps(**{'tf1plus.login': faute}))
        self.assertEqual(self.s.recevoir(corps(**{'tf1plus.login': 'prénom.nom+tv@exemple.invalid'}))[0], True)

    def test_rien_d_enregistre_apres_la_fin_de_session(self):
        """Formulaire envoyé pendant que l'on appuie sur Retour (ou à l'expiration) : rien n'est enregistré."""
        self.s.fin.set()
        with self.assertRaises(T.Refus):
            self.s.recevoir(corps(**{'tf1plus.login': FICTIF}))
        self.assertEqual(self.recu, [])

    def test_arret_apres_cinq_refus(self):
        for _ in range(T.ESSAIS_MAX):
            self.assertFalse(self.s.fin.is_set())
            with self.assertRaises(T.Refus):
                self.s.recevoir(b'inconnu=1')
        self.assertTrue(self.s.fin.is_set())

    def test_erreur_d_enregistrement_arrete_la_session(self):
        s = T.Session(lambda champs: 1 / 0, CHAMPS)
        reussi, message = s.recevoir(corps(**{'tf1plus.login': FICTIF}))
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
    def test_formulaire_sans_mot_de_passe_ni_script_avec_avertissement(self):
        s = T.Session(None, CHAMPS)
        html = T.formulaire(s, 'Titre', 'Consigne', [('TF1+', 'tf1plus.login', True), ('M6+', '6play.login', False)]).decode()
        self.assertNotIn('type="password"', html)
        self.assertNotIn('.password', html)
        self.assertNotIn('<script', html)
        self.assertNotIn('value=', html)              # aucun identifiant enregistré n'est renvoyé
        self.assertIn('déjà renseigné', html)
        self.assertIn('action="/%s"' % s.jeton, html)
        self.assertIn('ni chiffrée ni authentifiée', html)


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
        code, reponse, _ = self.requete(self.s.jeton, corps(**{'tf1plus.login': FICTIF}), FORMULAIRE)
        self.assertEqual(code, 200)
        self.assertIn('Enregistré'.encode(), reponse)
        self.assertEqual(self.recu, [{'tf1plus.login': FICTIF}])
        self.assertFalse(any(FICTIF in ligne or self.s.jeton in ligne for ligne in xbmc.journal))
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
        self.assertEqual(self.requete(self.s.jeton, b'x' * (T.CORPS_MAX + 1), FORMULAIRE)[0], 400)            # trop grosse
        self.assertEqual(self.requete(self.s.jeton, corps(**{'tf1plus.login': FICTIF}),
                                      {'Content-Type': 'application/json'})[0], 400)                          # pas un formulaire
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
        T.saisir('Titre', 'Consigne', 'Geste', lambda: [('TF1+', 'tf1plus.login', False)],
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
            urllib.request.urlopen(urllib.request.Request(adresse, corps(**{'tf1plus.login': FICTIF}), FORMULAIRE), timeout=5).read()
        Fenetre.pendant = pendant
        self.assertLess(self.saisir(), 5)
        self.assertEqual(self.recu, [{'tf1plus.login': FICTIF}])
        self.assertIn('ni chiffrée ni authentifiée', self.questions[0])   # avertissement avant d'ouvrir quoi que ce soit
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
