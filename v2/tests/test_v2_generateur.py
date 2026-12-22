# -*- coding: utf-8 -*-
"""Générateur du pack de l'interface unique (v2/generateur) : reproductible, conforme au validateur du script,
écarts contrôlés entre les packs successifs.
    python3 -I v2/tests/test_v2_generateur.py"""
import copy
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree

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

    def test_contraste_203_seuls_les_trois_reglages_changent(self):
        with zipfile.ZipFile(os.path.join(RACINE, 'packs', 'af3-full-2.0.2.zip')) as z:
            self.assertEqual(set(z.namelist()), set(self.c))
            for nom in z.namelist():
                if nom not in (G.REGLAGES, G.MARQUEUR, 'manifeste.json'):
                    self.assertEqual(z.read(nom), self.c[nom], nom)
            avant = z.read(G.REGLAGES)
        attendu = avant.replace(b'id="focuscolor.name" type="string" />',
                                b'id="focuscolor.name" type="string">ff648feb</setting>')
        attendu = attendu.replace(b'id="revertselectedtext" type="bool">false',
                                  b'id="revertselectedtext" type="bool">true')
        attendu = attendu.replace(b'    <setting id="revertselectedtext"',
                                  b'    <setting id="outlinedfocusedstyle" type="bool">true</setting>\n'
                                  b'    <setting id="revertselectedtext"')
        self.assertEqual(attendu, self.c[G.REGLAGES])
        self.assertEqual((G.VERSION_PACK, G.SCRIPT_MIN), ('2.0.3', '2.0.3'))

    def test_migration_directe_201(self):
        for couleur in ('', 'ff008877'):
            with self.subTest(couleur=couleur):
                racine = tempfile.mkdtemp(dir=SANDBOX)
                with zipfile.ZipFile(os.path.join(G.SORTIE, 'af3-full-2.0.1.zip')) as z:
                    d.ecrire_pack(z, racine, 'unique', '2.0.1')
                chemin = os.path.join(racine, D.SKIN, 'settings.xml')
                xml = ElementTree.parse(chemin)
                xml.find("./setting[@id='seekbar.timedisplay']").text = 'perso'
                xml.find("./setting[@id='focuscolor.name']").text = couleur
                xml.write(chemin, encoding='utf-8')
                with zipfile.ZipFile(io.BytesIO(G.fabriquer('unique'))) as z:
                    d.ecrire_pack(z, racine, 'unique', '2.0.3', precedente=(2, 0, 1))
                xml = ElementTree.parse(chemin)
                self.assertEqual(xml.findtext("./setting[@id='seekbar.timedisplay']"), 'perso')
                self.assertEqual(xml.findtext("./setting[@id='homeswitcher.disablesearch']"), 'true')
                self.assertEqual(xml.findtext("./setting[@id='focuscolor.name']"), couleur or 'ff648feb')

    def test_contraste_migration_202_et_choix_personnels(self):
        for cle, valeur in [(None, None), ('focuscolor.name', 'ff008877'),
                            ('revertselectedtext', 'true'), ('outlinedfocusedstyle', 'true')]:
            with self.subTest(cle=cle):
                racine = os.path.join(SANDBOX, cle or 'origine')
                os.makedirs(racine)
                with zipfile.ZipFile(os.path.join(G.SORTIE, 'af3-full-2.0.2.zip')) as z:
                    d.ecrire_pack(z, racine, 'unique', '2.0.2')
                chemin = os.path.join(racine, D.SKIN, 'settings.xml')
                xml = ElementTree.parse(chemin)
                xml.find("./setting[@id='navigation.disablealphabetjump']").text = 'true'
                if cle == 'outlinedfocusedstyle':
                    ElementTree.SubElement(xml.getroot(), 'setting', id=cle, type='bool').text = valeur
                elif cle:
                    xml.find("./setting[@id='%s']" % cle).text = valeur
                xml.write(chemin, encoding='utf-8')
                with zipfile.ZipFile(io.BytesIO(G.fabriquer('unique'))) as z:
                    d.ecrire_pack(z, racine, 'unique', '2.0.3', precedente=(2, 0, 2))
                valeurs = {e.get('id'): e.text or '' for e in ElementTree.parse(chemin).iter('setting')}
                self.assertEqual(valeurs['navigation.disablealphabetjump'], 'true')
                self.assertEqual(valeurs['focuscolor.name'], ('ff648feb' if not cle else
                                 valeur if cle == 'focuscolor.name' else ''))
                self.assertEqual(valeurs['revertselectedtext'], 'true' if cle in (None, 'revertselectedtext') else 'false')
                self.assertEqual(valeurs.get('outlinedfocusedstyle', 'false'),
                                 'true' if cle in (None, 'outlinedfocusedstyle') else 'false')

    def test_ecarts_avec_la_2_0_1_seulement_ceux_de_la_2_0_2(self):
        """Recherche et vStream par la source « plugin » du script, alkoFlix en 7e accès rapide, Mes favoris en tuiles,
        « Autres » sans favoris ni recherche vStream, sous-menus latéraux vides, fenêtre Recherche d'AF3 retirée."""
        with zipfile.ZipFile(os.path.join(RACINE, 'packs', 'af3-full-2.0.1.zip')) as z:
            a = {i.filename: z.read(i) for i in z.infolist()}
        self.assertEqual(set(self.c), set(a) | {NOEUDS + 'favoristuilessubmenu.json'})
        for nom in a:
            court = nom[len(NOEUDS):-len('.json')] if nom.startswith(NOEUDS) else None
            if nom in ('manifeste.json', G.MARQUEUR, G.REGLAGES) or (court or '').endswith('submenu'):
                continue
            self.assertEqual(a[nom], self.c[nom], nom)   # rangées, rubriques, Options, vues : ceux de la 2.0.1
        with zipfile.ZipFile(os.path.join(G.SORTIE, 'af3-full-2.0.2.zip')) as z:
            reglages_202 = z.read(G.REGLAGES)
        self.assertEqual(a[G.REGLAGES].replace(b'<setting id="homeswitcher.disablesearch" type="bool">false</setting>',
                                               b'<setting id="homeswitcher.disablesearch" type="bool">true</setting>'),
                         reglages_202)
        for menu in D.MENUS_LATERAUX:
            self.assertEqual(noeud(self.c, menu + 'submenu'), [], menu)
        for nom in a:
            if not nom.endswith('tuilessubmenu.json') or '/skinvariables-shortcut-home' in nom or '-1109' in nom:
                continue
            avant, apres = json.loads(a[nom]), json.loads(self.c[nom])
            self.assertEqual(len(avant), len(apres), nom)
            for v, n in zip(avant, apres):
                if v['path'].startswith('RunScript(script.dark-prophet2,recherche,'):
                    genre, sections = v['path'][:-1].split(',')[2:4]
                    v = dict(v, path=D.par_le_script('recherche', genre=genre, sections=sections), target='videos')
                self.assertEqual(v, n, nom)
        self.assertEqual([(e['label'], e['path']) for e in noeud(self.c, '1109tuilessubmenu')],
                         [('Replay alkoFlix', D.SOUS_MENUS['1109'][0]['path']), ('Mangas', D.SOUS_MENUS['1109'][1]['path']),
                          ('vStream', 'plugin://script.dark-prophet2/?action=vstream')])

    def test_aucune_tuile_sans_cible(self):
        """Une tuile de rangée sans cible est lue comme une vidéo par Skin Variables (« erreur de lecture »)."""
        for nom, octets in self.c.items():
            if nom.endswith('tuilessubmenu.json'):
                for e in json.loads(octets):
                    self.assertEqual(e['target'], 'videos', (nom, e['label']))
                    self.assertFalse(e['path'].startswith('RunScript('), (nom, e['label']))

    def test_mes_favoris_en_tuiles(self):
        favoris = noeud(self.c, 'hometuilessubmenu')[2]
        self.assertEqual(favoris['path'], 'plugin://script.skinvariables/?info=get_shortcuts_node&menu=favoristuilessubmenu&skin='
                                          'skin.arctic.fuse.3')
        self.assertEqual([e['label'] for e in noeud(self.c, 'favoristuilessubmenu')],
                         ['Films', 'Séries', 'Dessins animés', 'Docus & Télé', 'Concerts & Spectacles', 'Contenu QC',
                          'Animés japonais'])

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

    def test_sept_acces_rapides_dont_reprendre_et_alkoflix(self):
        acces = noeud(self.c, 'hometuilessubmenu')
        self.assertEqual([e['label'] for e in acces],
                         ['Reprendre', 'Ma liste', 'Mes favoris', 'Rechercher', 'En direct', 'Replay', 'alkoFlix'])
        self.assertEqual(acces[-1]['path'], 'plugin://plugin.video.alkoflix/')
        self.assertEqual(acces[3]['path'], 'plugin://script.dark-prophet2/?action=recherche&genre=all&sections=')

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
        lateral = {e['label']: e['icon'] for e in D.en_liste(D.SOUS_MENUS['1104'])}   # si les sous-menus latéraux reviennent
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
        # sous-menus latéraux remis (SOUS_MENUS_LATERAUX) : glyphes, mêmes entrées dans le même ordre que la rangée
        for menu in D.MENUS_LATERAUX:
            self.assertTrue(all(e['icon'].startswith('special://skin/extras/icons/') for e in D.en_liste(D.SOUS_MENUS[menu])), menu)
        lateral = D.en_liste(D.SOUS_MENUS['1101'])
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
