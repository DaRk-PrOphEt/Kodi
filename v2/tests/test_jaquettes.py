"""Aller-retour et protection des données de l'interface."""
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kodi_factice  # noqa: E402
from dp import constantes as C, jaquettes, transactions, menu, formules, packs, affiches  # noqa: E402


class Modes(unittest.TestCase):
    def setUp(self):
        bac = tempfile.TemporaryDirectory(dir=kodi_factice.SANDBOX)
        self.addCleanup(bac.cleanup)
        self.r = Path(bac.name)
        self.xml = self.r / C.SKIN / 'settings.xml'
        self.xml.parent.mkdir()
        self.xml.write_text('<settings><setting id="homeswitcher.1101.mode">Standard</setting>'
                            '<setting id="homeswitcher.1103.mode">Autre</setting>'
                            '<setting id="fond">personnel</setting></settings>')
        self.nodes = self.r / 'script.skinvariables' / 'nodes' / C.SKIN
        self.nodes.mkdir(parents=True)
        self.fichiers = [self.nodes / ('skinvariables-shortcut-%dwidgets.json' % i) for i in range(1101, 1104)]
        for p in self.fichiers:
            p.write_text('[{"guid":"perso","label":"Mes choix"}]')
        self.accueil = self.nodes / 'skinvariables-shortcut-homewidgets.json'
        self.accueil.write_text('[{"guid":"guid-dp2-rangee-acces"},{"guid":"personnel"}]')
        (self.nodes / 'autre').write_bytes(b'conserver')

    def test_aller_retour(self):
        self.assertFalse(jaquettes.actif(self.r))
        for _ in range(2):
            jaquettes.appliquer(self.r, True)
            self.assertTrue(jaquettes.actif(self.r))
            for p, taille in zip(self.fichiers, [2, 2, 3]):
                self.assertEqual(len(json.loads(p.read_text())), taille)
            jaquettes.appliquer(self.r, False)
            self.assertFalse(jaquettes.actif(self.r))
            for p in self.fichiers:
                self.assertEqual(json.loads(p.read_text()), [{'guid': 'perso', 'label': 'Mes choix'}])
            valeurs = {x.get('id'): x.text for x in ElementTree.parse(self.xml).getroot()}
            self.assertEqual(valeurs['homeswitcher.1101.mode'], 'Standard')
            self.assertEqual(valeurs['homeswitcher.1103.mode'], 'Autre')
            self.assertNotIn('homeswitcher.1102.mode', valeurs)
            self.assertEqual(valeurs['fond'], 'personnel')
            self.assertEqual((self.nodes / 'autre').read_bytes(), b'conserver')

    def test_personnalisation_pendant_activation(self):
        jaquettes.appliquer(self.r, True)
        p = self.fichiers[0]
        p.write_text(json.dumps([{'guid': 'ajout'}] + json.loads(p.read_text())))
        self.xml.write_text(self.xml.read_text().replace('Simple', 'Personnel', 1))
        jaquettes.appliquer(self.r, False)
        self.assertEqual([x['guid'] for x in json.loads(p.read_text())], ['ajout', 'perso'])
        self.assertIn('Personnel', self.xml.read_text())

    def test_echec_sans_bascule(self):
        self.fichiers[-1].write_text('{')
        avant = self.xml.read_bytes()
        with self.assertRaises(transactions.PackNonApplique):
            jaquettes.appliquer(self.r, True)
        self.assertEqual(self.xml.read_bytes(), avant)
        self.assertFalse(jaquettes.actif(self.r))
        self.assertEqual(len(json.loads(self.fichiers[0].read_text())), 1)

    def test_premiere_installation_avec_choix_explicite(self):
        for mode in (True, False):
            with self.subTest(jaquettes=mode), zipfile.ZipFile(Path(kodi_factice.RACINE) / 'packs/af3-full-2.0.3.zip') as archive:
                packs.ecrire_pack(archive, str(self.r), 'unique', '2.1.0', avec_jaquettes=mode)
                self.assertEqual(jaquettes.actif(self.r), mode)
                self.assertEqual(len(json.loads(self.accueil.read_text())), 4 if mode else 2)
                self.assertEqual([len(json.loads(p.read_text())) for p in self.fichiers],
                                 [2, 2, 4] if mode else [1, 1, 2])

    def test_reparation(self):
        jaquettes.appliquer(self.r, True)
        with zipfile.ZipFile(Path(kodi_factice.RACINE) / 'packs/af3-full-2.0.3.zip') as archive:
            packs.ecrire_pack(archive, str(self.r), 'unique', '2.1.0')
        self.assertTrue(jaquettes.actif(self.r))
        for p in self.fichiers:
            self.assertEqual(json.loads(p.read_text())[-1]['widget_style'], 'Poster')
        jaquettes.appliquer(self.r, False)
        self.assertEqual([len(json.loads(p.read_text())) for p in self.fichiers], [1, 1, 2])

    def test_catalogue_public(self):
        entree = dict(file=affiches.ALKO + 'mode=play_media&tmdb_id=42&token=prive',
                      title='Film', art={'poster': 'https://image.tmdb.org/t/p/w780/a.jpg'},
                      plot='https://exemple.invalid/?token=prive', year=2020)
        ligne = affiches.publique(entree)
        self.assertEqual(ligne, ['Film', 'https://image.tmdb.org/t/p/w342/a.jpg', 42, 2020, ''])
        self.assertTrue(affiches.valide(ligne))
        for cle, valeur in [('file', 'plugin://autre/?tmdb_id=42'), ('file', affiches.ALKO + 'tmdb_id=1)'),
                            ('art', {'poster': 'https://image.tmdb.org/t/p/w780/a.jpg?token=x'})]:
            self.assertIsNone(affiches.publique(dict(entree, **{cle: valeur})))

    def test_cache(self):
        jaquettes.appliquer(self.r, True)
        chemin = self.r / 'test.json'
        entree = dict(title='Film', art={'poster': 'https://image.tmdb.org/t/p/w780/a.jpg'})
        donnees = [dict(entree, file=affiches.ALKO + 'tmdb_id=%d' % i) for i in range(1, 22)]
        with mock.patch.object(C, 'ADDON_DATA', str(self.r)), mock.patch.object(affiches.kodi, 'rpc', return_value={'files': donnees}) as appel:
            self.assertEqual(len(affiches.catalogue('1101', chemin)), 10)
            self.assertEqual(len(affiches.catalogue('1101', chemin)), 10)
            self.assertEqual(appel.call_count, 1)
            os.utime(chemin, (1, 1))
            affiches.catalogue('1101', chemin)
            self.assertEqual(appel.call_count, 2)
            chemin.write_text('[["film","incorrect",1,2020,""]]')
            self.assertEqual(affiches.lire_cache(chemin), [])

    def test_expiration_avant_decodage(self):
        chemin = self.r / 'expire.json'
        chemin.write_text('[]')
        os.utime(chemin, (1, 1))
        with mock.patch.object(affiches.json, 'loads') as decoder, mock.patch.object(affiches.kodi, 'rpc', return_value={}):
            self.assertEqual(affiches.catalogue('1101', chemin), [])
            decoder.assert_not_called()

    def test_details_seulement_pour_les_apercus(self):
        with mock.patch.object(affiches.kodi, 'rpc', return_value={}) as appel:
            for hub in ('1102', '1101', '1103', '1103series'):
                affiches.catalogue(hub, self.r / 'inconnu')
                champs = appel.call_args.args[1]['properties']
                for cle in ('plot', 'year'):
                    self.assertEqual(cle in champs, hub not in ('1102', '1103series'))

    def test_actions_de_chaque_rangee(self):
        lignes = [['Film', 'poster', i, 0, ''] for i in range(1, 11)]
        with mock.patch.object(affiches, 'xbmcplugin') as plugin, mock.patch.object(affiches, 'xbmcgui'):
            for hub in ('1101', '1102', '1103', '1103series', 'homefilms', 'homeseries'):
                plugin.reset_mock()
                affiches.rangee(7, hub, lignes)
                elements = [appel.args[1:] for appel in plugin.addDirectoryItem.call_args_list]
                self.assertEqual(len(elements), 11)
                for i, (url, item, dossier) in enumerate(elements[:-1], 1):
                    self.assertTrue(dossier)
                    self.assertIn('build_season_list' if hub in ('1102', '1103series', 'homeseries') else 'action=apercu', url)
                    self.assertTrue(url.endswith('id=%d' % i))
                self.assertEqual(elements[-1][0], affiches.adresse(hub))
                self.assertTrue(elements[-1][2])
                tri = 'recent' if hub in ('1101', '1102') else 'tmdb_trending'
                self.assertIn('catalogue_sort=' + tri, elements[-1][0])
                plugin.endOfDirectory.assert_called_once_with(7, cacheToDisc=False)

    def test_transition_depuis_210(self):
        with zipfile.ZipFile(Path(kodi_factice.RACINE) / 'packs/af3-full-2.0.3.zip') as archive:
            packs.ecrire_pack(archive, str(self.r), 'unique', '2.1.0', avec_jaquettes=False)
        origine = [json.loads(p.read_text()) for p in self.fichiers]
        for p, lignes, hub in zip(self.fichiers, origine, ('1101', '1102', '1103')):
            ancien = dict(guid='guid-dp2-jaquettes-' + hub, widget_limit='10',
                          path='plugin://script.dark-prophet2/?action=jaquettes&hub=' + hub)
            p.write_text(json.dumps(lignes + [ancien]))
        marqueur = self.r / jaquettes.ETAT
        marqueur.write_text(json.dumps(dict.fromkeys(['1101', '1102', '1103'], 'Standard')))
        self.assertTrue(jaquettes.ancienne(self.r))
        jaquettes.appliquer(self.r, True, actualiser=True)
        self.assertFalse(jaquettes.ancienne(self.r))
        films, series, animes = [json.loads(p.read_text()) for p in self.fichiers]
        self.assertEqual(animes[::2], origine[2])
        for ligne, section in zip([films[1], series[1], animes[1], animes[3]],
                                  ['films', 'series', 'animation_movie', 'animation_series']):
            self.assertEqual(ligne['widget_limit'], '11')
            self.assertIn('Derniers ajouts' if section in ('films', 'series') else 'Tendances', ligne['label'])
            hub = ligne['path'].split('hub=')[1]
            self.assertIn('catalogue_section=' + section + '&', affiches.adresse(hub))
        jaquettes.appliquer(self.r, False)
        self.assertEqual([json.loads(p.read_text()) for p in self.fichiers], origine)

    def test_mise_a_jour_protege_une_cible_personnelle(self):
        jaquettes.appliquer(self.r, True)
        marqueur = self.r / jaquettes.ETAT
        etat = json.loads(marqueur.read_text())
        del etat['tendances']
        marqueur.write_text(json.dumps(etat))
        p = self.fichiers[0]
        lignes = json.loads(p.read_text())
        lignes[-1]['path'] = 'plugin://personnel/'
        p.write_text(json.dumps(lignes))
        with self.assertRaises(transactions.PackNonApplique):
            jaquettes.appliquer(self.r, True, actualiser=True)
        self.assertEqual(json.loads(p.read_text()), lignes)
        self.assertTrue(jaquettes.ancienne(self.r))

    def test_pas_de_voir_plus_sans_affiche(self):
        with mock.patch.object(affiches, 'xbmcplugin') as plugin:
            affiches.rangee(7, '1103series', [])
            plugin.addDirectoryItem.assert_not_called()
            plugin.endOfDirectory.assert_called_once_with(7, cacheToDisc=False)

    def test_accueil_deux_modes(self):
        for mode in (True, False, True, False):
            jaquettes.appliquer(self.r, mode)
            lignes = json.loads(self.accueil.read_text())
            self.assertEqual(lignes[-1], {'guid': 'personnel'})
            self.assertEqual([x['label'] for x in lignes[1:-1]], ['Films par diffuseur'] +
                             (['Tendances Films', 'Tendances Séries'] if mode else []))
            self.assertEqual(lignes[0]['guid'], 'guid-dp2-rangee-acces')
            if mode:
                self.assertTrue(lignes[2]['path'].endswith('hub=homefilms'))
                self.assertTrue(lignes[3]['path'].endswith('hub=homeseries'))
        tuiles = json.loads((self.r / jaquettes.DIFFUSEURS).read_text())
        self.assertEqual(len(tuiles), 7)
        for t, identifiant in zip(tuiles, ['8', '119', '337', '350', '1899', '531', '58%3AFR']):
            self.assertIn('catalogue_filter_value=' + identifiant + '&', t['path'])
            self.assertIn('catalogue_filter_type=provider', t['path'])
            self.assertIn('catalogue_section=films', t['path'])
            self.assertEqual(t['target'], 'videos')
            self.assertTrue(t['icon'].startswith('special://home/addons/' + C.ID + '/'))
            self.assertTrue((Path(kodi_factice.SOURCE) / t['icon'].split(C.ID + '/')[1]).is_file())

    def test_ancien_classique_sans_bascule(self):
        self.assertTrue(jaquettes.ancienne(self.r))
        avant = [p.read_bytes() for p in self.fichiers]
        jaquettes.appliquer(self.r, False, actualiser=True)
        self.assertFalse(jaquettes.ancienne(self.r))
        self.assertFalse(jaquettes.actif(self.r))
        self.assertEqual(avant, [p.read_bytes() for p in self.fichiers])
        self.assertEqual(json.loads(self.accueil.read_text())[1]['label'], 'Films par diffuseur')

    def test_copie_incomplete(self):
        with mock.patch.object(jaquettes.shutil, 'copytree'):
            with self.assertRaises(transactions.PackNonApplique):
                jaquettes.appliquer(self.r, True)
        self.assertFalse(jaquettes.actif(self.r))
        self.assertEqual((self.nodes / 'autre').read_bytes(), b'conserver')

    def test_retour_possible_si_extension_absente(self):
        jaquettes.appliquer(self.r, True)
        with mock.patch.object(C, 'ADDON_DATA', str(self.r)), mock.patch.object(formules, 'retenue', return_value=formules.UNIQUE):
            self.assertIn(('Présentation • Jaquettes', 'jaquettes', 'choisir'), menu.entrees(['extension absente']))

    def test_classique_ne_charge_pas_de_catalogue(self):
        with mock.patch.object(C, 'ADDON_DATA', str(self.r)), mock.patch.object(affiches, 'catalogue') as catalogue:
            affiches.ouvrir(1, dict(action='jaquettes', hub='1101'))
            catalogue.assert_not_called()

    def test_choix_inchange(self):
        with mock.patch.object(C, 'ADDON_DATA', str(self.r)), mock.patch.object(jaquettes.kodi, 'dialog') as dialogue:
            dialogue.return_value.select.return_value = 0
            jaquettes.choisir()
            dialogue.return_value.yesno.assert_not_called()
            self.assertFalse(jaquettes.actif(self.r))

    def test_annuler(self):
        with mock.patch.object(jaquettes.kodi, 'dialog') as dialogue, mock.patch.object(jaquettes, 'appliquer') as action:
            dialogue.return_value.select.return_value = -1
            jaquettes.choisir()
            action.assert_not_called()

    def test_menu(self):
        with mock.patch.object(formules, 'retenue', return_value=formules.UNIQUE):
            self.assertIn('jaquettes', [m for _, m, _ in menu.entrees()])
            self.assertNotIn('jaquettes', [m for _, m, _ in menu.entrees(['incohérence'])])


if __name__ == '__main__':
    unittest.main()
