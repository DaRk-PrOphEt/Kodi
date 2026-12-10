# DaRk-PrOphEt 2.0 — rapport final du lot 6 (recette sur banc)

**Décision de l'éditeur (09/12/2026) :** lot 6 validé sur le banc NUC au commit `8ac7369`. Passage autorisé à la
préparation de la candidate Homatics. La mise en production sera décidée après les essais sur la box.

| | |
|---|---|
| Commit testé au banc | `8ac7369` |
| Commit de la candidate Homatics | `3c56fc6` (voir § 6) ; CI corrigée en `8532dbc` (§ 7) |
| Banc | NUC, LibreELEC Kodi 21.3 Omega isolé, écran virtuel, rendu logiciel |
| Habillage | Arctic Fuse 3 **3.7.1** (paru le 08/12), Skin Variables 2.3.17, TMDb Helper 6.22.8 |
| Tests automatiques | 274 tests sur 11 fichiers, tous OK, plus tous les contrôles de la CI (§ 7) |
| La 1.x | `main` inchangée (1.17.8), aucune adresse de la 2.0 ne la touche |

Les chiffres de mémoire et de vitesse valent pour le NUC, pas pour Android.

## 1. Recommandation

- **Prêt pour les essais sur la Homatics**, avec la candidate privée signée par les clés de l'éditeur.
- **Pas encore prêt pour la production.** Il manque le retour des essais Android (jamais testé), puis la décision
  de l'éditeur, et la sécurisation du compte GitHub (DISTRIBUTION.md § 8).

## 2. Résultats sur le NUC

| Domaine | Résultat |
|---|---|
| Installations neuves depuis un Kodi vierge | 3 formules sur 3 ; aucune archive restante ; une seule vérification de mise à jour par démarrage (~67 s) |
| Démarrages à froid | 30 sur 30 ; accueil en 6,55 à 6,95 s (médiane), 7,9 s au pire |
| Fonctions (3 formules) | rubriques, recherche, favoris, reprise, TV & Replay (75 directs, 40 replays), lecture film et épisode, Options, Nettoyer Kodi, réinitialisation, réinstallation |
| Longue durée (20 parcours + 90 min de repos, par formule) | 60 parcours sur 60, aucun plantage, mémoire stable ou en baisse au repos |
| Mises à jour | 26 cas sur 26 conformes, données conservées |
| Changements de formule | 6 sur 6, données personnelles conservées |
| Dépendances | 5 cas sur 5 conformes (§ 4) |

### Installation et mémoire

| Formule | Installation | Disque (pic → final) | Démarrage (médiane / pire) | Mémoire à l'accueil | Ouverture de l'assistant |
|---|---|---|---|---|---|
| Allégée | 4 min 27 | 636 → 404 Mo | 6,95 / 7,8 s | 332 à 334 Mo | 0,28 s |
| Standard | 4 min 20 | 636 → 419 Mo | 6,55 / 7,2 s | 409 à 423 Mo | 0,31 s |
| Full | 5 min 21 | 657 → 431 Mo | 6,7 / 7,9 s | 416 à 445 Mo | 0,28 s |

### Longue durée (mémoire réelle de Kodi, PSS)

| Formule | Accueil | Après 10 parcours | Après 20 parcours | Après 90 min de repos | Lot 5 (20 parcours / repos) |
|---|---|---|---|---|---|
| Allégée | 358 Mo | 512 Mo | 557 Mo | 567 Mo | 595 / 598 Mo |
| Standard | 437 Mo | 1 199 Mo | 1 267 Mo | 1 245 Mo | 1 285 / 1 286 Mo |
| Full | 490 Mo | 1 233 Mo | 1 353 Mo | 1 292 Mo | 1 348 / 1 317 Mo |

La hausse vient du cache d'images d'Arctic Fuse 3. Elle ne continue pas au repos : ce n'est pas une fuite. Les
lectures de 60 s de cet essai n'ont pas démarré (0 sur 4), comme au lot 5 : c'est une limite de l'outil de longue
durée, les lectures passent dans les tests fonctionnels.

## 3. Mises à jour (26 cas)

- **Doivent réussir :** pack seul, script seul, mise à jour combinée, version 2.0.2, et un pack seul depuis le script 2.0.0 d'origine.
- **Réseau ou fichier en défaut :** réseau coupé, téléchargement interrompu, pack tronqué, métadonnées falsifiées, métadonnées expirées.
- **Publications refusées :** clé inconnue, pack incompatible (deux variantes), pack d'une autre formule, retour arrière, même numéro avec un autre contenu, pack qui demande un script plus récent.
- **Pannes de l'appareil :** disque plein, panne de bascule, arrêt brutal pendant l'installation.
- **Autres :** changement de formule par une mise à jour, version d'Arctic Fuse 3 signalée à problème, isolation de la 1.x, pic de stockage pendant une mise à jour (448 → 415 Mo).

Dans tous les cas, les comptes, favoris, reprises et réglages sont conservés. Signature vérifiée en 89 ms la
première fois, puis en 12 ms.

## 4. Dépendances

- Mise à jour d'Arctic Fuse 3 par Kodi lui-même, de 3.6.2 vers 3.7.1 : réglages et interface intacts.
- Facultative inaccessible (TheIntroDB) : la Full s'installe sans elle.
- Obligatoire inaccessible (Arctic Fuse 3) : message clair, rien n'est modifié.
- Version signalée à problème dans les métadonnées (Arctic Fuse 3 3.7.1) : mise à jour refusée avec un message clair, rien n'est modifié.
- La campagne du matin (AF3 3.6.3) et celle du soir (3.7.1) donnent les mêmes résultats.
- Les mises à jour automatiques de Kodi ne sont jamais désactivées chez l'utilisateur.

## 5. Défauts corrigés pendant le lot 6

| Commit | Défaut | Correction |
|---|---|---|
| `8ac7369` | Après un échec de mise à jour, Kodi restait figé sur l'écran de démarrage d'Arctic Fuse 3 (défaut introduit au lot 5) | Le message attend la fermeture de cet écran (20 s au plus) ; vérifié au banc en échec et en réussite |
| `492d34c` | Archives de dépendances en « +matrix » non retirées (Kodi remplace le « + » par une espace) : 3,5 Mo perdus | Noms reconnus et archives retirées |
| `b38f86f` | Fichiers provisoires pouvant s'accumuler après un arrêt brutal ; fichier provisoire laissé si l'écriture échoue | Retirés à l'écriture suivante, et en cas d'échec |
| `6f484c4` | Stockage plein pendant une action du menu : erreur technique affichée | Message clair ; fichier provisoire propre à chaque écriture ; licence GPL-2.0 jointe aux deux logos dérivés de Catch-up TV ; clés révoquées comparées sans tenir compte des majuscules |

Une relecture indépendante a été faite sur le code final, puis sur le dernier correctif : rien de bloquant.

## 6. Candidate Homatics (`3c56fc6`)

Changements depuis `8ac7369` :

- `dp/constantes.py` : `CLES_PUBLIQUES` contient les deux **clés publiques** de vérification de l'éditeur,
  `dp-principale-2026` et `dp-secours-2026`. Aucune clé de test (`generer_depot.py --verifier --publication` passe).
- `tests/test_lot4_distribution.py` : le test « clé de test en majuscules refusée » ne dépend plus du contenu actuel de `CLES_PUBLIQUES`.
- Dépôt 2.x régénéré (zip du script).

Les clés privées restent hors du dépôt : elles ne figurent ni dans GitHub, ni dans les archives, ni dans les
journaux (recherche faite dans le dépôt, l'atelier et les journaux de session). La candidate privée est construite
depuis ce commit exact, avec un seul changement : les adresses du dépôt Kodi et des packs pointent vers le NUC sur
le réseau local. Ses métadonnées sont signées par la clé principale (publication n° 1, valable jusqu'au 09/12/2027).

**À retenir pour la production :** la box retiendra le n° 1 de la candidate. La première publication publique
devra reprendre ces métadonnées à l'identique, ou porter le n° 2.

## 7. CI

Le workflow `v2` refait sur GitHub ce qui a été vérifié en local sur `8ac7369` puis sur `3c56fc6` :

- analyse du code (pyflakes) et 274 tests ;
- packs et dépôt 2.x reproductibles ;
- métadonnées signées ;
- isolation 1.x / 2.x, absence de secrets et de clés de test ;
- outil de signature.

**Défaut trouvé à la première exécution sur GitHub :** l'intitulé d'une étape contenait « ) : » sans guillemets.
GitHub refusait donc tout le fichier, et aucune vérification n'avait jamais tourné sur GitHub pour la 2.0. C'est
corrigé dans `8532dbc`, qui ne touche que `.github/workflows/v2.yml` : ni le code ni la candidate ne changent.

Les liens des exécutions sont dans la pull request. `8ac7369` n'ayant jamais été envoyé seul, sa CI n'a tourné
qu'en local. Le seul écart avec `3c56fc6` est décrit au § 6.

## 8. Points à vérifier sur Android (Homatics)

- **Mémoire :** la Standard et la Full dépassent 1,2 Go sur le NUC après une longue utilisation. C'est le point
  principal sur une box qui en a moins.
- **Écran de démarrage d'Arctic Fuse 3 :** l'attente du correctif `8ac7369` est limitée à 20 s. Si la box est assez
  lente pour la dépasser, Kodi pourrait de nouveau rester figé sur cet écran après un échec de mise à jour. Ce n'est
  pas démontré, donc le code n'a pas été modifié. Si ça arrive, on passera à 60 s.
- Vitesse de démarrage, télécommande, lecture réelle, retour depuis la veille.
- Kodi 22 est en version de test : ne pas le laisser s'installer sur la box.

## 9. Fiche d'essai Homatics (à suivre depuis l'iPhone)

Avant de commencer : Kodi 21.3 installé proprement (procédure privée), le NUC prêt à servir la candidate, et
l'adresse de la source reçue en message privé. Noter l'heure à chaque étape.

**1. Installation de la Standard**
- [ ] Extensions > Installer depuis un fichier zip > la source de l'essai > `repository.dark-prophet2-2.0.0.zip`.
- [ ] Installer depuis un dépôt > DaRk-PrOphEt 2 Repo > Programmes > DaRk-PrOphEt.
- [ ] Ouvrir DaRk-PrOphEt > Installer DaRk-PrOphEt > **Standard**. Attendre le message « C'est installé » (4 à 7 min au banc, peut-être plus).
- [ ] Noter la durée totale et tout message inattendu.

**2. Premier démarrage**
- [ ] Quitter Kodi, puis le relancer.
- [ ] Noter le temps jusqu'à l'accueil complet, avec la mise en avant et le bouton Lire.

**3. Navigation et lecture**
- [ ] Ouvrir chaque rubrique : Films, Séries, Dessins animés, TV & Replay, Documentaires, Spectacles, Autres.
- [ ] Rechercher un titre.
- [ ] Lire un film quelques minutes, l'arrêter, vérifier que la reprise est proposée.
- [ ] Lire une chaîne en direct dans TV & Replay.
- [ ] Ajouter un favori.

**4. Utilisation prolongée (une soirée)**
- [ ] Utiliser normalement pendant au moins 2 heures.
- [ ] Noter tout ralentissement : heure, rubrique, ce qui était à l'écran.

**5. Redémarrage**
- [ ] Éteindre complètement la box, puis la rallumer, et lancer Kodi.
- [ ] Vérifier que l'accueil s'affiche, que le favori et la reprise sont toujours là.
- [ ] Recommencer quelques fois, en notant chaque blocage.

**Si Kodi revient à l'accueil Android (plantage)**
- Noter l'heure, la formule, la dernière action et l'écran au moment du plantage (photo si possible).
- Relancer Kodi **une seule fois**, puis récupérer le journal **avant** de le relancer une deuxième fois :
  le journal du plantage s'appelle alors `kodi.old.log` (dossier `special://logpath/`). Un deuxième
  redémarrage l'écrase.

**Si Kodi reste figé sur l'écran Arctic Fuse 3**
- Attendre 2 minutes en notant le temps exact, puis prendre une photo de l'écran.
- Noter ce qui s'est passé juste avant : mise à jour, message, changement de formule, premier démarrage.
- Forcer l'arrêt : Paramètres Android > Applications > Kodi > Forcer l'arrêt. Relancer Kodi une seule fois,
  puis récupérer `kodi.old.log` comme ci-dessus.

**Récupérer le journal**
- Le plus privé : copier `kodi.log` et `kodi.old.log` sur une clé USB depuis le gestionnaire de fichiers de Kodi.
- Le plus simple : l'extension « Kodi Logfile Uploader ». Attention : le lien rend le journal lisible par
  quiconque l'a.
