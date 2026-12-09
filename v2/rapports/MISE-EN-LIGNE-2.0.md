# DaRk-PrOphEt 2.0 — préparation de la mise à disposition (essais sur matériel réel)

**Décision de l'éditeur (09/12/2026) :** la 2.0 est mise à disposition à son adresse définitive pour les essais
sur PC Windows, Homatics et Connect TV 2. Il n'y a pas de canal bêta en plus, ni d'annonce publique. La
validation définitive viendra après ces essais. **La fusion sur `main` et la mise en ligne attendent le feu vert
explicite de l'éditeur.**

## 1. Ce qui sera mis en ligne

| | |
|---|---|
| Adresse d'installation | `https://dark-prophet.github.io/Kodi/v2/` |
| Catalogue Kodi 2.x | `https://raw.githubusercontent.com/DaRk-PrOphEt/Kodi/main/v2/depot/zips/` |
| Interface (packs et métadonnées signées) | `https://raw.githubusercontent.com/DaRk-PrOphEt/Kodi/main/v2/packs/` |
| Script | `script.dark-prophet2` 2.0.0 (code de la candidate `3c56fc6`, recetté au lot 6 en `8ac7369`) |
| Clés | clés publiques de production `dp-principale-2026` et `dp-secours-2026`, aucune clé de test |
| Métadonnées | n° **2**, signées par `dp-principale-2026`, émises le 09/12/2026, valables jusqu'au 09/12/2027 |
| Packs | `af3-allegee-2.0.0.zip`, `af3-standard-2.0.0.zip`, `af3-full-2.0.0.zip` (les mêmes que la candidate) |

La candidate privée signée n° 1 n'a jamais été servie. Les métadonnées publiques portent le n° 2 parce que leur
date d'émission diffère : un appareil qui aurait vu le n° 1 accepte quand même le n° 2.

## 2. Contrôles faits avant la fusion

- 274 tests sur 11 fichiers, analyse du code : OK.
- Packs et dépôt 2.x reproductibles à l'identique ; provenance des dépôts tiers conforme.
- `generer_depot.py --verifier --publication` : les clés de l'éditeur sont présentes, sans clé de test, et l'adresse des packs est la bonne.
- `publier.py verifier` : métadonnées n° 2 valides, signature contrôlée par les clés du script, archives identiques à celles annoncées.
- `controles.py` : isolation 1.x / 2.x, aucun secret ni fichier interdit, aucune balise qui casserait GitHub Pages.
- Les 18 archives du dépôt sont intactes, l'empreinte du catalogue est juste, et chaque extension annoncée a son archive.
- Aucune adresse du réseau local dans le code : seules les adresses définitives ci-dessus.
- 1.x : en dehors de `v2/`, la fusion n'ajoute que le fichier de CI `.github/workflows/v2.yml`. Les fichiers que
  sert la 1.17.8 (page, dépôt, catalogue) ont été relevés en ligne et correspondent exactement à `main`.
- CI GitHub sur le dernier commit, et sur la pull request vers `main` (avec l'étape « Publication ») : voir la pull request.

## 3. Au feu vert de l'éditeur

1. Fusion en avance rapide : `main` reprend exactement le dernier commit de `v2`, celui dont la CI est verte (aucun commit de fusion).
2. Attente de 10 minutes, le temps du cache de GitHub.
3. Contrôle en ligne en lecture seule :
   - la 1.x sert toujours exactement les mêmes fichiers ;
   - la page `v2/` donne le bon zip ;
   - le catalogue 2.x et chaque archive sont servis à l'identique ;
   - les catalogues 1.x et 2.x sont bien séparés ;
   - `publier.py verifier --distant` passe sur les packs et les métadonnées servis.
4. Rapport du résultat dans la pull request.

## 4. Mises à jour 2.x futures

- Un nouveau script ou une nouvelle interface se publie par un push sur `main`, avec des métadonnées n° 3 ou plus,
  signées sur le NUC (DISTRIBUTION.md § 3).
- La CI tourne chaque lundi et prévient 60 jours avant l'expiration des métadonnées, c'est-à-dire vers le 10/10/2027.
- Kodi met à jour le script lui-même. L'interface est proposée par le script, et seulement si la signature est valide.

## 5. Installation sur Windows (Kodi 21.3 Omega)

Sur un PC de travail, vérifie d'abord que la politique informatique de l'employeur autorise l'installation de
logiciels.

1. Télécharger l'installateur officiel :
   `https://mirrors.kodi.tv/releases/windows/win64/kodi-21.3-Omega-x64.exe`. Il est aussi sur kodi.tv > Download >
   Windows > Installer (64BIT). Ne pas prendre la version du Microsoft Store, qui pourrait passer à Kodi 22.
2. L'installer, puis lancer Kodi une fois. Paramètres > Système > Infos système doit indiquer **21.3**.
3. Si Kodi était déjà installé avec DaRk-PrOphEt 1.x : partir d'un Kodi propre. Désinstaller Kodi, supprimer le
   dossier `%APPDATA%\Kodi` (tous les réglages de Kodi sont perdus), puis réinstaller.
4. Suivre le § 7.

## 6. Installation sur Android TV (Homatics, Connect TV 2)

1. Si Kodi est déjà installé : Paramètres > Applications > Kodi > **Effacer les données**, puis **Désinstaller**.
   Tous les réglages de Kodi sont perdus.
2. Installer l'application **Downloader** (AFTVnews) depuis le Play Store.
3. Dans Downloader, saisir l'adresse officielle :
   `https://mirrors.kodi.tv/releases/android/arm64-v8a/kodi-21.3-Omega-arm64-v8a.apk`
   Si l'installation est refusée (box en 32 bits) :
   `https://mirrors.kodi.tv/releases/android/arm/kodi-21.3-Omega-armeabi-v7a.apk`.
   Autoriser l'installation d'applications inconnues **pour Downloader seulement**, puis supprimer l'APK quand
   Downloader le propose.
4. Play Store > Kodi > ⋮ > décocher **Activer la mise à jour automatique**. Cela bloque seulement le passage à
   Kodi 22 : les mises à jour des extensions restent actives.
5. Lancer Kodi une fois. Paramètres > Système > Infos système doit indiquer **21.3**.
6. Sur une box d'opérateur, l'installation d'applications hors Play Store peut être bloquée. Dans ce cas, noter le
   message affiché.
7. Suivre le § 7.

## 7. Installer DaRk-PrOphEt 2.0 (identique sur Windows et Android TV)

1. Paramètres > Système > Extensions > **Sources inconnues** : activé (accepter l'avertissement).
2. Paramètres > Gestionnaire de fichiers > Ajouter une source > `https://dark-prophet.github.io/Kodi/v2/`, nom
   « DP2 ».
3. Extensions > Installer depuis un fichier zip > DP2 > `repository.dark-prophet2-2.0.0.zip`.
4. Extensions > Installer depuis un dépôt > DaRk-PrOphEt 2 Repo > Programmes > DaRk-PrOphEt > Installer.
5. Programmes > DaRk-PrOphEt > **Installer DaRk-PrOphEt** > choisir la formule. La **Standard** est conseillée
   pour les essais. Attendre le message « C'est installé » (4 à 7 minutes au banc).
6. Redémarrer Kodi une fois.

Pendant les essais, suivre la fiche d'essai du rapport du lot 6 (§ 9 de `v2/rapports/LOT6.md`). Pour les journaux :
le dossier `special://logpath/` correspond à `%APPDATA%\Kodi` sur Windows. Après un plantage, le journal à garder
est `kodi.old.log`.

## 8. À faire par l'éditeur

**Signature : rien.** Les métadonnées n° 2 sont signées sur le NUC avec la clé principale, qui ne quitte pas le
NUC.

**GitHub** (constat du 09/12 : `main` n'est pas protégée, aucune règle n'existe ; Pages sert `main` avec HTTPS
imposé ; le jeton du NUC ne peut pas lire les réglages Actions). Sur github.com, compte DaRk-PrOphEt :

1. **Avant la fusion, si possible :** double authentification par application, pas par SMS. Codes de secours
   rangés sur papier. DISTRIBUTION.md § 8.1.
2. **Avant la fusion :** dépôt Kodi > Settings > Rules > Rulesets > New branch ruleset. Nom « main », Enforcement
   « Active », cible « Include default branch ». Cocher **Restrict deletions**, **Block force pushes** et
   **Require linear history**. Ne pas cocher « Require a pull request » : la fusion se fera en avance rapide
   (`main` reprendra exactement le commit vérifié par la CI).
3. **Après la fusion :** dans la même règle, ajouter **Require status checks to pass** > « controles ».
4. Settings > Actions > General > Workflow permissions : « Read repository contents and packages permissions »,
   et décocher « Allow GitHub Actions to create and approve pull requests ».
5. **Avant le 13/12/2026 :** renouveler le jeton GitHub du NUC (il expire ce jour-là).
