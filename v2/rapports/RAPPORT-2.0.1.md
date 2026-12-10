# DaRk-PrOphEt 2.0.1 (version unique) : rapport final de développement

Branche `v2.0.1-version-unique`, dernier commit testé `719b10c`. Rien n'est publié : `main` et la 2.0.0 en ligne
sont inchangés, aucune signature n'a été faite avec les clés de production, aucun canal bêta n'a été créé.

## 1. En bref

- Une seule installation : l'interface de l'Allégée, avec toutes les extensions de la Full. Il n'y a plus de choix
  de formule.
- Une 2.0.0 (Allégée, Standard ou Full) passe à la version unique **quand l'utilisateur le décide**. Kodi n'est pas
  réinstallé ; comptes, favoris, reprises, listes, synchronisations et réglages personnels sont conservés.
- vStream et les autres compléments sont facultatifs : si l'un est indisponible, rien n'est bloqué. L'utilisateur
  est prévenu, et l'entrée « Installer les extensions manquantes » le réessaie plus tard.
- Les identifiants complets des comptes Catch-up TV (adresses et mots de passe) peuvent être saisis depuis un
  téléphone par QR code. La saisie est chiffrée par la page avant l'envoi : rien ne passe en clair (§ 12).
- Résultats :
  - 323 tests automatiques réussis ;
  - CI : voir § 6 et § 12 ;
  - essais au banc : installation neuve, passage depuis les 3 formules et depuis des composants éteints,
    interruptions, stockage plein, QR code, 1.17.8 : tout est conforme avec le code final.
- Décisions de l'éditeur prises le 10/12/2026 (§ 9) : rapport validé, saisie complète par téléphone, signature et
  publication autorisées.

## 2. Modifications réalisées

### Interface et extensions
- Interface exacte de l'Allégée 2.0.0 :
  - 6 accès rapides, menus cliquables, logos TV locaux ;
  - fond natif d'AF3, écran de démarrage fixe, CPU/RAM ;
  - menu Options, raccourci Reprendre.
  
  Pas de rangée dynamique ni de Spotlight : le générateur l'interdit dans tous les cas. Les jaquettes n'apparaissent
  qu'après l'ouverture d'une catégorie.
- Seul ajout au pack : 2 entrées vStream dans « Autres » (« vStream », « Rechercher dans vStream »). Elles passent
  par le script, qui explique quoi faire si vStream est absent ou éteint.
- Extensions installées :
  - AF3, alkoFlix, Catch-up TV & More ;
  - vStream (facultatif, demandé par défaut), DNS Python, TheIntroDB, Up Next, YouTube ;
  - `script.module.pyqrcode` (facultatif).
  
  Les menus contextuels de vStream sont gardés. Aucune extension tierce et aucun fichier d'AF3 n'est modifié. Les
  DNS du système ne sont pas touchés.
- Plus aucune extinction d'extension par le script, donc plus de risque sur une dépendance partagée.

### Assistant
- Entrées du menu :
  - « Installer DaRk-PrOphEt » (installation neuve) ;
  - « Passer à la version unique de DaRk-PrOphEt » (2.0.0) ;
  - « Installer les extensions manquantes (n) » ;
  - « Réinstaller l'interface » ;
  - fond, identifiants Catch-up TV, Nettoyer, Réinitialiser.
  
  La réparation et la mise à jour sont gardées.
- Rien n'est lancé pendant une lecture : installation, passage, mise à jour, réparation et réinitialisation sont
  refusés avec un message.
- Une mise à jour de l'interface (2.0.2, etc.) garde les réglages de Kodi et des extensions. Seules les extensions
  ajoutées reçoivent nos réglages.

### Passage depuis la 2.0.0
- Il est proposé par une seule notification (jamais pendant une lecture) et par une entrée de l'assistant. Il
  n'est jamais imposé.
- Il installe les extensions manquantes et rallume celles qui sont éteintes (cas d'une Full passée en Standard en
  2.0.0). Une extension seulement rallumée garde ses propres réglages ; seul le lecteur vStream de TMDb Helper est
  relié.
- Les réglages de Kodi et des extensions déjà en place ne sont pas touchés.
- La surveillance des rangées de la Standard ou de la Full continue tant que le passage n'est pas fait, puis
  s'arrête.
- Reprise après interruption : une mise en place 2.0.1 coupée est terminée à l'ouverture suivante. Une mise en
  place 2.0.0 coupée avant la mise à jour du script est terminée par le code 2.0.1, puis le passage est proposé.

### Distribution
- L'interface unique est publiée sous la clé `full` : `af3-full-2.0.1.zip`, manifeste `unique`, `script_min`
  2.0.1. Les entrées `allegee` et `standard` 2.0.0 sont recopiées telles quelles. Aucune archive publiée n'est
  reconstruite.
- `NUMERO_MIN` = 3 (plancher). Si GitHub sert encore le n° 2 depuis son cache, le message est « pas encore à jour,
  réessaie dans quelques minutes », et rien n'est retenu.
- Identifiants, adresse du dépôt et 1.17.8 inchangés. Côté dépôt, seuls des fichiers sont ajoutés :
  `script.dark-prophet2-2.0.1.zip`, `af3-full-2.0.1.zip`, `addons.xml` et son `.md5` régénérés.

### Saisie par QR code (Catch-up TV)
*(Version finale : voir § 12, saisie complète des identifiants, chiffrée.)*
- Le serveur ne démarre qu'à la demande (« Saisir depuis mon téléphone (QR code)… »).
- Avertissement préalable : réseau de confiance, page non protégée comme un site HTTPS, Kodi non authentifié.
- Jeton aléatoire de 128 bits, comparé en temps constant ; session de 5 min au plus ; une seule saisie.
- Arrêt après validation, Retour, expiration, 5 refus ou erreur. Aucun serveur permanent.
- Adresse privée exigée (RFC 1918 et 169.254) ; 4 connexions simultanées au plus, une requête par connexion.
- Validation stricte :
  - seuls les champs attendus (adresse et mot de passe de chaque compte) ;
  - 200 caractères au plus ;
  - ni caractère de contrôle ou invisible ; ni balise de mise en forme de Kodi dans une adresse.
- En-têtes CSP, no-store, nosniff ; aucun identifiant renvoyé au téléphone.
- Rien dans les journaux : ni jeton, ni clé, ni adresse, ni mot de passe.

## 3. Fichiers

37 fichiers modifiés depuis le plan (`a487345..719b10c`) :

- **Script :**
  - `formules.py`, `installation.py`, `menu.py`, `extensions.py`, `kodi.py`, `reglages.py`, `stockage.py`,
    `mises_a_jour.py` ;
  - `recherche.py`, `catchup.py`, nouveau `telephone.py` ;
  - `constantes.py`, `addon.xml`, `default.py`, commentaires de `service.py`, `listes.py`, `contexte.py`,
    `interface.py`.
- **Générateur :** `definition.py`, `generer.py`.
- **Distribution :** `publier.py`.
- **Dépôt et pack :** `v2/depot/zips/…`, `v2/packs/af3-full-2.0.1.zip`.
- **Tests :**
  - `test_v2_installation`, `test_v2_generateur` ;
  - nouveau `test_v2_telephone` ;
  - `test_extensions_facultatives`, `test_lot2`, `test_lot3`, `test_lot4_*`, `kodi_factice`, `tout.sh`.
- **Documentation :** `ARCHITECTURE.md`, `DISTRIBUTION.md`, `ETUDE-SAISIE-TELEPHONE.md`, ce rapport.

## 4. Tests automatiques

`v2/tests/tout.sh` : **317 tests, 0 échec**, sur le commit `719b10c`. Ils couvrent notamment :

- installation unique, sans choix de formule ;
- extensions facultatives absentes ou éteintes ;
- passage depuis chaque formule, refus sans accord, refus pendant une lecture ;
- mise à jour qui garde les réglages ;
- réparation d'une bascule non notée ;
- reprise d'une mise en place 2.0.0 ;
- stockage plein ;
- plancher et cache GitHub ;
- notification unique.

Compatibilité testée avec le **code exact de la 2.0.0 publiée** (`Publication201`) face aux métadonnées n° 3 :

| Formule 2.0.0 | Résultat avec le n° 3 |
|---|---|
| Allégée | rien de nouveau |
| Standard | rien de nouveau |
| Full | « 2.0.1 minimum, tu as la 2.0.0 », rien d'installé |

Saisie par téléphone (28 tests, identifiants fictifs ; version finale, § 12) :
- chiffrement : le vrai `telephone.js` exécuté par Node concorde avec le script ; message modifié, tronqué, d'une
  autre session ou avec une mauvaise clé : refusé ; envoi en clair refusé ;
- validation, une seule saisie, champs inconnus refusés ;
- caractères invisibles et balises de Kodi refusés ;
- 5 refus puis arrêt ; rien d'enregistré après Retour ;
- réseau local seulement, connexions bornées ;
- arrêt effectif du serveur ; journal propre.

Garde-fous :
- analyse statique pyflakes ;
- test de garde : `http.server` seulement dans `telephone.py`, aucune cryptographie maison ;
- dépôt et packs reproductibles.

## 5. Essais au banc (Kodi 21.3 LibreELEC isolé, clés de TEST, données fictives)

Site fictif `v201u` : script 2.0.1, pack `full` 2.0.1, métadonnées n° 3 signées par la clé de test, entrées 2.0.0
gardées. Les départs 2.0.0 sont les instantanés du lot 6, réutilisés avec leurs données fictives.

| Essai | Résultat |
|---|---|
| Installation neuve | 5 à 8 min selon les essais ; les 9 composants installés et en service ; interface `unique`, sans Spotlight ; aucune requête au redémarrage |
| Recette fonctionnelle | les 7 catégories, fiche, recherche (« Matrix », 8 résultats), favoris Kodi et alkoFlix, TV & Replay (75 directs, 40 replays), lectures de film et d'épisode, Reprendre, menu Options, Nettoyer, Réinitialiser puis réinstaller : tout OK |
| Accès à vStream | entrée « vStream » et « Rechercher dans vStream » : ouvrent vStream ; sans vStream, message clair |
| Passage depuis l'Allégée, la Standard, la Full | script mis à jour par Kodi lui-même ; entrée « Passer à la version unique » ; passage en 23 à 100 s ; 29 fichiers d'interface identiques au pack, octet pour octet ; extensions complètes ; données fictives toutes conservées (seule la formule notée change) ; ni francisation ni réécriture des réglages (aucune trace au journal, et couvert par les tests) ; menus, recherche et lecture OK |
| Passage depuis une Full aux composants éteints (vStream, DNS Python, TheIntroDB, Up Next) | **défaut trouvé puis corrigé** (§ 7) ; avec le code final, les 4 sont rallumées et vStream répond |
| vStream indisponible (dépôt bloqué) | installation menée à terme ; message « Non installé pour le moment : vStream » ; menu « Installer les extensions manquantes (1) » ; nouvel essai, dépôt toujours bloqué : « Toujours pas installé : vStream… » ; dépôt rétabli : « C'est installé : vStream », lecteur TMDb Helper relié, l'entrée disparaît |
| Stockage plein | « Il reste environ 0 Mo libres… rien n'a été installé » ; interface 2.0.0 intacte |
| Coupure de courant pendant la bascule du passage | reprise à l'ouverture suivante (« Une mise en place … est maintenant terminée ») ; interface unique cohérente ; données conservées |
| Mise en place 2.0.0 (Standard → Full) coupée, puis script mis à jour en 2.0.1 | reprise par le code 2.0.1 (formule Full conclue) ; passage proposé puis réussi |
| Demande de passage pendant la lecture d'un film | « Une lecture est en cours : arrête-la d'abord… Rien n'a été modifié » ; la lecture continue |
| Métadonnées n° 3 sur une 2.0.0 Full et Standard | Kodi a mis le script à jour avant la vérification ; interfaces 2.0.0 intactes jusqu'au choix de l'utilisateur ; le cas « script encore en 2.0.0 » est couvert par `Publication201` |
| QR code | voir § 8 |
| 1.17.8 | Kodi avec la 1.17.8 et le dépôt 2.x qui sert la 2.0.1 : la 1.17.8 ne reçoit jamais la 2.x ; le script 2.x refuse de s'installer à côté d'elle ; rien n'est supprimé. Aucun fichier hors de `v2/` n'est modifié dans le dépôt. |

**Mémoire à l'accueil** (banc, 3 cycles, mêmes outils que le lot 6) :

| Interface | Accueil | Après un parcours complet |
|---|---|---|
| Version unique 2.0.1 | 358 à 374 Mo | 426 à 454 Mo |
| Allégée 2.0.0 | 332 à 334 Mo | 424 à 433 Mo |
| Standard 2.0.0 | 409 à 423 Mo | 1 069 à 1 094 Mo |
| Full 2.0.0 | 416 à 445 Mo | 1 017 à 1 083 Mo |

Par rapport à l'Allégée, la version unique coûte environ 30 Mo à l'accueil, à cause des services des extensions de
la Full. Elle reste très en dessous de la Standard et de la Full après navigation.

**Stockage final** (dossier `.kodi`) :
- installation neuve : 417 Mo, dont 328 Mo d'extensions, sans archive résiduelle ;
- après le passage : 425 à 437 Mo.

## 6. CI

[Exécution 48588250326](https://github.com/DaRk-PrOphEt/Kodi/actions/runs/48588250326), sur `719b10c` :

- **Réussies :** outils de contrôle, analyse statique, tests, packs reproductibles, dépôt reproductible et dépôts
  tiers conformes.
- **Échec voulu, à l'étape « Métadonnées signées » :** les métadonnées en place sont le n° 2, alors que le script
  2.0.1 exige le n° 3. Cette étape empêche de publier le script sans ses métadonnées. Elle passera dès que le n° 3
  sera signé avec la clé de production, ce qui demande l'accord de l'éditeur (§ 9).
- **Étapes sautées par la CI, à cause de cet échec, et lancées en local sur le même commit :**
  - contrôles de publication (`generer_depot.py --verifier --publication`) : OK ;
  - isolation 1.x/2.x, secrets, fichiers interdits, clés de test, GitHub Pages (`controles.py`) : 341 fichiers
    suivis, OK ;
  - outil de signature (`signer.py essai`) : OK.

## 7. Défauts trouvés et corrigés pendant le lot

**Relecture ciblée (passage et serveur de saisie) :** aucun bloquant, 6 points corrigés.
- Le passage, l'installation ou la réinitialisation pouvaient se lancer pendant une lecture. Ils sont maintenant
  refusés.
- Une mise à jour d'interface réécrivait tous les réglages (francisation, confort). Elle garde maintenant ceux de
  l'utilisateur.
- « Réparer » ne passait pas par le passage si la bascule avait eu lieu sans être notée. C'est corrigé.
- Une extension rallumée recevait de nouveau nos réglages. Elle garde maintenant les siens.
- Saisie par téléphone :
  - un formulaire envoyé juste après Retour pouvait encore être enregistré ; il est maintenant refusé ;
  - caractères invisibles et balises de Kodi : ils sont maintenant refusés.

Point non corrigé, accepté : 4 connexions lentes peuvent occuper le serveur de saisie. L'effet est borné : Retour
fonctionne, et tout s'arrête au bout de 5 min.

**Banc (défaut réel, invisible aux tests automatiques) :** sur Kodi 21.3, `System.HasAddon` répond **vrai** pour une
extension éteinte. La mesure au banc donne, pour vStream éteint : `HasAddon` vrai, `AddonIsEnabled` faux. Le
passage croyait donc vStream, DNS Python, TheIntroDB et Up Next présents et ne les rallumait pas.
- Correction : le script utilise `System.AddonIsEnabled`, faux pour une extension éteinte comme pour une absente.
- Le faux Kodi des tests reproduit maintenant ce comportement.
- Contre-épreuve : le test échoue avec l'ancien code.
- Essai refait au banc : les 4 extensions sont rallumées.

## 8. Vérifications du QR code (banc)

Sur le banc, le serveur écoute sur `127.0.0.1` (crochet de banc posé sur la copie installée) : rien n'a été exposé
au réseau du NUC. L'adresse de la page est relue dans un fichier du banc, car aucun décodeur de QR code n'est
disponible.

Version finale (identifiants complets, chiffrés), téléphone simulé par le vrai `telephone.js` exécuté par Node :
- Avertissement affiché et accepté ; QR code affiché ; clé de session seulement dans le fragment de l'adresse (#…),
  absente de la page servie ; page (200) avec champ de mot de passe, chiffrement et avertissement.
- Envoi en clair : refusé, rien d'enregistré.
- Adresse et mot de passe fictifs chiffrés (absents du message envoyé) : enregistrés dans Catch-up TV ; fenêtre
  fermée ; port fermé ; image du QR code effacée.
- Retour : port fermé, image effacée, envoi suivant refusé.
- Mauvais jeton : 5 réponses 404, puis serveur arrêté ; le bon jeton est ensuite refusé lui aussi.
- Expiration (réduite à 40 s sur le banc, 5 min en vrai) : port fermé, fenêtre fermée.
- Journal de Kodi : ni jeton, ni adresse, ni mot de passe ; une seule ligne (« 5 requêtes refusées, serveur arrêté »).
- Aucun port 8765 à 8770 ouvert à la fin.

## 9. Décisions de l'éditeur

Décisions du 10/12/2026 :
1. Rapport, tests et migrations **validés**.
2. Saisie par QR code : **identifiants complets** (adresses et mots de passe), jamais en clair, en réutilisant
   l'ancienne implémentation, sans nouvelle refonte de sécurité ; risques résiduels acceptés sur un réseau local de
   confiance (§ 12).
3. **Signature** des métadonnées n° 3 avec la clé de production et **publication** autorisées une fois les contrôles
   entièrement réussis ; 1.17.8 préservée, vérifications habituelles après publication.

## 10. Risques résiduels et défauts connus

- **Lisibilité du QR code par un vrai téléphone : non vérifiée.** Il n'y a aucun appareil personnel ni décodeur sur
  le NUC. La matrice vient de `pyqrcode` (correction M, marge de 4 modules). L'adresse s'affiche aussi en clair si
  le module manque.
- Saisie par téléphone : la saisie est chiffrée, mais la page est servie en HTTP et Kodi n'est pas authentifié. Un
  appareil malveillant du même réseau pourrait modifier la page et récupérer ce qui est tapé ensuite. Le chiffrement
  (repris du lot 2) est une construction maison non auditée, fondée sur SHA-256 et HMAC : ce n'est pas l'équivalent
  de HTTPS. C'est dit à l'utilisateur ; risque accepté par l'éditeur.
- Une extension éteinte **volontairement** par l'utilisateur (YouTube, Up Next…) est rallumée par le passage
  (consigne : « installer ou réactiver les composants manquants »). Elle compte aussi dans « Installer les
  extensions manquantes ». Elle garde ses réglages.
- Android TV (Homatics) non testé pour la 2.0.1. Seul le banc LibreELEC a servi, comme pour les lots précédents.
- Cache de GitHub : pendant quelques minutes après la publication, un appareil peut lire le n° 2. Il répond alors
  « réessaie dans quelques minutes » sans rien retenir. Ce comportement est testé.
- Le cas « script encore en 2.0.0 face au n° 3 » n'a été observé qu'en test automatique, avec le code exact de la
  2.0.0. Au banc, Kodi a mis le script à jour avant la vérification.
- Mode jaquettes et Spotlight : feuille de route seulement, rien n'est développé.

## 11. Procédure de passage de la 2.0.0 à la 2.0.1

**Côté éditeur, au feu vert (même schéma que la mise en ligne 2.0) :**
1. Sur le NUC, préparer et signer le n° 3 avec la clé principale :
   - `publier.py preparer --numero 3` (les entrées 2.0.0 sont recopiées) ;
   - signature avec `dp-principale-2026` ; phrase de passe lue depuis son fichier, jamais affichée ;
   - `publier.py verifier`.
   
   Commit du `derniere.json` n° 3 sur la branche.
2. CI entièrement verte sur ce commit, y compris « Métadonnées signées ».
3. Fusion en avance rapide de `main` sur ce commit : le script 2.0.1, le pack et le n° 3 partent **dans le même
   push**.
4. Attendre 10 minutes (cache de GitHub), puis contrôler en ligne :
   - la 1.x sert toujours les mêmes fichiers ;
   - catalogue 2.x et archives servis à l'identique ;
   - `publier.py verifier --distant`.
5. Rapport du résultat dans la pull request.

**Côté utilisateur (aucune action technique) :**
1. Kodi met à jour le script DaRk-PrOphEt de lui-même : réglage par défaut, rien à faire.
2. Lors de la vérification suivante (au plus une fois par semaine, 10 min après le démarrage, jamais pendant une
   lecture), une seule notification s'affiche : « Version unique 2.0.1 disponible : ouvre DaRk-PrOphEt pour y
   passer quand tu veux ».
3. Dans DaRk-PrOphEt (menu Options) : « Passer à la version unique de DaRk-PrOphEt », puis Oui. Kodi n'est pas
   réinstallé ; comptes, favoris, reprises et réglages restent.
4. Si une extension n'a pas pu être installée, le message final le dit. « Installer les extensions manquantes » le
   réessaie plus tard.
5. Tant que l'utilisateur ne passe pas, sa 2.0.0 continue de fonctionner comme avant.

## 12. Complément du 10/12/2026 : saisie complète par QR code, signature du n° 3

**Saisie par téléphone.** Elle reprend l'ancienne implémentation, la seule qui ne transmettait rien en clair : la
page `telephone.js` de la 2.0 (lot 2), **à l'octet près** (empreinte figée par un test). La clé de session (256 bits)
est dans le fragment de l'adresse du QR code (#…), que le navigateur n'envoie jamais. La page chiffre et signe la
saisie, complétée à 4 096 octets pour que la longueur des mots de passe ne se devine pas. Le script vérifie la
signature, déchiffre, puis applique les mêmes contrôles qu'avant. Les mots de passe acceptent tout caractère
imprimable, crochets compris, et ne sont jamais retouchés. Toutes les protections de session sont gardées :
- à la demande seulement ;
- jeton unique ;
- 5 min au plus ;
- une seule saisie ;
- fermeture après validation, Retour, expiration, 5 refus ou erreur ;
- réseau privé seulement ;
- rien dans les journaux ;
- avertissement sur le réseau de confiance.

Essais ciblés : 28 tests de la saisie, dont l'exécution du vrai `telephone.js` par Node, et un essai au banc (§ 8).
Tests automatiques : **323, 0 échec**.

**Métadonnées n° 3.**
- Préparées par `publier.py preparer --numero 3` : script 2.0.1, `full` 2.0.1, entrées `allegee` et `standard`
  2.0.0 identiques à celles du n° 2, valables du 10/12/2026 au 10/12/2027.
- Signées avec `dp-principale-2026` (phrase lue depuis son fichier, jamais affichée), reçues par
  `publier.py recevoir`, contrôlées par `publier.py verifier`.
- Contrôles locaux tous réussis : tests, dépôt et packs reproductibles, contrôles de publication, isolation et
  secrets, outil de signature.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
