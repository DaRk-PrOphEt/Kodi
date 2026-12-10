# DaRk-PrOphEt 2.0 — distribution, mises à jour signées, publication

Ce document décrit comment la 2.x arrive sur un appareil, comment l'éditeur (DaRk-PrOphEt) publie une nouvelle
version, et ce que la signature protège… ou ne protège pas. Les outils cités sont dans `v2/distribution/`.

## 1. Deux canaux, totalement séparés de la 1.x

| | 1.x (1.17.8, inchangée) | 2.x |
|---|---|---|
| Extensions | `repository.dark-prophet`, `script.dark-prophet` | `repository.dark-prophet2`, `script.dark-prophet2` |
| Catalogue Kodi | `…/main/repo/zips/` | `https://raw.githubusercontent.com/DaRk-PrOphEt/Kodi/main/v2/depot/zips/` |
| Page d'installation | `https://dark-prophet.github.io/Kodi/` | `https://dark-prophet.github.io/Kodi/v2/` |
| Interface (packs) | `packs/` | `v2/packs/af3-<clé>-<version>.zip` + `v2/packs/derniere.json` (signé) |

- **Le script et ses dépendances** passent par le dépôt Kodi : Kodi les met à jour lui-même (mises à jour natives,
  inchangées). Le dépôt 2.x contient aussi, copiés octet pour octet, les dépôts tiers dont le script a besoin
  (`v2/depot/tiers`, origines et empreintes dans `PROVENANCE.json`, contrôle : `provenance.py`, `--amont` à la main).
- **L'interface** (pack Arctic Fuse 3) est téléchargée par le script lui-même, seulement si les
  métadonnées signées `derniere.json` l'annoncent, et seulement si l'archive a exactement la taille et l'empreinte
  SHA-256 signées.
- Le script 2.x **refuse de s'installer** si la 1.x est présente (message : partir d'une installation de Kodi propre) et
  ne supprime jamais rien de la 1.x. Le catalogue de la 1.x n'annonce aucune extension de la 2.x, et inversement
  (contrôlé par la CI) : un appareil en 1.17.8 ne reçoit jamais la 2.0.

### Ordre « script puis interface »

Une nouvelle interface peut demander un script plus récent (`script_min` du pack). Kodi met d'abord le script à
jour de lui-même (en général dans les heures qui suivent la publication, au plus tard au démarrage suivant) ; le
script propose ensuite l'interface. Tant que le script est trop ancien, l'assistant explique comment accélérer
(Extensions > Mes extensions > Programmes > DaRk-PrOphEt > Mettre à jour) et n'installe rien. On publie donc
toujours **dans le même push** le nouveau script (dépôt) et les nouvelles métadonnées : un appareil ne peut pas
recevoir une interface que son script ne sait pas installer.

### 2.0.1 : clés de publication et passage depuis la 2.0.0

- Un script 2.0.0 n'admet dans `derniere.json` que les clés `allegee`, `standard` et `full` (toute autre clé fait
  rejeter le fichier entier) et attend `af3-<clé>-<version>.zip`. L'interface unique est donc publiée sous la clé
  **`full`** (`af3-full-2.0.1.zip`, `script_min` 2.0.1) ; son manifeste dit `unique`, et le script 2.0.1 n'accepte
  que lui (le pack Full 2.0.0 est refusé : « autre formule »).
- `publier.py preparer` recopie telles quelles les entrées `allegee` et `standard` 2.0.0 de la publication en place
  (mêmes noms, mêmes octets, jamais refabriqués) : à garder au moins jusqu'au renouvellement de décembre 2027.
- Ce que voit un appareil encore en 2.0.0 avec le n° 3 : Allégée et Standard, rien de nouveau (leur interface 2.0.0
  reste installable) ; Full, « Kodi doit d'abord mettre DaRk-PrOphEt à jour », sans rien installer. Kodi met ensuite
  le script à jour de lui-même ; la 2.0.1 propose alors le passage à la version unique (une notification, une entrée
  de l'assistant), jamais imposé.
- `NUMERO_MIN` = 3 dans le script 2.0.1 : le n° 3 doit partir **dans le même push** que le script 2.0.1. Si un cache
  de GitHub sert encore le n° 2 quelques minutes, l'appareil répond « pas encore à jour, réessaie dans quelques
  minutes » et ne retient rien. Tant que le n° 3 n'est pas signé, la CI échoue à l'étape « Métadonnées signées »
  (n° inférieur au `NUMERO_MIN` du script) : c'est voulu, la branche ne peut pas être publiée sans lui.
- Compatibilité contrôlée par `test_lot4_distribution.Publication201` avec le code exact de la 2.0.0 publiée
  (`v2/depot/zips/script.dark-prophet2/script.dark-prophet2-2.0.0.zip`).

### Vérification automatique (appareil)

- Au démarrage de Kodi, le service lit un petit fichier (`verification.json`) ; rien d'autre (ni réseau, ni zip, ni
  signature).
- Le service pose une alarme de Kodi pour la prochaine vérification : **10 minutes** après le démarrage si elle est
  due (au plus une fois par semaine ; un jour après un échec ; ou tout de suite après une mise à jour du script par
  Kodi), sinon à son échéance. Après chaque vérification, l'alarme se repose d'elle-même (une semaine après une
  réussite, un jour après un échec) : une box qui reste allumée des semaines vérifie quand même chaque semaine.
- Kodi souvent arrêté : l'alarme est perdue à l'arrêt et reposée au démarrage suivant ; si Kodi ne reste jamais
  allumé 10 minutes, la vérification se fait à l'ouverture de l'assistant (ci-dessous). Box en veille : l'alarme
  attend le réveil (pas de rattrapage multiple).
- Pendant une lecture, l'assistant ouvert, une installation ou une transaction : report de 30 min, 4 fois au plus,
  puis nouvel essai le lendemain. Aucune boucle en cas de panne réseau (une seule requête, 10 s maximum).
- Seules les métadonnées (quelques Ko) sont téléchargées : jamais le pack. Une notification discrète, **une seule
  fois par version**, invite à ouvrir DaRk-PrOphEt ; l'installation se fait quand l'utilisateur le décide
  (« Installer la nouvelle interface (x.y.z) » en tête du menu).
- À l'ouverture de l'assistant, le menu s'affiche **tout de suite**, d'après les dernières métadonnées acceptées
  (aucune attente, même hors ligne). La vérification réseau part dans un script séparé que Kodi lance en parallèle
  (au plus une fois par heure) ; une nouveauté trouvée est signalée par la notification habituelle et apparaît dans
  le menu à l'ouverture suivante.

## 2. Les clés

Ed25519. Deux clés :

- **principale** (`dp-principale-AAAA`) : signe chaque publication ;
- **secours** (`dp-secours-AAAA`) : rangée ailleurs, hors ligne ; sert seulement à remplacer une clé principale
  perdue ou compromise (elle seule peut révoquer, et seulement une clé principale).

Le script accepte des métadonnées signées par **au moins une** clé connue et non révoquée. Les clés publiques sont
écrites dans le script (`dp/constantes.py`, `CLES_PUBLIQUES`). Tant que ce dictionnaire est vide, aucune interface
n'est acceptée (c'est l'état actuel : les clés de production n'existent pas encore).

Règles :

- les clés de production sont créées **par l'éditeur, sur son ordinateur**, jamais sur le NUC, jamais dans la CI,
  jamais par Claude Code ;
- la clé privée ne va jamais sur GitHub, dans la CI, dans une conversation ou dans un journal ; la CI n'a aucune clé ;
- les clés de **test** (`v2/tests/cles_test.py`, graines publiques) ne protègent rien : la CI et
  `generer_depot.py --publication` refusent tout script qui les contient.

### Créer les clés (une fois)

Prérequis : Python 3.8+ et OpenSSL 3, pas 1.1.1 (macOS : `brew install openssl@3` ; LibreSSL ne sait pas signer en Ed25519).
Seul `v2/distribution/signer.py` est nécessaire sur l'ordinateur de l'éditeur.

1. S'entraîner : `python3 signer.py essai` (clé jetable, rien n'est gardé).
2. `python3 signer.py creer principale <dossier-principale>` : phrase de passe demandée deux fois (16 caractères au
   moins ; plusieurs mots au hasard). Fichier chiffré (PKCS#8, AES-256, PBKDF2-SHA512 à 1 000 000 d'itérations),
   droits 0600.
3. `python3 signer.py creer secours <dossier-secours>` : **autre** phrase de passe, **autre** support.
4. Sauvegardes hors ligne : copier chaque fichier chiffré sur deux supports (par exemple deux clés USB rangées à deux
   endroits différents) ; noter chaque phrase de passe sur papier, rangée séparément de son fichier.
5. Vérifier la récupération : depuis une sauvegarde, `python3 signer.py publique <cle.pem>` doit redonner la même clé
   publique (cela prouve que fichier et phrase de passe vont ensemble).
6. Transmettre les **clés publiques** (elles n'ont rien de secret) : elles sont ajoutées à `CLES_PUBLIQUES` sous la
   forme `{'dp-principale-2026': ('principale', '<hex>'), 'dp-secours-2026': ('secours', '<hex>')}`, puis
   `generer_depot.py --publication` doit passer.

## 3. Publier une version (toujours avec l'accord explicite de l'éditeur)

Rien n'est publié par la CI : la mise en ligne est un push sur `main`, fait à la main.

1. **Préparer** (NUC ou ordinateur, sans clé) :
   - nouvelle interface : `python3 v2/generateur/generer.py` avec une nouvelle `VERSION_PACK` (un pack publié n'est
     jamais remplacé : refus sans `--remplacer`) ;
   - nouveau script : version de `v2/script.dark-prophet2/addon.xml`, puis `python3 v2/distribution/generer_depot.py` ;
   - `python3 v2/distribution/publier.py preparer` : écrit `v2/distribution/a-signer.json` (jamais suivi par git) et
     affiche son SHA-256. Numéro de publication = précédent + 1 ; validité 365 jours par défaut.
2. **Signer** (ordinateur de l'éditeur, hors ligne si possible) : copier `a-signer.json` et contrôler son SHA-256 à
   l'écran, puis
   `python3 signer.py signer a-signer.json <cle-principale.pem> dp-principale-AAAA -o derniere.json`.
   La phrase de passe est tapée dans l'outil, sans écho, et passée à OpenSSL par un tube.
3. **Recevoir** : `python3 v2/distribution/publier.py recevoir derniere.json` (signature par les clés du script,
   règles du script lui-même, archives identiques, cohérence script/packs) → `v2/packs/derniere.json`.
4. **Contrôler** : `v2/tests/tout.sh`, `generer_depot.py --verifier --publication`, `controles.py`.
5. **Pousser** (accord explicite) : un seul commit contenant archives, dépôt et métadonnées.
6. **Contrôle final en ligne** : `python3 v2/distribution/publier.py verifier --distant
   https://raw.githubusercontent.com/DaRk-PrOphEt/Kodi/main/v2/packs/` (après la durée du cache, voir § 4).

Ordre garanti : les archives et les fonds d'écran sont des fichiers **nouveaux et immuables**
(`af3-full-2.0.2.zip`… ; un fond modifié doit changer de nom, `preparer` le refuse sinon) ; l'ancien
`derniere.json` n'annonce que d'anciens fichiers, toujours présents. Il n'existe donc aucun moment où les
métadonnées annoncent un fichier absent. Dans le dépôt Kodi, `generer_depot.py` garde les 3 dernières versions de
chaque extension.

**Anciens packs** : `python3 v2/distribution/publier.py anciens` liste ceux qu'on peut retirer (plus de 3 versions
de retard **et** annoncés ni par la publication locale ni par celle en ligne, lue au moment de la commande). Rien
n'est supprimé sans `--supprimer` **et** une confirmation tapée (« oui ») ; la suppression part ensuite avec la
publication suivante (commit).

### Renouveler avant l'expiration (une fois par an, 3 commandes)

Les métadonnées valent 365 jours. La CI tourne chaque lundi, même sans push, et **échoue** à partir de 60 jours
avant l'expiration (GitHub envoie alors un courriel). Pour renouveler, sans rien changer d'autre :

1. `python3 v2/distribution/publier.py renouveler` (mêmes packs, mêmes fonds, numéro suivant, nouvelles dates ;
   refuse si autre chose a changé) ;
2. sur l'ordinateur de l'éditeur : `python3 signer.py signer a-signer.json <cle-principale.pem> dp-principale-AAAA -o derniere.json` ;
3. `python3 v2/distribution/publier.py recevoir derniere.json`, puis push (accord explicite) et contrôle en ligne.

Des métadonnées expirées bloquent l'**installation** d'une interface, jamais l'utilisation de Kodi.

### CI

Elle tourne sur chaque push, chaque **pull request** (avant fusion) et chaque lundi. Sur `main` et sur toute pull
request vers `main`, elle exige aussi que le script contienne les clés de l'éditeur. La référence d'intégrité de la
1.17.8 (`reference-1x.json`) est elle-même protégée par son empreinte écrite dans `controles.py` : la changer
demande deux gestes volontaires, aucun outil ni test ne peut le faire seul.

## 4. Cache des serveurs de GitHub

Constaté le 02/12/2026 : `raw.githubusercontent.com` sert avec `Cache-Control: max-age=300` (5 min), GitHub Pages
avec `max-age=600` (10 min). Pendant ces minutes, un appareil peut lire l'ancien `derniere.json` : sans danger
(il annonce d'anciennes archives toujours présentes). Le contrôle final se fait donc 10 minutes après le push.

Cohérence : la signature est **dans** `derniere.json` (un seul fichier : contenu et signature ne peuvent pas venir de
deux versions différentes). Si un serveur de GitHub sert déjà le nouveau `derniere.json` alors qu'un autre ne sert
pas encore la nouvelle archive, l'appareil reçoit une erreur ou un fichier d'une autre taille : refus propre
(« relance plus tard »), rien n'est modifié, et l'essai suivant réussit.
GitHub Pages construit le site avec Jekyll : aucun fichier de `v2/` ne doit commencer par `_` ni contenir de
balise Liquid (la CI le contrôle), sinon la construction échoue… y compris la page de la 1.x.

## 5. Anti-retour arrière

L'appareil garde dans `confiance.json` (écriture atomique) le numéro et l'empreinte de la dernière publication
acceptée. Il refuse un numéro inférieur (rejeu d'anciennes métadonnées valides) et un contenu différent sous le même
numéro. `NUMERO_MIN` (script) fixe un plancher même après effacement des données. Un numéro plus de 1 000 au-dessus
du dernier accepté est refusé s'il n'est signé que par la clé principale : une clé principale volée ne fait avancer
les appareils que de 1 000 à la fois. La clé de secours n'a pas cette limite : même après plusieurs sauts
malveillants successifs, elle repasse au-dessus en une publication (en révoquant la principale). Une mise à jour
interrompue peut être relancée : l'acceptation des métadonnées ne vaut pas installation (« dernière version connue » et
« version installée » sont distinctes).

## 6. Perte ou compromission d'une clé

- **Clé principale perdue** (fichier ou phrase) : créer une nouvelle clé (`python3 signer.py creer principale
  <dossier> 2` donne `dp-principale-<année>-2` si l'année est la même), publier un script dont
  `CLES_PUBLIQUES` contient la nouvelle clé ; ce script passe par le dépôt Kodi, donc arrive sans signature de pack.
  Les métadonnées suivantes sont signées par la nouvelle clé.
- **Clé principale compromise** : publier des métadonnées signées par la **clé de secours** avec
  `publier.py preparer --revoquer dp-principale-AAAA` (révocation mémorisée par chaque appareil qui les lit), et un
  script qui retire la clé et ajoute sa **clé publique** (hex) à `CLES_REVOQUEES`. `publier.py recevoir` refuse une
  révocation qui ne serait pas signée par la clé de secours (les appareils l'ignoreraient). Les appareils retiennent
  la clé publique révoquée, pas son nom : une clé neuve qui reprendrait le même nom n'est pas touchée.
- **Clé de secours perdue** : en créer une autre, publier un script qui la remplace (le faire tant que la principale
  est saine).

Limite : un appareil resté sur un ancien script et qui n'a jamais lu la révocation fait toujours confiance à
l'ancienne clé. Le script se met à jour par Kodi (non signé par nos clés), c'est le chemin normal de la révocation.

## 7. Ce que la signature protège, et ce qu'elle ne protège pas

Protège : une archive d'interface ou un fond d'écran modifié, tronqué ou remplacé sur GitHub, en transit ou dans un
cache ; des
métadonnées falsifiées ; le rejeu d'une ancienne publication ; une interface prévue pour une autre formule ou pour
un script plus récent.

Ne protège pas :

- **le script lui-même** et le dépôt Kodi : Kodi installe et met à jour les extensions sans vérifier nos signatures.
  Qui peut pousser sur `main` peut publier un script modifié (d'où les recommandations du § 8) ;
- l'installation initiale : la page d'installation et le zip du dépôt viennent de GitHub Pages, en HTTPS ;
- les **dépendances tierces** (Arctic Fuse 3, Skin Variables, TMDb Helper, alkoFlix…) : elles viennent des dépôts de
  leurs auteurs et Kodi les met à jour lui-même ; le script ne peut pas bloquer ces mises à jour. La liste `bloques`
  des métadonnées sert seulement à **ne pas installer une nouvelle interface** à côté d'une version connue pour poser
  problème (au plus 120 jours) ; ce n'est pas une protection ;
- un appareil dont l'horloge est très fausse (une date trop ancienne fait accepter des métadonnées expirées, une
  date trop récente les fait refuser) ou dont les données de Kodi ont été effacées (retour au plancher `NUMERO_MIN`).

## 8. Sécuriser le compte GitHub et protéger `main` (à faire par l'éditeur, 15 minutes)

Rien n'a été modifié dans les réglages GitHub. Pas à pas, depuis github.com connecté au compte DaRk-PrOphEt :

1. **Double authentification** : photo de profil > Settings > Password and authentication > Two-factor
   authentication > Enable. Choisir une application d'authentification (ou une clé de sécurité), **pas les SMS**.
   Télécharger les codes de secours et les ranger hors ligne (papier), séparément du téléphone.
2. **Nettoyage des accès** : Settings > Sessions (fermer les sessions inconnues), SSH and GPG keys (retirer les clés
   inconnues), Developer settings > Personal access tokens (supprimer les jetons inutiles ; les autres : durée
   limitée, dépôt Kodi seulement), Applications (révoquer les applications inconnues).
3. **Protéger `main`** : dépôt Kodi > Settings > Rules > Rulesets > New branch ruleset. Nom « main », Enforcement
   « Active », Target branches « Include default branch ». Cocher : Restrict deletions, Block force pushes,
   Require linear history. Plus tard, quand la 2.0 sera fusionnée : Require status checks to pass > « controles »
   (la CI v2). Create.
4. **Actions** : dépôt > Settings > Actions > General > Workflow permissions : « Read repository contents and
   packages permissions » ; décocher « Allow GitHub Actions to create and approve pull requests ».
5. **Pages** : dépôt > Settings > Pages : source « Deploy from a branch », `main` / `(root)`, « Enforce HTTPS » coché.
6. Facultatif : Settings > Code security > Dependabot version updates pour les actions (proposera les mises à jour
   des empreintes épinglées ; à relire avant d'accepter).

## 9. Installation (appareil neuf, par exemple Homatics)

1. Kodi 21.3 propre. Paramètres > Système > Extensions > Sources inconnues : activé.
2. Paramètres > Gestionnaire de fichiers > Ajouter une source : `https://dark-prophet.github.io/Kodi/v2/`.
3. Extensions > Installer depuis un fichier zip > cette source > `repository.dark-prophet2-x.y.z.zip`.
4. Extensions > Installer depuis un dépôt > DaRk-PrOphEt 2 Repo > Programmes > DaRk-PrOphEt.
5. Ouvrir DaRk-PrOphEt > Installer DaRk-PrOphEt (une seule installation, aucun choix).
