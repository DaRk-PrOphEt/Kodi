# -*- coding: utf-8 -*-
"""Outils de distribution (v2/distribution) : règles qui protègent l'éditeur d'une erreur de publication."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
sys.path.insert(0, os.path.join(os.path.dirname(ICI), 'distribution'))
import commun as K  # noqa: E402
import generer_depot  # noqa: E402
import publier  # noqa: E402
import signer  # noqa: E402
import cles_test as T  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(ICI), "generateur"))
from generer import VERSION_PACK as VP  # noqa: E402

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


class AnciensPacks(unittest.TestCase):
    def test_conserver_les_packs_de_migration(self):
        with tempfile.TemporaryDirectory() as dossier, mock.patch.object(K, 'PACKS', dossier):
            for formule in ('allegee', 'standard', 'full'):
                for i in range(7):
                    Path(dossier, f'af3-{formule}-2.0.{i}.zip').touch()
            self.assertEqual(publier.anciens_packs(), sorted(
                f'af3-{formule}-2.0.{i}.zip' for formule in ('allegee', 'standard', 'full')
                for i in range(3 if formule == 'full' else 1, 4)))

    def test_jamais_un_pack_encore_annonce(self):
        dossier = tempfile.mkdtemp()
        vrai = K.PACKS
        try:
            for v in ('2.0.0', '2.0.1', '2.0.2', '2.0.3', '2.0.4'):
                open(os.path.join(dossier, 'af3-exemple-%s.zip' % v), 'w').close()
            open(os.path.join(dossier, 'af3-full-2.0.0.zip'), 'w').close()
            K.PACKS = dossier
            self.assertEqual(publier.anciens_packs(), ['af3-exemple-2.0.0.zip', 'af3-exemple-2.0.1.zip'])
            annoncee = {'packs': {'exemple': {'fichier': 'af3-exemple-2.0.0.zip'}}}   # p. ex. encore en ligne
            self.assertEqual(publier.anciens_packs([annoncee]), ['af3-exemple-2.0.1.zip'])
        finally:
            K.PACKS = vrai
            shutil.rmtree(dossier)


class InstallationKodi(unittest.TestCase):
    def test_retention_script_200(self):
        with tempfile.TemporaryDirectory() as dossier:
            racine = Path(dossier)
            depot = racine / 'ancien' / 'zips'
            neuf = racine / 'neuf'
            script = depot / K.ID_SCRIPT
            script.mkdir(parents=True)
            nouveau = neuf / 'zips' / K.ID_SCRIPT
            nouveau.mkdir(parents=True)
            for i in range(5):
                cible = nouveau if i == 4 else script
                (cible / f'{K.ID_SCRIPT}-2.0.{i}.zip').write_bytes(bytes([i]))
            with mock.patch.multiple(K, V2=depot.parent, ZIPS=depot):
                generer_depot.installer(neuf)
            self.assertEqual({p.name: p.read_bytes() for p in script.iterdir()},
                             {f'{K.ID_SCRIPT}-2.0.{i}.zip': bytes([i]) for i in (0, 2, 3, 4)})

    def test_deux_adresses_installation(self):
        version = K.fiche(os.path.join(K.DEPOT, K.ID_DEPOT)).get('version')
        nom = f'{K.ID_DEPOT}-{version}.zip'
        self.assertTrue(zipfile.is_zipfile(os.path.join(K.V2, nom)))
        with open(os.path.join(K.V2, nom), 'rb') as original:
            with open(os.path.join(K.RACINE, nom), 'rb') as copie:
                self.assertEqual(original.read(), copie.read())
        for dossier in (K.V2, K.RACINE):
            with open(os.path.join(dossier, 'index.html'), encoding='utf-8') as page:
                html = page.read()
            self.assertNotIn('refresh', html.lower())
            self.assertIn(f'<a href="{nom}">{nom}</a>', html)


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


class Publication201(unittest.TestCase):
    """Métadonnées de la 2.0.1 (n° 3 et suivants) telles que `publier.py preparer` les écrit, contrôlées par le script 2.0.1 ET par
    le code exact de la 2.0.0 publiée (v2/depot/zips/script.dark-prophet2/script.dark-prophet2-2.0.0.zip)."""
    ZIP_200 = os.path.join(K.V2, 'depot', 'zips', K.ID_SCRIPT, K.ID_SCRIPT + '-2.0.0.zip')

    @classmethod
    def setUpClass(cls):
        cls.dossier = tempfile.mkdtemp()
        vrai = publier.A_SIGNER
        publier.A_SIGNER = os.path.join(cls.dossier, 'a-signer.json')
        try:
            # Numéro suivant celui en place (le n° 3 publié, ou le n° 2 avant sa signature) : mêmes contrôles.
            cls.contenu, _ = publier.preparer(numero=publier.lire_charge(K.METADONNEES)['numero'] + 1, emis='2026-12-10')
        finally:
            publier.A_SIGNER = vrai

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dossier)

    def test_cle_full_pour_l_interface_unique_entrees_2_0_0_gardees(self):
        packs = self.contenu['packs']
        self.assertEqual(sorted(packs), ['allegee', 'full', 'standard'])
        self.assertEqual(packs['full']['fichier'], 'af3-full-%s.zip' % VP)
        self.assertEqual(packs['full']['script_min'], VP)
        avant = publier.lire_charge(K.METADONNEES)['packs']
        for cle in ('allegee', 'standard'):
            self.assertEqual(packs[cle], avant[cle])   # mêmes octets, même nom : rien de reconstruit
        self.assertEqual(self.contenu['script']['version'], K.fiche(K.SCRIPT).get('version'))
        self.assertGreaterEqual(self.contenu['numero'], M.constantes.NUMERO_MIN)

    def test_compatible_avec_le_code_exact_de_la_2_0_0(self):
        bac = os.path.join(self.dossier, 'v200')
        with zipfile.ZipFile(self.ZIP_200) as z:
            z.extractall(bac)
        chemin = os.path.join(self.dossier, 'contenu.json')
        with open(chemin, 'w', encoding='utf-8') as sortie:
            json.dump(self.contenu, sortie)
        # Processus à part : le module dp de la 2.0.0 ne doit pas croiser celui de la 2.0.1.
        programme = r"""
import json, os, sys, zipfile
sys.path.insert(0, %(distribution)r)
import commun as K
m = K.modules_du_script(%(script)r)
assert m.constantes.NUMERO_MIN == 0 and m.mises_a_jour.FORMULES == ('allegee', 'standard', 'full'), 'pas le code 2.0.0'
contenu = json.load(open(%(contenu)r, encoding='utf-8'))
m.mises_a_jour.valider(contenu)                       # une clé inconnue ferait rejeter tout le fichier
resultats = {}
for formule in ('allegee', 'standard', 'full'):
    try:
        pack = m.mises_a_jour.choisir_pack(contenu, formule, '2.0.0')
    except m.mises_a_jour.Refus as erreur:
        resultats[formule] = 'refus : %%s' %% erreur
        continue
    with open(os.path.join(%(packs)r, pack['fichier']), 'rb') as source:
        archive = zipfile.ZipFile(source)
        resultats[formule] = m.archives.verifier_pack(archive, formule, '2.0.0', pack['version']) or 'accepte'
print(json.dumps(resultats))
""" % {'distribution': os.path.join(K.V2, 'distribution'), 'script': os.path.join(bac, K.ID_SCRIPT), 'contenu': chemin,
       'packs': K.PACKS}
        sortie = subprocess.run([sys.executable, '-I', '-c', programme], capture_output=True, text=True, timeout=60)
        self.assertEqual(sortie.returncode, 0, sortie.stderr)
        resultats = json.loads(sortie.stdout)
        self.assertEqual(resultats['allegee'], 'accepte')
        self.assertEqual(resultats['standard'], 'accepte')
        # Une Full 2.0.0 n'installe rien : elle est invitée à laisser Kodi mettre le script à jour d'abord.
        self.assertIn("d'abord la mise à jour de DaRk-PrOphEt (%s minimum, tu as la 2.0.0)" % VP, resultats['full'])


if __name__ == '__main__':
    unittest.main()
