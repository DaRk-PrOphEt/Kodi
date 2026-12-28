# DaRk-PrOphEt 2.1.1 — Validation locale

Les deux présentations proposent sept raccourcis Films par diffuseur. Sur une installation
existante, choisir **Actualiser l’accueil • Diffuseurs** dans l’assistant pour conserver
la présentation actuelle. Le pack 2.0.3 reste inchangé.

En mode Jaquettes, l’accueil présente les tendances Films et Séries. Les rubriques Films
et Séries gardent les derniers ajouts. Dessins animés propose deux rangées de tendances.
Après dix affiches au maximum, **Voir plus** ouvre le catalogue depuis sa première page.

## Contrôles locaux

Les 366 tests des 13 suites ont réussi. Le dépôt correspond aux sources, y compris les
sept logos et la tuile Voir plus. Les archives antérieures sont conservées, dont le ZIP
2.0.0 utilisé pour le test de compatibilité.

## Banc LibreELEC, Kodi 21.3

Temps moyens depuis le lancement du banc, sur deux passages par configuration.

| Configuration | Première navigation réussie | Deux listes remplies |
|---|---:|---:|
| Première reconstruction de l’accueil | 13,4 s | 34,7 s |
| Reconstruction avec préchargement expérimental | 14,1 s | 37,0 s |
| Redémarrage, listes en cache | 17,0 s | 17,2 s |
| Redémarrage, listes expirées | 14,2 s | 21,8 s |

Le préchargement expérimental a été écarté. La mesure compte les éléments des rangées.
Le délai de rendu de chaque image reste à vérifier. Seule la validité du cache des
listes a été contrôlée, d’autres caches pouvaient déjà contenir des données.

## Avant diffusion

Les métadonnées n° 7 signées par l’éditeur correspondent exactement au contenu préparé.
Le contrôle GitHub Actions `controles` doit réussir sur le dernier commit de la demande de fusion.
La navigation, le rendu et les performances sur Android TV et Windows restent à confirmer.
