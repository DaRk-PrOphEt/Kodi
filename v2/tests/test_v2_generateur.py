# -*- coding: utf-8 -*-
"""Générateur des packs (v2/generateur) : reproductible, conforme au validateur du script, règles des formules.
    python3 -I v2/tests/test_v2_generateur.py"""
import copy
import io
import json
import os
import shutil
import sys
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kodi_factice import RACINE, SANDBOX, d   # noqa: E402

sys.path.insert(0, os.path.join(RACINE, 'generateur'))
import definition as D   # noqa: E402
import generer as G      # noqa: E402

NOEUDS = G.NOEUDS + 'skinvariables-shortcut-'


def contenu(formule):
    z = zipfile.ZipFile(io.BytesIO(G.fabriquer(formule)))
    return {i.filename: z.read(i) for i in z.infolist()}


def noeud(c, nom):
    return json.loads(c[NOEUDS + nom + '.json'])


class Reproductible(unittest.TestCase):
    def test_deux_fabrications_identiques(self):
        for f in D.FORMULES:
            self.assertEqual(G.fabriquer(f), G.fabriquer(f))

    def test_packs_du_depot_a_jour(self):
        for f in D.FORMULES:
            with open(os.path.join(G.SORTIE, G.nom_pack(f)), 'rb') as source:
                self.assertEqual(source.read(), G.fabriquer(f), 'v2/packs/%s : relancer generer.py' % G.nom_pack(f))

    def test_acceptes_par_le_script_pour_leur_seule_formule(self):
        for f in D.FORMULES:
            archive = zipfile.ZipFile(io.BytesIO(G.fabriquer(f)))
            self.assertIsNone(d.verifier_pack(archive, f, '2.0.0'))
            for autre in set(D.FORMULES) - {f}:
                self.assertIn('autre formule', d.verifier_pack(archive, autre, '2.0.0'))


class Interface(unittest.TestCase):
    def setUp(self):
        self.c = {f: contenu(f) for f in D.FORMULES}

    def test_menu_lateral_commun(self):
        for f in D.FORMULES:
            visibles = [h['label'] for h in noeud(self.c[f], 'hubs') if h.get('disabled') != 'True']
            self.assertEqual(visibles, ['Films', 'Séries', 'Dessins animés', 'TV & Replay', 'Documentaires', 'Spectacles', 'Autres'])
            self.assertEqual(noeud(self.c[f], 'powermenu'), noeud(self.c['standard'], 'powermenu'))   # Options identique
            self.assertEqual([e['label'] for e in noeud(self.c[f], 'powermenu')], ['Extensions', 'DaRk-PrOphEt', '$LOCALIZE[13009]'])

    def test_allegee_aucune_rangee_dynamique_ni_appel_alkoflix(self):
        c = self.c['allegee']
        for nom in c:
            if nom.endswith('widgets.json') and 'searchwidgets' not in nom:
                for r in json.loads(c[nom]):
                    self.assertTrue(r['path'].startswith('plugin://script.skinvariables/?info=get_shortcuts_node'), (nom, r['label']))
        self.assertIn('>noop</setting>', c[G.REGLAGES].decode().split('HomeSwitcher.Home.Spotlight.Path')[1][:40])
        # aucune mise en avant : AF3 sélectionne d'office la première rangée (accès rapides) au démarrage
        self.assertIn('<setting id="HomeSwitcher.Home.Spotlight.Target" type="string"></setting>', c[G.REGLAGES].decode())
        for f in ('standard', 'full'):
            self.assertIn('<setting id="HomeSwitcher.Home.Spotlight.Target" type="string">videos</setting>',
                          self.c[f][G.REGLAGES].decode())

    def test_standard_une_rangee_dynamique_par_grande_rubrique(self):
        for f in ('standard', 'full'):
            for page, attendu in (('1101', 1), ('1102', 1), ('1103', 2), ('1104', 0), ('1106', 0), ('1108', 0), ('1109', 0), ('home', 1)):
                rangees = noeud(self.c[f], page + 'widgets')
                dyn = [r for r in rangees if not r['path'].startswith('plugin://script.skinvariables/')]
                menus = [r for r in rangees if r['path'].startswith('plugin://script.skinvariables/')]
                self.assertEqual(len(dyn), attendu, (f, page))
                self.assertGreaterEqual(len(menus), 1, (f, page))

    def test_full_reprend_la_standard_plus_vstream(self):
        s, f = self.c['standard'], self.c['full']
        self.assertEqual({n for n in s if n != 'manifeste.json'}, {n for n in f if n != 'manifeste.json'})
        for nom in s:
            if nom in ('manifeste.json', NOEUDS + '1109submenu.json', NOEUDS + '1109tuilessubmenu.json', G.MARQUEUR):
                continue
            self.assertEqual(s[nom], f[nom], nom)   # aucune rangée en plus, même présentation
        for menu in ('1109submenu', '1109tuilessubmenu'):
            ajout = noeud(f, menu)[len(noeud(s, menu)):]
            self.assertEqual([e['label'] for e in ajout], ['vStream', 'Rechercher dans vStream'])

    def test_aucun_composant_full_ailleurs(self):
        for f in ('allegee', 'standard'):
            for nom, octets in self.c[f].items():
                self.assertNotIn(b'plugin.video.vstream', octets, nom)
                self.assertNotIn(b'plugin.video.tidb', octets, nom)

    def test_tv_replay_sans_rmc_ni_logos_automatiques(self):
        for f in D.FORMULES:
            labels = [e['label'] for e in noeud(self.c[f], '1104submenu')]
            self.assertNotIn('RMC BFM Play', labels)
            self.assertEqual([r['path'] for r in noeud(self.c[f], '1104widgets')],
                             ['plugin://script.skinvariables/?info=get_shortcuts_node&menu=1104tuilessubmenu&skin=skin.arctic.fuse.3'])

    def test_logos_des_services_en_tuile_glyphe_au_menu_lateral(self):
        attendus = {'TF1+': 'tf1', 'France TV': 'francetv', '6play': '6play', "L'Équipe": 'lequipe'}
        for f in D.FORMULES:
            tuiles = {e['label']: e['icon'] for e in noeud(self.c[f], '1104tuilessubmenu')}
            lateral = {e['label']: e['icon'] for e in noeud(self.c[f], '1104submenu')}
            for label, cle in attendus.items():
                self.assertEqual(tuiles[label], D.LOGOS[cle])
                self.assertEqual(lateral[label], 'special://skin/extras/icons/tv.png')
            self.assertTrue(tuiles['Replay'].startswith('Default'))   # le reste garde ses icônes de tuile
        # nos variantes sont bien livrées avec le script ; aucune image de Catch-up TV n'est copiée
        for cle in ('francetv', '6play'):
            chemin = D.LOGOS[cle].replace('special://home/addons/script.dark-prophet2', os.path.join(RACINE, 'script.dark-prophet2'))
            with open(chemin, 'rb') as image:
                self.assertEqual(image.read(8), b'\x89PNG\r\n\x1a\n')
        for cle in ('tf1', 'lequipe'):
            self.assertTrue(D.LOGOS[cle].startswith('resource://resource.images.catchuptvandmore/'))

    def test_rangees_vides_masquees(self):
        socle = open(os.path.join(RACINE, 'generateur', 'socle', 'settings.xml'), encoding='utf-8').read()
        self.assertIn('<setting id="widgets.disablenoresultsitem" type="bool">true</setting>', socle)

    def test_rangees_de_reprise_marquees_pour_le_rafraichissement_cible(self):
        for f in ('standard', 'full'):
            reprise = noeud(self.c[f], 'homewidgets')[0]
            self.assertIn('in_progress_combined', reprise['path'])
            self.assertTrue(reprise['path'].endswith(D.RELOAD))
            for nom, octets in self.c[f].items():
                if nom.endswith('submenu.json'):
                    self.assertNotIn(b'DarkProphet.Listes', octets, nom)   # pas dans les menus qu'on ouvre d'un clic

    def test_aucune_cle_ni_reste_de_la_1x(self):
        for f in D.FORMULES:
            for nom, octets in self.c[f].items():
                for interdit in (b'api_key', b'alkodicons', b'script.dark-prophet,', b'script.dark-prophet)', b'LoadProfile', b'Profil'):
                    self.assertNotIn(interdit, octets, (f, nom))


    def test_icones_tuiles_et_menu_lateral(self):
        for f in D.FORMULES:
            for nom, octets in self.c[f].items():
                if nom.endswith('tuilessubmenu.json'):
                    self.assertTrue(all(e['icon'].startswith('Default') or e['icon'] in D.LOGOS.values()
                                        for e in json.loads(octets)), nom)
                elif nom.endswith('submenu.json'):
                    self.assertTrue(all(e['icon'].startswith('special://skin/extras/icons/') for e in json.loads(octets)), nom)
            # mêmes entrées, dans le même ordre, dans le menu latéral et dans la rangée
            lateral = noeud(self.c[f], '1101submenu')
            tuiles = noeud(self.c[f], '1101tuilessubmenu')
            self.assertEqual([(e['label'], e['path']) for e in lateral], [(e['label'], e['path']) for e in tuiles])

    def test_marqueur_de_formule(self):
        for f in D.FORMULES:
            self.assertEqual(json.loads(self.c[f][G.MARQUEUR])['formule'], f)


class Garde(unittest.TestCase):
    """Les contrôles du générateur arrêtent une définition fautive avant d'écrire quoi que ce soit."""

    def test_rangee_dynamique_ajoutee_a_l_allegee_refusee(self):
        vraie = D.rangees

        def fautive(formule):
            r = vraie(formule)
            r['1101'] = r['1101'] + [D.jaquettes(D.SOUS_MENUS['1101'][1], 'Intrus')]
            return r
        D.rangees = fautive
        try:
            with self.assertRaises(G.PackInvalide):
                G.fabriquer('allegee')
            G.fabriquer('standard')   # permis en Standard
        finally:
            D.rangees = vraie

    def test_vstream_hors_full_refuse(self):
        vrais = D.sous_menus

        def fautifs(formule):
            m = vrais(formule)
            m['1109'] = m['1109'] + D.VSTREAM_ENTREES
            return m
        D.sous_menus = fautifs
        try:
            with self.assertRaises(G.PackInvalide):
                G.fabriquer('standard')
        finally:
            D.sous_menus = vrais

    def test_menu_inexistant_et_cle_refuses(self):
        vraie = D.rangees
        for intrus in (D.menu_natif('x', 'X', 'inconnusubmenu'),
                       dict(D.jaquettes(D.SOUS_MENUS['1101'][1], 'Clé'), path='plugin://x/?api_key=123')):
            D.rangees = lambda formule, intrus=intrus: dict(vraie(formule), **{'1106': [intrus]})
            try:
                with self.assertRaises(G.PackInvalide):
                    G.fabriquer('standard')
            finally:
                D.rangees = vraie

    def test_chemins_locaux_refuses_medias_du_script_acceptes(self):
        vraie = D.rangees
        intrus = D.jaquettes(D.SOUS_MENUS['1101'][1], 'Intrus')
        for chemin in ('/home/x/image.png', 'special://home/addons/script.dark-prophet/icon.png',
                       'special://home/addons/script.dark-prophet2/resources/media/../../../userdata/x.png'):
            D.rangees = lambda formule, chemin=chemin: dict(vraie(formule), **{'1106': [dict(intrus, icon=chemin)]})
            try:
                with self.assertRaises(G.PackInvalide, msg=chemin):
                    G.fabriquer('standard')
            finally:
                D.rangees = vraie
        G.fabriquer('standard')   # les logos livrés avec le script (special://home/addons/script.dark-prophet2/…) passent

    def test_mise_en_avant_dans_l_allegee_refusee(self):
        vrais = D.REGLAGES['allegee']
        for cle in ('HomeSwitcher.Home.Spotlight.Target', 'homeswitcher.home.spotlight.target'):
            D.REGLAGES['allegee'] = dict(vrais, **{cle: 'videos'})
            try:
                with self.assertRaises(G.PackInvalide, msg=cle):
                    G.fabriquer('allegee')
            finally:
                D.REGLAGES['allegee'] = vrais

    def test_icone_illisible_au_focus_refusee(self):
        vrais = D.sous_menus
        alkoflix = 'image://special%3a%2f%2fhome%2faddons%2fplugin.video.alkoflix%2fresources%2fskins%2fDefault%2fmedia%2fpopular.png/'

        def fautifs(formule):
            m = vrais(formule)
            m['1101'] = [dict(m['1101'][0], icon=alkoflix)] + m['1101'][1:]
            return m
        D.sous_menus = fautifs
        try:
            with self.assertRaises(G.PackInvalide):
                G.fabriquer('standard')
        finally:
            D.sous_menus = vrais

    def test_definition_non_modifiee_par_la_fabrication(self):
        avant = copy.deepcopy(D.SOUS_MENUS)
        G.fabriquer('full')
        self.assertEqual(avant, D.SOUS_MENUS)


if __name__ == '__main__':
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
