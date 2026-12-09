# -*- coding: utf-8 -*-
"""Outils de distribution (v2/distribution) : règles qui protègent l'éditeur d'une erreur de publication."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
sys.path.insert(0, os.path.join(os.path.dirname(ICI), 'distribution'))
import commun as K  # noqa: E402
import generer_depot  # noqa: E402
import publier  # noqa: E402
import signer  # noqa: E402
import cles_test as T  # noqa: E402

M = K.modules_du_script()


class Revocation(unittest.TestCase):
    def test_refusee_sans_la_cle_de_secours(self):
        with self.assertRaises(K.Erreur):
            publier.controler_revocation({'cles_revoquees': ['test-principale']}, ['test-principale'], T.CLES, M)
        publier.controler_revocation({'cles_revoquees': ['test-principale']}, ['test-principale', 'test-secours'], T.CLES, M)
        publier.controler_revocation({'cles_revoquees': []}, ['test-principale'], T.CLES, M)

    def test_cle_revoquee_en_majuscules_refusee_comme_sur_l_appareil(self):
        dossier = tempfile.mkdtemp()
        garde = M.constantes.CLES_REVOQUEES
        try:
            fichier = os.path.join(dossier, 'derniere.json')
            with open(fichier, 'wb') as sortie:
                sortie.write(T.signer(b'{}', ('test-principale',)))
            M.constantes.CLES_REVOQUEES = (T.PUBLIQUES_HEX['test-principale'].upper(),)
            with self.assertRaises(K.Erreur) as e:
                publier.verifier(fichier, cles_test=True)
            self.assertIn('signature', str(e.exception))
        finally:
            M.constantes.CLES_REVOQUEES = garde
            shutil.rmtree(dossier)


class ClesDeTest(unittest.TestCase):
    def test_reconnues_meme_en_majuscules(self):
        """Une clé de test collée en majuscules dans le script : refusée par le générateur du dépôt."""
        dossier = tempfile.mkdtemp()
        try:
            copie = os.path.join(dossier, K.ID_SCRIPT)
            shutil.copytree(K.SCRIPT, copie, ignore=shutil.ignore_patterns('__pycache__'))
            chemin = os.path.join(copie, 'resources', 'lib', 'dp', 'constantes.py')
            with open(chemin, encoding='utf-8') as source:
                texte = source.read()
            cles = {'dp-principale-2026': ('principale', T.PUBLIQUES_HEX['test-principale'].upper())}
            with open(chemin, 'w', encoding='utf-8') as sortie:
                sortie.write(re.sub(r'CLES_PUBLIQUES = \{.*?\n?\}\n', lambda _: 'CLES_PUBLIQUES = %r\n' % cles, texte, count=1, flags=re.S))
            with self.assertRaises(K.Erreur) as e:
                generer_depot.controler_script(copie, False, False)
            self.assertIn('TEST', str(e.exception))
        finally:
            shutil.rmtree(dossier)


class Reference1x(unittest.TestCase):
    def test_reference_protegee_par_son_empreinte(self):
        import controles
        self.assertEqual(K.sha256(controles.REFERENCE), controles.REFERENCE_SHA256)
        vrai = controles.REFERENCE
        copie = tempfile.mktemp()
        try:
            with open(vrai, 'rb') as source, open(copie, 'wb') as sortie:
                sortie.write(source.read().replace(b'"commit"', b'"commit" ', 1))
            controles.REFERENCE = copie
            self.assertEqual(controles.isolation([]), ['reference-1x.json modifiée (empreinte différente de REFERENCE_SHA256)'])
        finally:
            controles.REFERENCE = vrai
            os.remove(copie)


class AnciensPacks(unittest.TestCase):
    def test_jamais_un_pack_encore_annonce(self):
        dossier = tempfile.mkdtemp()
        vrai = K.PACKS
        try:
            for v in ('2.0.0', '2.0.1', '2.0.2', '2.0.3', '2.0.4'):
                open(os.path.join(dossier, 'af3-standard-%s.zip' % v), 'w').close()
            open(os.path.join(dossier, 'af3-full-2.0.0.zip'), 'w').close()
            K.PACKS = dossier
            self.assertEqual(publier.anciens_packs(), ['af3-standard-2.0.0.zip', 'af3-standard-2.0.1.zip'])
            annoncee = {'packs': {'standard': {'fichier': 'af3-standard-2.0.0.zip'}}}   # p. ex. encore en ligne
            self.assertEqual(publier.anciens_packs([annoncee]), ['af3-standard-2.0.1.zip'])
        finally:
            K.PACKS = vrai
            shutil.rmtree(dossier)


@unittest.skipUnless(shutil.which('openssl') and b'LibreSSL' not in subprocess.run(['openssl', 'version'], capture_output=True).stdout,
                     'OpenSSL 3 absent')
class Creation(unittest.TestCase):
    def test_cle_de_remplacement_la_meme_annee(self):
        dossier = tempfile.mkdtemp()
        try:
            premiere = signer.creer('principale', dossier, b'phrase de passe de test seulement', annee='2026')
            seconde = signer.creer('principale', dossier, b'phrase de passe de test seulement', annee='2026', rang=2)
            self.assertEqual((premiere[0], seconde[0]), ('dp-principale-2026', 'dp-principale-2026-2'))
            self.assertNotEqual(premiere[2], seconde[2])
            self.assertTrue(signer.IDENTIFIANT.match(seconde[0]))
            self.assertEqual(os.stat(seconde[1]).st_mode & 0o777, 0o600)
        finally:
            shutil.rmtree(dossier)


if __name__ == '__main__':
    unittest.main()
