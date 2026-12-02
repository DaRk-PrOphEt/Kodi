# -*- coding: utf-8 -*-
"""Les trois formules, définies une seule fois. Tout le reste du code lit cette table au lieu de tester
le nom de la formule : ajouter ou changer une formule se fait ici."""
import collections
import os

from dp import constantes as C

Formule = collections.namedtuple('Formule', 'cle libelle pack extensions propres rangees_dynamiques')

# Communes aux trois : l'interface, alkoFlix, Catch-up TV et le confort (facultatifs).
SOCLE = (C.LANGUE, C.SONS, C.SAISIE, C.SKIN, C.ALKOFLIX, C.CATCHUP, C.FLUX, C.YOUTUBE, C.UPNEXT)
# Propres à la Full : installées et activées en Full, désactivées dans les autres formules.
PROPRES_FULL = (C.VSTREAM, C.DNS, C.INTRO)

FORMULES = collections.OrderedDict((f.cle, f) for f in (
    Formule('allegee', 'Allégée : menus seulement, pour les boîtiers modestes', 'af3-allegee.zip', SOCLE, (), False),
    Formule('standard', "Standard : jaquettes, Spotlight et reprise à l'accueil", 'af3-standard.zip', SOCLE, (), True),
    Formule('full', "Full : Standard + vStream et « Passer l'intro »", 'af3-full.zip', SOCLE + PROPRES_FULL, PROPRES_FULL, True),
))
PAR_DEFAUT = 'standard'


def retenue():
    """Formule installée sur cet appareil (None si aucune)."""
    try:
        with open(C.FICHIER_FORMULE) as source:
            cle = source.read().strip()
    except OSError:
        return None
    return FORMULES.get(cle)


def retenir(formule):
    os.makedirs(os.path.dirname(C.FICHIER_FORMULE), exist_ok=True)
    provisoire = C.FICHIER_FORMULE + '.tmp'
    with open(provisoire, 'w') as sortie:
        sortie.write(formule.cle)
    os.replace(provisoire, C.FICHIER_FORMULE)


def viser(formule):
    """Formule dont le pack est en train d'être mis en place : si la bascule est interrompue, la reprise (au
    lancement ou au démarrage) la note comme installée une fois la bascule terminée."""
    os.makedirs(os.path.dirname(C.FICHIER_FORMULE), exist_ok=True)
    with open(C.FICHIER_FORMULE + '.visee', 'w') as sortie:
        sortie.write(formule.cle)


def visee():
    """Clé de la formule en cours de mise en place, ou None."""
    try:
        with open(C.FICHIER_FORMULE + '.visee') as source:
            return source.read().strip() or None
    except OSError:
        return None


def conclure(reussie):
    """Fin de mise en place : la formule visée devient la formule installée (réussie) ou est oubliée."""
    visee = C.FICHIER_FORMULE + '.visee'
    try:
        with open(visee) as source:
            cle = source.read().strip()
    except OSError:
        return
    if reussie and cle in FORMULES:
        retenir(FORMULES[cle])
    try:
        os.remove(visee)
    except OSError:
        pass


def a_desactiver(formule):
    """Composants d'une autre formule à éteindre quand on passe à celle-ci (de la Full à la Standard…)."""
    return tuple(a for a in PROPRES_FULL if a not in formule.propres)
