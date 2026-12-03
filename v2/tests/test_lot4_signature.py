# -*- coding: utf-8 -*-
"""Lot 4 : vérification des signatures Ed25519 (dp/signature.py, python-ecdsa copié dans le script). Sans Kodi :
    python3 -I v2/tests/test_lot4_signature.py
Vecteurs officiels (RFC 8032, section 7.1), signatures produites par OpenSSL, signatures et clés malformées."""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kodi_factice import SANDBOX, SOURCE   # noqa: E402
import cles_test as T   # noqa: E402
from dp import signature as S   # noqa: E402

# RFC 8032, 7.1 : TEST 1, 2, 3 et SHA(abc) (clé publique, message, signature).
VECTEURS = [
    ('d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a', '',
     'e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b'),
    ('3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c', '72',
     '92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00'),
    ('fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025', 'af82',
     '6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a'),
]
# Ordre du groupe (L) : une signature dont la moitié S vaut S + L est la même mathématiquement mais doit être refusée.
L = 2 ** 252 + 27742317777372353535851937790883648493


def b(hexa):
    return bytes.fromhex(hexa)


class Vecteurs(unittest.TestCase):
    def test_vecteurs_officiels(self):
        for cle, message, signature in VECTEURS:
            with self.subTest(cle=cle[:8]):
                self.assertTrue(S.verifier_signature(b(cle), b(message), b(signature)))

    def test_un_bit_change_suffit_a_refuser(self):
        for cle, message, signature in VECTEURS:
            sig = bytearray(b(signature))
            for position in (0, 31, 32, 63):
                faux = bytearray(sig)
                faux[position] ^= 1
                self.assertFalse(S.verifier_signature(b(cle), b(message), bytes(faux)))
            self.assertFalse(S.verifier_signature(b(cle), b(message) + b'\x00', b(signature)))
            autre = VECTEURS[(VECTEURS.index((cle, message, signature)) + 1) % 3][0]
            self.assertFalse(S.verifier_signature(b(autre), b(message), b(signature)))

    def test_signature_malleable_refusee(self):
        cle, message, signature = VECTEURS[1]
        r, s = b(signature)[:32], int.from_bytes(b(signature)[32:], 'little')
        self.assertFalse(S.verifier_signature(b(cle), b(message), r + (s + L).to_bytes(32, 'little')))

    def test_cles_et_signatures_malformees(self):
        cle, message, signature = VECTEURS[1]
        for mauvaise in (b'', b(cle)[:31], b(cle) + b'\x00', b'\xff' * 32):
            self.assertFalse(S.verifier_signature(mauvaise, b(message), b(signature)))
        for mauvaise in (b'', b(signature)[:63], b(signature) + b'\x00', b'\x00' * 64, b'\xff' * 64):
            self.assertFalse(S.verifier_signature(b(cle), b(message), mauvaise))

    def test_import_paresseux(self):
        r = subprocess.run([sys.executable, '-I', '-c', '''
import sys, types, os
for n in ('xbmc', 'xbmcvfs'):
    sys.modules[n] = types.ModuleType(n)
sys.modules['xbmcvfs'].translatePath = lambda p: '/nulle-part/' + p
sys.path.insert(0, %r)
import dp.signature
print('ecdsa' in sys.modules)
''' % os.path.join(SOURCE, 'resources', 'lib')], capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), 'False', r.stderr)

    def test_duree_de_verification(self):
        cle, message, signature = VECTEURS[2]
        S.verifier_signature(b(cle), b(message), b(signature))   # import compris une fois
        debut = time.perf_counter()
        for _ in range(5):
            S.verifier_signature(b(cle), b(message) * 2000, b(signature))
        duree = (time.perf_counter() - debut) / 5
        print('\n  vérification Ed25519 : %.1f ms (PC du banc)' % (duree * 1000), end=' ')
        self.assertLess(duree, 1.0)


@unittest.skipUnless(shutil.which('openssl'), 'OpenSSL absent')
class OpenSSL(unittest.TestCase):
    """Deux programmes indépendants : OpenSSL signe, python-ecdsa (copie du script) vérifie."""

    def setUp(self):
        self.dossier = tempfile.mkdtemp(dir=SANDBOX)

    def openssl(self, *arguments, entree=None):
        return subprocess.run(['openssl'] + list(arguments), capture_output=True, input=entree, check=True).stdout

    def test_signature_openssl_acceptee(self):
        privee = os.path.join(self.dossier, 'cle-test.pem')
        self.openssl('genpkey', '-algorithm', 'ed25519', '-out', privee)
        publique = self.openssl('pkey', '-in', privee, '-pubout', '-outform', 'DER')[-32:]
        for message in (b'x', T.charge(numero=7), os.urandom(5000)):
            fichier = os.path.join(self.dossier, 'm.bin')
            with open(fichier, 'wb') as sortie:
                sortie.write(message)
            sig = self.openssl('pkeyutl', '-sign', '-inkey', privee, '-rawin', '-in', fichier)
            self.assertEqual(len(sig), 64)
            self.assertTrue(S.verifier_signature(publique, message, sig))
            self.assertFalse(S.verifier_signature(publique, message + b' ', sig))

    def test_signature_ecdsa_verifiee_par_openssl(self):
        """Et dans l'autre sens : la clé de test est bien une clé Ed25519 standard."""
        message = T.charge(numero=3)
        cle = os.path.join(self.dossier, 'pub.der')
        with open(cle, 'wb') as sortie:   # en-tête SubjectPublicKeyInfo d'Ed25519 + 32 octets
            sortie.write(bytes.fromhex('302a300506032b6570032100') + b(T.PUBLIQUES_HEX['test-principale']))
        for nom, contenu in (('m.bin', message), ('s.bin', T.PRIVEES['test-principale'].sign(message))):
            with open(os.path.join(self.dossier, nom), 'wb') as sortie:
                sortie.write(contenu)
        r = subprocess.run(['openssl', 'pkeyutl', '-verify', '-pubin', '-keyform', 'DER', '-inkey', cle, '-rawin',
                            '-in', os.path.join(self.dossier, 'm.bin'), '-sigfile', os.path.join(self.dossier, 's.bin')],
                           capture_output=True, text=True)
        self.assertIn('Signature Verified Successfully', r.stdout, r.stderr)


class Enveloppe(unittest.TestCase):
    def test_acceptee(self):
        contenu, charge, valides = S.ouvrir(T.signer(T.charge(numero=4)), T.CLES)
        self.assertEqual(contenu['numero'], 4)
        self.assertEqual(valides, ['test-principale'])
        self.assertEqual(charge, T.charge(numero=4))

    def test_deux_signatures(self):
        fichier = T.signer(T.charge(), ('test-principale', 'test-secours'))
        self.assertEqual(S.ouvrir(fichier, T.CLES)[2], ['test-principale', 'test-secours'])
        self.assertEqual(S.roles(['test-principale', 'test-secours'], T.CLES), {'principale', 'secours'})

    def refus(self, fichier, cles=None, revoquees=(), motif=''):
        with self.assertRaises(S.Refus) as erreur:
            S.ouvrir(fichier, T.CLES if cles is None else cles, revoquees)
        self.assertIn(motif, str(erreur.exception))

    def test_refus(self):
        bon = json.loads(T.signer(T.charge()))
        charge_modifiee = dict(bon, charge=base64.b64encode(T.charge(numero=99)).decode())
        cas = {
            'contenu modifié après signature': (json.dumps(charge_modifiee).encode(), 'signature invalide'),
            'clé inconnue': (T.signer(T.charge(), ('test-inconnue',)), 'clé inconnue'),
            'clé inconnue annoncée sous un nom connu': (T.signer(T.charge(), ('test-inconnue',), ('test-principale',)), 'signature invalide'),
            'sans signature': (json.dumps(dict(bon, signatures=[])).encode(), 'absente'),
            'trop de signatures': (json.dumps(dict(bon, signatures=bon['signatures'] * 5)).encode(), 'trop'),
            'signature courte': (json.dumps(dict(bon, signatures=[{'cle': 'test-principale', 'signature': base64.b64encode(b'x' * 63).decode()}])).encode(), 'taille'),
            'base64 invalide': (json.dumps(dict(bon, signatures=[{'cle': 'test-principale', 'signature': '!!!'}])).encode(), 'encodage'),
            'charge en base64 invalide': (json.dumps(dict(bon, charge='%%%')).encode(), 'encodage'),
            'format inconnu': (json.dumps(dict(bon, format=2)).encode(), 'format'),
            'format en texte': (json.dumps(dict(bon, format='1')).encode(), 'format'),
            'pas du JSON': (b'{pas du json', 'illisible'),
            'pas un objet': (b'[1, 2]', 'format'),
            'vide': (b'', 'illisible'),
            'démesuré': (b' ' * (S.FICHIER_MAX + 1), 'trop gros'),
            'type de contenu inattendu': (T.signer(T.charge(type='autre-chose')), 'inattendu'),
            'contenu signé illisible': (T.signer(b'{pas du json'), 'illisible'),
            'signature mal formée': (json.dumps(dict(bon, signatures=['x'])).encode(), 'mal formée'),
        }
        for nom, (fichier, motif) in cas.items():
            with self.subTest(cas=nom):
                self.refus(fichier, motif=motif)

    def test_cle_revoquee_refusee(self):
        self.refus(T.signer(T.charge()), revoquees={T.PUBLIQUES_HEX['test-principale']}, motif='clé inconnue')
        # l'autre clé reste valable
        self.assertEqual(S.ouvrir(T.signer(T.charge(), ('test-principale', 'test-secours')), T.CLES, {T.PUBLIQUES_HEX['test-principale']})[2],
                         ['test-secours'])

    def test_liste_de_cles_mal_saisie(self):
        for cles in ({'x': ('principale', 'zz')}, {'x': ('principale', 'ab' * 31)}, {'x': ('autre', 'ab' * 32)}):
            with self.subTest(cles=cles):
                self.refus(T.signer(T.charge()), cles=cles)

    def test_aucune_cle_dans_le_script_rien_n_est_accepte(self):
        self.refus(T.signer(T.charge()), cles={}, motif='clé inconnue')


class ProvenanceDesBibliotheques(unittest.TestCase):
    """Les copies de python-ecdsa et six sont celles décrites (version, empreintes) dans PROVENANCE.json."""

    def test_empreintes(self):
        import hashlib
        tiers = os.path.join(SOURCE, 'resources', 'lib', 'tiers')
        with open(os.path.join(tiers, 'PROVENANCE.json'), encoding='utf-8') as source:
            provenance = json.load(source)
        presents = set()
        for racine, _, fichiers in os.walk(tiers):
            for f in fichiers:
                if '__pycache__' in racine or f == 'PROVENANCE.json':
                    continue
                presents.add(os.path.relpath(os.path.join(racine, f), tiers).replace(os.sep, '/'))
        attendus = {}
        for bibliotheque in provenance['bibliotheques']:
            attendus.update(bibliotheque['fichiers'])
        self.assertEqual(presents, set(attendus))
        for nom, empreinte in attendus.items():
            with open(os.path.join(tiers, nom), 'rb') as source:
                self.assertEqual(hashlib.sha256(source.read()).hexdigest(), empreinte, nom)

    def test_aucune_dependance_native(self):
        tiers = os.path.join(SOURCE, 'resources', 'lib', 'tiers')
        for racine, _, fichiers in os.walk(tiers):
            for f in fichiers:
                self.assertFalse(f.endswith(('.so', '.pyd', '.dll', '.dylib', '.c')), f)


if __name__ == '__main__':
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
