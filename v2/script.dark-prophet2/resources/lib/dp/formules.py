# -*- coding: utf-8 -*-
"""L'installation unique de la 2.0.1 (interface de l'ancienne Allégée, extensions de l'ancienne Full), et les trois
formules de la 2.0.0, gardées pour reconnaître un appareil à faire passer à la version unique (migration) et pour
reprendre une mise en place de la 2.0.0 interrompue. Tout le reste du code lit cette table."""
import collections
import os

from dp import constantes as C

Formule = collections.namedtuple('Formule', 'cle libelle extensions propres rangees_dynamiques')

# Indispensables (interface, alkoFlix, Catch-up TV) et confort, facultatif (voir C.FACULTATIFS).
SOCLE = (C.LANGUE, C.SONS, C.SAISIE, C.SKIN, C.ALKOFLIX, C.CATCHUP, C.FLUX, C.YOUTUBE, C.UPNEXT)
# Ceux de l'ancienne Full, facultatifs : une indisponibilité n'empêche pas l'installation.
COMPLEMENTS = (C.VSTREAM, C.DNS, C.INTRO)

UNIQUE = Formule('unique', 'DaRk-PrOphEt', SOCLE + COMPLEMENTS + (C.QRCODE,), COMPLEMENTS, False)
# Clé de l'interface unique dans les métadonnées signées : celle de l'ancienne Full. Un script 2.0.0 n'accepte que
# les clés allegee, standard et full (il rejetterait sinon tout le fichier) ; le manifeste du pack dit « unique ».
CLE_PUBLIEE = 'full'

# 2.0.0 : jamais installées par la 2.0.1. Une Standard ou une Full gardent la surveillance de leurs rangées dynamiques
# (Reprendre…) tant que le passage à la version unique n'est pas fait.
ANCIENNES = collections.OrderedDict((f.cle, f) for f in (
    Formule('allegee', 'Allégée', SOCLE, (), False),
    Formule('standard', 'Standard', SOCLE, (), True),
    Formule('full', 'Full', SOCLE + COMPLEMENTS, COMPLEMENTS, True),
))
FORMULES = collections.OrderedDict([(UNIQUE.cle, UNIQUE)] + list(ANCIENNES.items()))


def retenue():
    """Installation notée sur cet appareil : UNIQUE, une formule de la 2.0.0, ou None."""
    try:
        with open(C.FICHIER_FORMULE) as source:
            cle = source.read().strip()
    except OSError:
        return None
    return FORMULES.get(cle)


def a_migrer(formule=None):
    """Appareil installé en 2.0.0 (Allégée, Standard ou Full), pas encore passé à la version unique."""
    formule = retenue() if formule is None else formule
    return formule is not None and formule.cle in ANCIENNES


def retenir(formule):
    os.makedirs(os.path.dirname(C.FICHIER_FORMULE), exist_ok=True)
    provisoire = C.FICHIER_FORMULE + '.tmp'
    with open(provisoire, 'w') as sortie:
        sortie.write(formule.cle)
    os.replace(provisoire, C.FICHIER_FORMULE)


def viser(formule):
    """Interface en train d'être mise en place : si la bascule est interrompue, la reprise (au lancement ou au
    démarrage) la note comme installée une fois la bascule terminée."""
    os.makedirs(os.path.dirname(C.FICHIER_FORMULE), exist_ok=True)
    with open(C.FICHIER_FORMULE + '.visee', 'w') as sortie:
        sortie.write(formule.cle)


def visee():
    """Clé de l'interface en cours de mise en place, ou None."""
    try:
        with open(C.FICHIER_FORMULE + '.visee') as source:
            return source.read().strip() or None
    except OSError:
        return None


def conclure(reussie):
    """Fin de mise en place : l'interface visée devient celle installée (réussie) ou est oubliée. Une visée de la
    2.0.0 (mise en place interrompue avant la mise à jour du script) est conclue comme avant."""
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
