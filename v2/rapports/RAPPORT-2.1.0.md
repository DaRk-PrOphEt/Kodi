# DaRk-PrOphEt 2.1.0 — Validation locale

La première installation propose Classique par défaut et Jaquettes en option. Le menu
Présentation de l’assistant permet de changer de mode à tout moment hors lecture.
La mise à jour du script depuis la 2.0.3 conserve la présentation classique et le pack 2.0.3.

## Contrôles effectués

- 361 tests réussis dans 13 suites automatisées.
- ZIP du script reproductible et catalogue vérifié. Les archives antérieures restent intactes.
- Sur Kodi 21.3 LibreELEC, la mise à jour automatique depuis la 2.0.3 du banc a conservé
  les rangées classiques et Arctic Fuse 3.
- Deux simulations de première installation avec dépendances déjà présentes, marqueurs
  d’installation absents et dépôt isolé utilisant des métadonnées de test. Classique était
  présélectionné. Films, Séries et Dessins animés ont respectivement 1, 1 et 2 rangées
  en Classique, puis 2, 2 et 3 avec Jaquettes sur le second profil.
- Lors de l’essai de réversibilité, les 32 fichiers de raccourcis ont retrouvé un contenu
  JSON équivalent à celui du profil initial.

## Vérifications restantes

Contrôler sur Android TV et Windows la première installation avec téléchargement des
dépendances, la lisibilité à distance, la navigation à la télécommande, la lecture,
les favoris, les comptes et les points de reprise. Les mesures de mémoire sur LibreELEC
ne prédisent pas celles des boîtiers.

La publication exige les métadonnées de production n° 6 signées et le contrôle
GitHub Actions `controles` réussi sur le dernier commit de la demande de fusion.
