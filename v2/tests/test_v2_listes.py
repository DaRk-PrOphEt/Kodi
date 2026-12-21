# -*- coding: utf-8 -*-
"""Rafraîchissement des rangées (dp.listes), sans Kodi, horloge simulée :
    python3 -I v2/tests/test_v2_listes.py
Exigences du lot 2 : rien au démarrage, rien sans vrai changement, référence correcte, changements regroupés,
anti-boucle, rien pendant une lecture, rien en Allégée, rafraîchissement ciblé."""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kodi_factice import SANDBOX, d, xbmc   # noqa: E402

L = sys.modules['dp.listes']


class Monde(object):
    """Fichiers témoins et contenu simulés, horloge pilotée."""

    def __init__(self):
        self.t, self.dates, self.contenu, self.lecture = 1000.0, [1, 1, 1], 'A', False
        self.actions, self.lectures_contenu = [], 0

    def empreinte(self):
        self.lectures_contenu += 1
        return self.contenu

    def surveillance(self):
        return L.Surveillance(lire_dates=lambda: list(self.dates), lire_empreinte=self.empreinte,
                              action=lambda: self.actions.append(self.t), horloge=lambda: self.t,
                              en_lecture=lambda: self.lecture, journal=lambda m: None)

    def avancer(self, s, surveillance):
        fin = self.t + s
        while self.t < fin:
            self.t += L.PAS
            surveillance.etape()


class Surveillance(unittest.TestCase):
    def setUp(self):
        self.m = Monde()
        self.s = self.m.surveillance()

    def test_premier_demarrage_sans_changement_rien(self):
        self.m.avancer(600, self.s)
        self.assertEqual(self.m.actions, [])

    def test_alkoflix_reecrit_ses_fichiers_au_demarrage_sans_rien_changer(self):
        # Cas mesuré au lot 1 : dates modifiées au démarrage, contenu identique -> aucun rafraîchissement.
        self.m.avancer(20, self.s)
        self.m.dates = [2, 2, 1]
        self.m.avancer(300, self.s)
        self.assertEqual(self.m.actions, [])
        self.assertEqual(self.m.lectures_contenu, 2)   # référence + une seule relecture à la fin du démarrage

    def test_vrai_changement_au_demarrage_rafraichi_une_fois_a_la_fin(self):
        self.m.avancer(20, self.s)
        self.m.dates, self.m.contenu = [2, 1, 1], 'B'
        self.m.avancer(60, self.s)
        self.assertEqual(self.m.actions, [])            # pas pendant la période de démarrage
        self.m.avancer(200, self.s)
        self.assertEqual(len(self.m.actions), 1)
        self.assertLessEqual(self.m.actions[0] - 1000, L.DEMARRAGE + L.PAS)   # dès la fin de la période

    def test_dates_changees_sans_contenu_change_rien(self):
        self.m.avancer(120, self.s)
        for i in range(10):
            self.m.dates = [i + 10, 1, 1]
            self.m.avancer(15, self.s)
        self.assertEqual(self.m.actions, [])

    def test_changement_rafraichi_apres_le_calme(self):
        self.m.avancer(120, self.s)
        self.m.dates, self.m.contenu = [2, 1, 1], 'B'
        self.m.avancer(L.CALME - L.PAS, self.s)
        self.assertEqual(self.m.actions, [])
        self.m.avancer(2 * L.PAS, self.s)
        self.assertEqual(len(self.m.actions), 1)
        self.m.avancer(600, self.s)
        self.assertEqual(len(self.m.actions), 1)        # référence mise à jour : pas de deuxième fois

    def test_changements_rapproches_regroupes(self):
        self.m.avancer(120, self.s)
        for i in range(5):   # favori ajouté, retiré, rajouté… en moins de CALME entre chaque
            self.m.dates, self.m.contenu = [3 + i, 1, 1], 'C%d' % i
            self.m.avancer(L.PAS, self.s)
        self.m.avancer(60, self.s)
        self.assertEqual(len(self.m.actions), 1)

    def test_pendant_une_lecture_rien_puis_une_fois_apres(self):
        self.m.avancer(120, self.s)
        self.m.lecture = True
        for i in range(20):   # avancement noté sans arrêt pendant le film
            self.m.dates, self.m.contenu = [100 + i, 1, 1], 'P%d' % i
            self.m.avancer(L.PAS, self.s)
        self.assertEqual(self.m.actions, [])
        self.m.lecture = False
        self.m.avancer(60, self.s)
        self.assertEqual(len(self.m.actions), 1)

    def test_anti_boucle(self):
        # Chaque rafraîchissement provoque un nouveau contenu (cas pathologique) : bornes respectées.
        self.m.avancer(120, self.s)
        n = [0]

        def action():
            self.m.actions.append(self.m.t)
            n[0] += 1
            self.m.dates, self.m.contenu = [500 + n[0], 1, 1], 'boucle%d' % n[0]
        self.s.action = action
        self.m.dates, self.m.contenu = [400, 1, 1], 'depart'
        self.m.avancer(3600, self.s)
        ecarts = [b - a for a, b in zip(self.m.actions, self.m.actions[1:])]
        self.assertTrue(all(e >= L.INTERVALLE_MIN for e in ecarts))
        for debut in self.m.actions:
            self.assertLessEqual(sum(1 for t in self.m.actions if debut <= t < debut + L.FENETRE), L.MAX_PAR_FENETRE)
        self.assertGreater(len(self.m.actions), L.MAX_PAR_FENETRE)   # reprend après la fenêtre

    def test_contenu_illisible_on_ne_conclut_rien(self):
        self.m.avancer(120, self.s)
        self.m.dates, self.m.contenu = [7, 1, 1], None
        self.m.avancer(60, self.s)
        self.assertEqual(self.m.actions, [])
        self.m.dates, self.m.contenu = [8, 1, 1], 'A'   # relisible et identique à la référence
        self.m.avancer(60, self.s)
        self.assertEqual(self.m.actions, [])

    def test_relecture_illisible_puis_lisible_sans_nouveau_changement_de_date(self):
        self.m.avancer(120, self.s)
        self.m.dates, self.m.contenu = [2, 1, 1], None    # favori ajouté pendant qu'alkoFlix écrit encore
        self.m.avancer(20, self.s)
        self.assertEqual(self.m.actions, [])
        self.m.contenu = 'B'                               # base de nouveau lisible ; les dates ne bougent plus
        self.m.avancer(20, self.s)
        self.assertEqual(len(self.m.actions), 1)

    def test_redemarrage_du_service_sans_changement_rien(self):
        self.m.avancer(120, self.s)
        self.m.dates, self.m.contenu = [2, 1, 1], 'B'
        self.m.avancer(60, self.s)
        self.assertEqual(len(self.m.actions), 1)
        nouvelle = self.m.surveillance()   # Kodi redémarre : nouvelle référence = contenu actuel
        self.m.avancer(600, nouvelle)
        self.assertEqual(len(self.m.actions), 1)


class Formules(unittest.TestCase):
    def test_allegee_aucune_surveillance(self):
        attentes, vrai = [], L.Surveillance
        L.Surveillance = lambda **k: self.fail('surveillance créée en Allégée')
        try:
            xbmc.Monitor = type('M', (), {'waitForAbort': lambda self, s=0: attentes.append(s) or len(attentes) > 3})
            L.surveiller(lambda: d.FORMULES['allegee'])
        finally:
            L.Surveillance = vrai
        self.assertEqual(attentes, [L.ATTENTE_FORMULE] * 4)   # simple relecture de la formule, rien d'autre

    def test_passage_standard_allegee_sans_redemarrer(self):
        formules, attentes = iter(['standard'] + ['allegee'] * 5), []   # relue au 1er tour puis toutes les 30 s
        xbmc.Monitor = type('M', (), {'waitForAbort': lambda self, s=0: attentes.append(s) or len(attentes) >= 9})
        L.surveiller(lambda: d.FORMULES[next(formules)])
        self.assertEqual(attentes[:6], [L.PAS] * 6)                # Standard : surveillance active
        self.assertEqual(attentes[6:], [L.ATTENTE_FORMULE] * 3)    # Allégée : arrêtée, seule la formule est relue

    def test_passage_full_unique_termine_le_service(self):
        formules = iter([d.FORMULES['full'], d.UNIQUE])
        attentes = []
        xbmc.Monitor = type('M', (), {'waitForAbort': lambda self, s: attentes.append(s) or len(attentes) >= 7})
        L.surveiller(lambda: next(formules))
        self.assertEqual(attentes, [L.PAS] * (L.ATTENTE_FORMULE // L.PAS))

    def test_standard_et_full_surveillent(self):
        for cle in ('standard', 'full'):
            tours = []
            xbmc.Monitor = type('M', (), {'waitForAbort': lambda self, s=0: tours.append(s) or len(tours) > 2})
            L.surveiller(lambda: d.FORMULES[cle])
            self.assertEqual(tours, [L.PAS] * 3)

    def test_kodi_neuf_attend_l_installation(self):
        # Le service démarre avant l'installation : il relit la formule, puis surveille dès qu'elle existe.
        tours, formules = [], [None, None, d.FORMULES['standard']]
        xbmc.Monitor = type('M', (), {'waitForAbort': lambda self, s=0: tours.append(s) or len(tours) > 4})
        L.surveiller(lambda: formules.pop(0))
        self.assertEqual(tours, [L.ATTENTE_FORMULE, L.ATTENTE_FORMULE, L.PAS, L.PAS, L.PAS])

    def test_kodi_neuf_arret_de_kodi_pendant_l_attente(self):
        xbmc.Monitor = type('M', (), {'waitForAbort': lambda self, s=0: True})
        L.surveiller(lambda: None)   # rend la main sans boucler

    def test_rafraichissement_cible(self):
        xbmc.commandes[:] = []
        L.rafraichir()
        self.assertEqual(len(xbmc.commandes), 1)
        self.assertRegex(xbmc.commandes[0], r'^SetProperty\(DarkProphet\.Listes,\d+,home\)$')
        self.assertNotIn('UpdateLibrary', xbmc.commandes[0])


class EmpreinteReelle(unittest.TestCase):
    """Empreinte calculée sur de vraies bases SQLite au format d'alkoFlix."""

    def setUp(self):
        self.dossier = tempfile.mkdtemp(dir=SANDBOX)
        self.vrais = (L.FAVORIS, L.LECTURES, L.FAVORIS_CATCHUP, L.REQUETES)
        L.FAVORIS = os.path.join(self.dossier, 'favourites.db')
        L.LECTURES = os.path.join(self.dossier, 'watched.db')
        L.FAVORIS_CATCHUP = os.path.join(self.dossier, 'favourites.json')
        L.REQUETES = ((L.FAVORIS, self.vrais[3][0][1]), (L.LECTURES, self.vrais[3][1][1]), (L.LECTURES, self.vrais[3][2][1]))
        c = sqlite3.connect(L.FAVORIS)
        c.execute('CREATE TABLE favourites (db_type text, tmdb_id text, title text, added_at text, unique (db_type, tmdb_id))')
        c.commit(); c.close()
        c = sqlite3.connect(L.LECTURES)
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('CREATE TABLE watched_status (db_type text, media_id text, season integer, episode integer, last_played text, title text)')
        c.execute('CREATE TABLE progress (db_type text, media_id text, season integer, episode integer, resume_point text, '
                  'curr_time text, last_played text, resume_id integer, title text)')
        c.commit(); c.close()

    def tearDown(self):
        L.FAVORIS, L.LECTURES, L.FAVORIS_CATCHUP, L.REQUETES = self.vrais
        shutil.rmtree(self.dossier, ignore_errors=True)

    def ecrire(self, base, requete, *valeurs):
        c = sqlite3.connect(base)
        c.execute(requete, valeurs)
        c.commit(); c.close()

    def test_favori_ajoute_change_l_empreinte_titre_seul_non(self):
        avant = L.empreinte()
        self.assertEqual(avant, L.empreinte())   # stable
        self.ecrire(L.FAVORIS, 'INSERT INTO favourites VALUES (?, ?, ?, ?)', 'movie', '603', 'Matrix', 'x')
        apres = L.empreinte()
        self.assertNotEqual(avant, apres)
        self.ecrire(L.FAVORIS, "UPDATE favourites SET added_at = 'autre'")   # rien d'affiché ne change
        self.assertEqual(apres, L.empreinte())

    def test_reprise_et_favoris_catchup(self):
        avant = L.empreinte()
        self.ecrire(L.LECTURES, 'INSERT INTO progress VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)', 'episode', '1', 1, 2, '35.5', '', '', 0, 'x')
        apres = L.empreinte()
        self.assertNotEqual(avant, apres)
        with open(L.FAVORIS_CATCHUP, 'w') as f:
            json.dump({'a': 1}, f)
        self.assertNotEqual(apres, L.empreinte())

    def test_table_absente_vaut_contenu_vide(self):
        c = sqlite3.connect(L.LECTURES)
        c.execute('DROP TABLE progress')
        c.commit(); c.close()
        self.assertIsNotNone(L.empreinte())   # alkoFlix ne crée certaines tables qu'au premier usage

    def test_chemin_avec_caracteres_speciaux(self):
        dossier = os.path.join(self.dossier, 'a #b?c%d')
        os.makedirs(dossier)
        nouveau = os.path.join(dossier, 'favourites.db')
        shutil.copy(L.FAVORIS, nouveau)
        L.FAVORIS = nouveau
        L.REQUETES = ((nouveau, L.REQUETES[0][1]),) + L.REQUETES[1:]
        self.assertIsNotNone(L.empreinte())

    def test_base_verrouillee_en_ecriture_illisible_sans_bloquer(self):
        bloqueur = sqlite3.connect(L.FAVORIS, timeout=0)
        bloqueur.execute('BEGIN EXCLUSIVE')
        try:
            self.assertIsNone(L.empreinte())   # rien conclu, et rendu en moins d'une seconde
        finally:
            bloqueur.rollback(); bloqueur.close()
        self.assertIsNotNone(L.empreinte())

    def test_temoins_suivent_le_wal(self):
        self.assertTrue(any(t.endswith('watched.db-wal') for t in L.TEMOINS))
        self.assertTrue(any(t.endswith('favourites.db-wal') for t in L.TEMOINS))


if __name__ == '__main__':
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
