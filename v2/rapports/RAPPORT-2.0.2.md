# DaRk-PrOphEt 2.0.2 — correctifs après essais réels

Branche `v2.0.2-correctifs`, partie de `main` 3e64343 (2.0.1 publique). Rien n'est signé ni publié :
les métadonnées n° 4 attendent l'accord de l'éditeur.

## Causes et correctifs

| Point | Cause | Correctif |
| --- | --- | --- |
| Raccourcis « Rechercher » (accès rapides et rubriques) et « vStream » : erreur de lecture | Skin Variables traite une tuile de rangée sans cible comme une vidéo (`isPlayable`) : `RunScript(...)` était « lu » comme un fichier. Le menu latéral l'exécutait bien, c'est pourquoi le défaut n'apparaissait pas aux essais de la 2.0.1 (faits par `ExecuteAddon`). Cause commune confirmée dans le code, puis reproduite au banc sur la 2.0.1. | Le script a aussi une source « plugin » (type `executable`, comme Skin Variables) : les tuiles ouvrent `plugin://script.dark-prophet2/?action=…` comme un dossier. Le script refuse ce dossier, revient à l'écran d'origine, puis ouvre la recherche ou vStream. Le message « vStream n'est pas installé » est conservé. |
| Plantage de la recherche sur Homatics | La fenêtre Recherche d'AF3 lance une recherche à chaque touche de son clavier de lettres. Ce clavier est fixé dans Skin Variables, et aucun réglage AF3 ne le masque. | Réglage natif `homeswitcher.disablesearch` : cette fenêtre est retirée du menu latéral. La recherche passe par les tuiles « Rechercher » : clavier de Kodi, une seule recherche après validation, limitée au catalogue alkoFlix (et à la section dans les rubriques). |
| Icônes invisibles dans « Mes favoris » | Les icônes d'alkoFlix sont blanches. AF3 n'assombrit que les icônes `Default…` sur la tuile blanche sélectionnée. | Le premier niveau des favoris (7 entrées, mêmes adresses qu'alkoFlix) est servi par Skin Variables avec des icônes `Default…`, selon le mécanisme des rangées. |
| Accès rapides | — | 7e tuile « alkoFlix » (menu principal), dans le même style. |
| « Autres » | — | Contient Replay alkoFlix, Mangas et vStream. « Mes favoris » et « Rechercher dans vStream » sont retirés : la recherche est présente dans le menu principal de vStream (vérifié au banc). |
| Sous-menus latéraux | — | Listes écrites vides : AF3 se comporte alors comme pour une rubrique sans sous-menu. `definition.SOUS_MENUS_LATERAUX = True` les remet. |
| YouTube / bandes-annonces | L'écran langue/région de YouTube 7.4.4 interroge l'API YouTube, qui exige une clé. TMDb Helper était en anglais (valeur 18). | YouTube : `youtube.language=fr`, `youtube.region=FR` (valeurs de sa liste intégrée). TMDb Helper : langue fr-FR (27). Il cherche alors ses bandes-annonces en français, puis sans langue, puis en anglais. alkoFlix cherchait déjà fr-FR puis en-US. Au passage depuis la 2.0.1, ces réglages ne sont posés que s'ils sont encore à leur valeur d'origine en anglais ; rien d'autre n'est touché. |

Mise à jour : mécanisme existant réutilisé tel quel (script 2.0.2, pack `af3-full-2.0.2.zip`, `NUMERO_MIN` = 4).

## Tests

- Tests automatiques : **329 tests OK** (12 suites). Tests adaptés : interface (écarts avec la 2.0.1 limités à ceux de la 2.0.2, aucune tuile sans cible, favoris, 7 accès rapides), versions simulées. Ajoutés : langue des bandes-annonces (choix de l'utilisateur conservé) et route des tuiles.
- Contrôles de la CI en local : pyflakes, packs et dépôt reproductibles, contrôle de publication, contrôles d'isolation, outil de signature : OK.
- **Une seule étape attendue en échec** : `publier.py verifier` refuse les métadonnées n° 3 publiées, car le script exige le n° 4. Elle passera après signature du n° 4. Pour la même raison, la CI de la PR est rouge sur cette étape.

## Banc (LibreELEC, Kodi 21.3, clés de TEST, site fictif)

Départ : instantané 2.0.1, avec des données fictives.

- **Passage 2.0.1 → 2.0.2** : script mis à jour par Kodi depuis le dépôt ; n° 4 accepté ; notification ; question, puis installation de l'interface en 23 s. Comptes, favoris, reprises et réglages conservés. YouTube passe de en-US/US à fr/FR, TMDb Helper de 18 à 27. Ces valeurs tiennent après une bande-annonce et après un redémarrage.
- **Rechercher** (accueil) : clavier de Kodi, puis résultats alkoFlix du catalogue ; Retour ramène à l'accueil ; l'annulation du clavier aussi.
- **Films › Rechercher un film** : résultats `catalogue_only` filtrés sur la section ; Retour ramène à la rubrique.
- **alkoFlix** (7e tuile) : menu principal. **vStream** (« Autres ») : son menu principal ; Retour ramène à « Autres ».
- **Mes favoris** : 7 entrées ; l'icône de la tuile sélectionnée est sombre sur fond blanc.
- Menu latéral : aucun sous-menu en allant à gauche ; l'entrée Recherche d'AF3 a disparu.
- Bande-annonce YouTube lue sans clé ni compte.
- Assistant : il s'ouvre par RunScript, par la liste des extensions et par RunAddon. Deux défauts vus et corrigés au banc pendant le lot : rien ne s'ouvrait par RunAddon, et une fenêtre vide restait derrière.
- Non refait, comme demandé : CPU/RAM, longue durée, installation depuis zéro, migrations 2.0.0, QR code, audits.

## Limitations

- Les niveaux suivants des favoris (Films favoris, Séries > Saisons…) et les autres menus d'alkoFlix gardent leurs icônes blanches. Les corriger demande de modifier alkoFlix, ce qui est interdit.
- Dans « Mes favoris », le titre de la liste est « Skin Variables » : Skin Variables n'offre aucun titre de dossier.
- VOSTFR : TMDb ne signale pas les versions sous-titrées. L'ordre réel est donc VF, puis VO.
- Le message « Key required » n'a pas été reproduit au banc. Le réglage direct évite l'écran de YouTube qui demande une clé.
- Le premier chargement de vStream peut être lent (environ 15 s au banc).

## À vérifier sur l'Homatics

1. Recherche : clavier de Kodi, puis résultats, sans plantage.
2. Tuiles Rechercher, vStream et alkoFlix ; Retour ramène à l'écran d'origine.
3. Contraste dans « Mes favoris ».
4. Aucun sous-menu en allant à gauche.
5. Langue et région dans les réglages de YouTube, puis une bande-annonce.
6. Ouverture de DaRk-PrOphEt depuis Extensions > Programmes.

## Publication (sur accord seulement)

`publier.py preparer --numero 4`, signature par `dp-principale-2026`, `publier.py recevoir` puis `verifier`, avance rapide de `main`, contrôle en ligne (1.17.8 comprise).
