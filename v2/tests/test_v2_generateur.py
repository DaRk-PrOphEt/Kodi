# -*- coding: utf-8 -*-
"""Générateur du pack de l'interface unique (v2/generateur) : reproductible, conforme au validateur du script,
identique à l'Allégée 2.0.0 plus les accès à vStream.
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


ALLEGEE_200 = os.path.join(RACINE, 'packs', 'af3-allegee-2.0.0.zip')


def intrus(label='Intrus', **k):
    """Rangée dynamique de jaquettes (appel à alkoFlix), interdite dans l'interface unique."""
    return dict({'label': label, 'icon': D.icone('tendances'), 'target': 'videos', 'widget_style': 'Poster',
                 'guid': D.guid('rangee', 'intrus'), 'path': D.alko(mode='build_movie_list', name=label)}, **k)


class Reproductible(unittest.TestCase):
    def test_deux_fabrications_identiques(self):
        self.assertEqual(G.fabriquer('unique'), G.fabriquer('unique'))

    def test_pack_du_depot_a_jour_sous_la_cle_publiee(self):
        self.assertEqual(D.FORMULES, ('unique',))
        self.assertEqual(G.nom_pack('unique'), 'af3-full-%s.zip' % G.VERSION_PACK)
        with open(os.path.join(G.SORTIE, G.nom_pack('unique')), 'rb') as source:
            self.assertEqual(source.read(), G.fabriquer('unique'), 'v2/packs/%s : relancer generer.py' % G.nom_pack('unique'))

    def test_packs_2_0_0_conserves(self):
        for f in ('allegee', 'standard', 'full'):
            self.assertTrue(os.path.isfile(os.path.join(G.SORTIE, 'af3-%s-2.0.0.zip' % f)), f)
        self.assertNotEqual(G.VERSION_PACK, '2.0.0')   # jamais un autre contenu sous un nom publié

    def test_accepte_par_le_script_pour_l_interface_unique_seulement(self):
        archive = zipfile.ZipFile(io.BytesIO(G.fabriquer('unique')))
        self.assertIsNone(d.verifier_pack(archive, 'unique', G.SCRIPT_MIN))
        for autre in ('allegee', 'standard', 'full'):
            self.assertIn('autre formule', d.verifier_pack(archive, autre, G.SCRIPT_MIN))
        self.assertIn('plus récente du script', d.verifier_pack(archive, 'unique', '2.0.0'))


class Interface(unittest.TestCase):
    def setUp(self):
        self.c = contenu('unique')

    def test_exactement_l_allegee_2_0_0_plus_les_acces_a_vstream(self):
        with zipfile.ZipFile(ALLEGEE_200) as z:
            a = {i.filename: z.read(i) for i in z.infolist()}
        self.assertEqual(set(a), set(self.c))
        for nom in a:
            if nom in ('manifeste.json', G.MARQUEUR, NOEUDS + '1109submenu.json', NOEUDS + '1109tuilessubmenu.json'):
                continue
            self.assertEqual(a[nom], self.c[nom], nom)   # rangées, réglages, accueil : ceux de l'Allégée
        for menu in ('1109submenu', '1109tuilessubmenu'):
            avant = json.loads(a[NOEUDS + menu + '.json'])
            apres = noeud(self.c, menu)
            self.assertEqual(apres[:len(avant)], avant)
            self.assertEqual([(e['label'], e['path']) for e in apres[len(avant):]],
                             [('vStream', 'RunScript(script.dark-prophet2,vstream)'),
                              ('Rechercher dans vStream', 'RunScript(script.dark-prophet2,vstream,chercher)')])

    def test_menu_lateral_et_options(self):
        visibles = [h['label'] for h in noeud(self.c, 'hubs') if h.get('disabled') != 'True']
        self.assertEqual(visibles, ['Films', 'Séries', 'Dessins animés', 'TV & Replay', 'Documentaires', 'Spectacles', 'Autres'])
        self.assertEqual([e['label'] for e in noeud(self.c, 'powermenu')], ['Extensions', 'DaRk-PrOphEt', '$LOCALIZE[13009]'])

    def test_aucune_rangee_dynamique_ni_spotlight(self):
        for nom in self.c:
            if nom.endswith('widgets.json') and 'searchwidgets' not in nom:
                for r in json.loads(self.c[nom]):
                    self.assertTrue(r['path'].startswith('plugin://script.skinvariables/?info=get_shortcuts_node'), (nom, r['label']))
        reglages = self.c[G.REGLAGES].decode()
        self.assertIn('>noop</setting>', reglages.split('HomeSwitcher.Home.Spotlight.Path')[1][:40])
        # aucune mise en avant : AF3 sélectionne d'office la première rangée (accès rapides) au démarrage
        self.assertIn('<setting id="HomeSwitcher.Home.Spotlight.Target" type="string"></setting>', reglages)
        self.assertNotIn(b'DarkProphet.Listes', b''.join(self.c.values()))   # rien à rafraîchir par le service

    def test_six_acces_rapides_dont_reprendre(self):
        self.assertEqual([e['label'] for e in noeud(self.c, 'homesubmenu')],
                         ['Reprendre', 'Ma liste', 'Mes favoris', 'Rechercher', 'En direct', 'Replay'])

    def test_extensions_facultatives_jamais_appelees_directement(self):
        for nom, octets in self.c.items():
            for extension in G.FACULTATIVES:
                self.assertNotIn(extension.encode(), octets, nom)

    def test_tv_replay_sans_rmc_ni_logos_automatiques(self):
        labels = [e['label'] for e in noeud(self.c, '1104submenu')]
        self.assertNotIn('RMC BFM Play', labels)
        self.assertEqual([r['path'] for r in noeud(self.c, '1104widgets')],
                         ['plugin://script.skinvariables/?info=get_shortcuts_node&menu=1104tuilessubmenu&skin=skin.arctic.fuse.3'])

    def test_logos_des_services_en_tuile_glyphe_au_menu_lateral(self):
        attendus = {'TF1+': 'tf1', 'France TV': 'francetv', '6play': '6play', "L'Équipe": 'lequipe'}
        tuiles = {e['label']: e['icon'] for e in noeud(self.c, '1104tuilessubmenu')}
        lateral = {e['label']: e['icon'] for e in noeud(self.c, '1104submenu')}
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
        with open(os.path.join(RACINE, 'generateur', 'socle', 'settings.xml'), encoding='utf-8') as source:
            self.assertIn('<setting id="widgets.disablenoresultsitem" type="bool">true</setting>', source.read())

    def test_aucune_cle_ni_reste_de_la_1x(self):
        for nom, octets in self.c.items():
            for interdit in (b'api_key', b'alkodicons', b'script.dark-prophet,', b'script.dark-prophet)', b'LoadProfile', b'Profil'):
                self.assertNotIn(interdit, octets, nom)

    def test_icones_tuiles_et_menu_lateral(self):
        for nom, octets in self.c.items():
            if nom.endswith('tuilessubmenu.json'):
                self.assertTrue(all(e['icon'].startswith('Default') or e['icon'] in D.LOGOS.values()
                                    for e in json.loads(octets)), nom)
            elif nom.endswith('submenu.json'):
                self.assertTrue(all(e['icon'].startswith('special://skin/extras/icons/') for e in json.loads(octets)), nom)
        # mêmes entrées, dans le même ordre, dans le menu latéral et dans la rangée
        lateral = noeud(self.c, '1101submenu')
        tuiles = noeud(self.c, '1101tuilessubmenu')
        self.assertEqual([(e['label'], e['path']) for e in lateral], [(e['label'], e['path']) for e in tuiles])

    def test_marqueur_et_manifeste(self):
        self.assertEqual(json.loads(self.c[G.MARQUEUR]), {'formule': 'unique', 'version_pack': G.VERSION_PACK})
        manifeste = json.loads(self.c['manifeste.json'])
        self.assertEqual((manifeste['formule'], manifeste['version_pack'], manifeste['script_min']),
                         ('unique', G.VERSION_PACK, G.SCRIPT_MIN))


class Garde(unittest.TestCase):
    """Les contrôles du générateur arrêtent une définition fautive avant d'écrire quoi que ce soit."""

    def fautive(self, nom, valeur, attendue=True):
        vraie = getattr(D, nom)
        setattr(D, nom, valeur(vraie))
        try:
            if attendue:
                with self.assertRaises(G.PackInvalide):
                    G.fabriquer('unique')
            else:
                G.fabriquer('unique')
        finally:
            setattr(D, nom, vraie)

    def test_rangee_dynamique_refusee(self):
        self.fautive('rangees', lambda vraie: lambda formule='unique': dict(vraie(formule), **{'1101': vraie(formule)['1101'] + [intrus()]}))

    def test_appel_direct_a_une_extension_facultative_refuse(self):
        for chemin in ('plugin://plugin.video.vstream/', 'plugin://plugin.video.tidb/'):
            entree = D.entree('x', 'X', chemin, D.icone('extension'))
            self.fautive('sous_menus', lambda vrais, e=entree: lambda formule='unique': dict(vrais(formule), **{'1109': vrais(formule)['1109'] + [e]}))

    def test_menu_inexistant_et_cle_refuses(self):
        for faute in (D.menu_natif('x', 'X', 'inconnusubmenu'), intrus(path='plugin://x/?api_key=123')):
            self.fautive('rangees', lambda vraie, faute=faute: lambda formule='unique': dict(vraie(formule), **{'1106': [faute]}))

    def test_chemins_locaux_refuses(self):
        for chemin in ('/home/x/image.png', 'special://home/addons/script.dark-prophet/icon.png',
                       'special://home/addons/script.dark-prophet2/resources/media/../../../userdata/x.png'):
            entree = dict(D.SOUS_MENUS['1106'][0], icon=chemin)
            self.fautive('sous_menus', lambda vrais, e=entree: lambda formule='unique': dict(vrais(formule), **{'1106': [e]}))

    def test_mise_en_avant_refusee(self):
        for cle in ('HomeSwitcher.Home.Spotlight.Target', 'homeswitcher.home.spotlight.target'):
            self.fautive('REGLAGES', lambda vrais, cle=cle: {'unique': dict(vrais['unique'], **{cle: 'videos'})})

    def test_icone_illisible_au_focus_refusee(self):
        alkoflix = 'image://special%3a%2f%2fhome%2faddons%2fplugin.video.alkoflix%2fresources%2fskins%2fDefault%2fmedia%2fpopular.png/'
        self.fautive('sous_menus', lambda vrais: lambda formule='unique': dict(
            vrais(formule), **{'1101': [dict(vrais(formule)['1101'][0], icon=alkoflix)] + vrais(formule)['1101'][1:]}))

    def test_definition_non_modifiee_par_la_fabrication(self):
        avant = copy.deepcopy(D.SOUS_MENUS)
        G.fabriquer('unique')
        self.assertEqual(avant, D.SOUS_MENUS)


if __name__ == '__main__':
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
