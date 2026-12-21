# -*- coding: utf-8 -*-
# Service lancé par Kodi au démarrage : termine une mise en place interrompue (quand c'est sans risque), retire
# les archives d'installation anciennes, programme (au plus une fois par semaine, sans réseau à ce moment) la
# vérification des mises à jour de l'interface, puis rafraîchit les rangées de reprise et de favoris quand leur contenu
# change (Standard et Full de la 2.0.0 seulement, tant qu'elles ne sont pas passées à la version unique). N'importe
# ni l'interface graphique ni l'installation.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', 'lib'))

from dp import kodi  # noqa: E402

with kodi.chrono('service : imports'):
    from dp import constantes as C, formules, stockage, transactions  # noqa: E402

if transactions.transaction_en_attente(C.ADDON_DATA):
    from dp import packs
    packs.reprendre_au_demarrage()
with kodi.chrono('service : archives anciennes'):
    stockage.nettoyer_paquets()
with kodi.chrono('service : mises à jour'):
    from dp import verification  # noqa: E402
    formule = formules.retenue()
    verification.programmer(formule)

# Kodi garde l'alarme après la fin du service. L'interface unique n'a aucune rangée dynamique.
if formule != formules.UNIQUE:
    from dp import listes
    listes.surveiller(formules.retenue)
