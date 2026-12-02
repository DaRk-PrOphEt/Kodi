# -*- coding: utf-8 -*-
"""Saisie par téléphone (dp.telephone), sans Kodi. La page est chiffrée par telephone.js, exécuté ici par Node :
    python3 -I v2/tests/test_v2_telephone.py"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kodi_factice import SANDBOX, xbmc   # noqa: E402

T = sys.modules['dp.telephone']
JS = T.JS
NODE = shutil.which('node')


def chiffrer_js(cle, jeton, texte, nonce):
    """Ce que la page envoie, calculé par le vrai telephone.js."""
    programme = ('const DP=require(%s);const a=JSON.parse(process.argv[1]);'
                 'process.stdout.write(JSON.stringify(DP.chiffrer(a[0],a[1],a[2],a[3],Uint8Array.from(a[4]))));') % json.dumps(JS)
    sortie = subprocess.run([NODE, '-e', programme, json.dumps([T.b64(cle), jeton, texte, T.TAILLE_CLAIRE, list(nonce)])],
                            capture_output=True, text=True, timeout=30)
    if sortie.returncode:
        raise ValueError(sortie.stderr)
    return sortie.stdout


@unittest.skipUnless(NODE, 'Node absent : la page ne peut pas être exécutée')
class Chiffrement(unittest.TestCase):
    def setUp(self):
        self.recu = []
        self.s = T.Session(lambda champs: (self.recu.append(champs) or True, 'ok'))

    def envoyer(self, champs, nonce=b'\x01' * 16):
        return chiffrer_js(self.s.cle, self.s.jeton, json.dumps(champs, ensure_ascii=False), nonce)

    def test_concordance_js_python_accents_compris(self):
        champs = {'tf1plus.login': 'élodie@exemple.invalid', '6play.login': 'nom dé compte ✓ « 2 »'}
        self.assertEqual(self.s.recevoir(self.envoyer(champs).encode()), (True, 'ok'))
        self.assertEqual(self.recu, [champs])

    def test_taille_fixe_quelle_que_soit_la_saisie(self):
        courts = json.loads(self.envoyer({'a.login': 'x'}))
        longs = json.loads(self.envoyer({'a.login': 'x' * 180}, nonce=b'\x02' * 16))
        self.assertEqual(len(courts['c']), len(longs['c']))

    def test_octet_modifie_tronque_mauvaise_cle_refuses(self):
        bon = json.loads(self.envoyer({'a.login': 'x'}))
        fautes = []
        c = bytearray(T.deb64(bon['c'])); c[10] ^= 1
        fautes.append(dict(bon, c=T.b64(bytes(c))))
        fautes.append(dict(bon, c=T.b64(T.deb64(bon['c'])[:-1])))
        t = bytearray(T.deb64(bon['t'])); t[0] ^= 1
        fautes.append(dict(bon, t=T.b64(bytes(t))))
        fautes.append(dict(bon, n=T.b64(b'\x09' * 16)))
        fautes.append(json.loads(chiffrer_js(b'\x07' * 32, self.s.jeton, '{"a.login": "x"}', b'\x01' * 16)))   # mauvaise clé
        fautes.append(json.loads(chiffrer_js(self.s.cle, 'autre-jeton', '{"a.login": "x"}', b'\x01' * 16)))    # autre session
        for faute in fautes:
            with self.assertRaises(T.Refus):
                self.s.recevoir(json.dumps(faute).encode())
        self.assertEqual(self.recu, [])

    def test_aucun_mot_de_passe_accepte_meme_d_une_page_modifiee(self):
        with self.assertRaises(T.Refus):
            self.s.recevoir(self.envoyer({'tf1plus.login': 'a@exemple.invalid', 'tf1plus.password': 'secret'}).encode())
        self.assertEqual(self.recu, [])

    def test_rejeu_et_seconde_saisie_refuses(self):
        message = self.envoyer({'a.login': 'x'}).encode()
        self.s.recevoir(message)
        with self.assertRaises(T.Refus):
            self.s.recevoir(message)                      # même message rejoué
        with self.assertRaises(T.Refus):
            self.s.recevoir(self.envoyer({'a.login': 'y'}, nonce=b'\x05' * 16).encode())   # une seule saisie par session
        self.assertEqual(len(self.recu), 1)

    def test_arret_apres_cinq_refus(self):
        for i in range(T.ESSAIS_MAX):
            self.assertFalse(self.s.fin.is_set())
            with self.assertRaises(T.Refus):
                self.s.recevoir(b'{"v": 1}')
        self.assertTrue(self.s.fin.is_set())

    def test_arret_automatique_apres_saisie_acceptee(self):
        self.s.recevoir(self.envoyer({'a.login': 'x'}).encode())
        self.assertTrue(self.s.fin.wait(5))

    def test_champ_trop_long_refuse(self):
        with self.assertRaises(T.Refus):
            self.s.recevoir(self.envoyer({'a.login': 'x' * (T.CHAMP_MAX + 1)}).encode())
        with self.assertRaises(ValueError):   # la page elle-même refuse au-delà de la taille fixe
            self.envoyer({'a.login': 'x' * T.TAILLE_CLAIRE})


class Page(unittest.TestCase):
    def test_icone_vide_et_bouton_protege(self):
        html = T.page(T.Session(None), 'T', 'C', []).decode()
        self.assertIn('rel="icon" href="data:,"', html)
        self.assertIn('bouton.disabled = true', html)

    def test_page_sans_champ_de_mot_de_passe(self):
        html = T.page(T.Session(None), 'T', 'C', [('TF1+', 'tf1plus', False)]).decode()
        self.assertNotIn('type="password"', html)
        self.assertNotIn('.password', html)

    def test_aucun_identifiant_enregistre_dans_la_page(self):
        s = T.Session(lambda c: (True, ''))
        html = T.page(s, 'Titre', 'Consigne', [('TF1+', 'tf1plus', True), ('M6+', '6play', False)]).decode()
        self.assertIn('déjà renseigné', html)
        self.assertNotIn('value=', html)
        self.assertNotIn(T.b64(s.cle), html)          # la clé n'est jamais servie par le réseau
        self.assertNotIn('<script src', html)          # aucun script externe

    def test_cles_secretes_aleatoires(self):
        a, b = T.Session(None), T.Session(None)
        self.assertNotEqual(a.jeton, b.jeton)
        self.assertGreaterEqual(len(a.jeton), 22)      # 128 bits
        self.assertEqual(len(a.cle), 32)


@unittest.skipUnless(NODE, 'Node absent')
class Serveur(unittest.TestCase):
    """Vrai serveur HTTP, sur 127.0.0.1 seulement."""

    def setUp(self):
        self.recu = []
        self.s = T.Session(lambda champs: (self.recu.append(champs) or True, 'Enregistré'))
        self.serveur = T.fabriquer_serveur(self.s, lambda: b'<html>page</html>', '127.0.0.1')
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()
        self.base = 'http://127.0.0.1:%d/' % self.serveur.server_address[1]
        xbmc.journal[:] = []

    def tearDown(self):
        self.serveur.shutdown()
        self.serveur.server_close()

    def requete(self, chemin, corps=None, entetes=None):
        try:
            with urllib.request.urlopen(urllib.request.Request(self.base + chemin, corps, entetes or {}), timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, b''

    def test_parcours_complet_et_rien_dans_le_journal(self):
        self.assertEqual(self.requete(self.s.jeton)[0], 200)
        corps = chiffrer_js(self.s.cle, self.s.jeton, '{"tf1plus.login": "SECRET-123@exemple.invalid"}', b'\x03' * 16).encode()
        code, reponse = self.requete(self.s.jeton, corps, {'Content-Type': 'application/json'})
        self.assertEqual((code, json.loads(reponse)['ok']), (200, True))
        self.assertEqual(self.recu, [{'tf1plus.login': 'SECRET-123@exemple.invalid'}])
        self.assertFalse(any('SECRET' in ligne for ligne in xbmc.journal))

    def test_mauvaise_adresse_comptee_et_arret(self):
        for _ in range(T.ESSAIS_MAX):
            self.assertEqual(self.requete('devine')[0], 404)
        self.assertTrue(self.s.fin.is_set())
        self.assertEqual(self.requete(self.s.jeton)[0], 404)   # même la bonne adresse ne répond plus

    def test_icones_du_navigateur_jamais_comptees(self):
        for _ in range(3 * T.ESSAIS_MAX):
            self.assertEqual(self.requete('favicon.ico')[0], 404)
            self.requete('apple-touch-icon.png')
        self.assertFalse(self.s.fin.is_set())
        self.assertEqual(self.requete(self.s.jeton)[0], 200)

    def test_json_imbrique_refuse_et_compte(self):
        code, reponse = self.requete(self.s.jeton, b'[' * 15000 + b']' * 15000)
        self.assertEqual(code, 413)   # plus gros que CORPS_MAX
        code, reponse = self.requete(self.s.jeton, b'[' * 8000 + b']' * 8000)
        self.assertEqual((code, json.loads(reponse)['ok']), (200, False))
        self.assertEqual(self.s.refus, 1)

    def test_requete_trop_grosse_refusee(self):
        code, _ = self.requete(self.s.jeton, b'x' * (T.CORPS_MAX + 1))
        self.assertEqual(code, 413)

    def test_connexion_muette_ne_bloque_pas(self):
        import socket
        muettes = [socket.create_connection(('127.0.0.1', self.serveur.server_address[1])) for _ in range(2)]
        try:
            debut = time.time()
            self.assertEqual(self.requete(self.s.jeton)[0], 200)   # servi malgré deux connexions muettes
            self.assertLess(time.time() - debut, 3)
        finally:
            for m in muettes:
                m.close()


if __name__ == '__main__':
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
