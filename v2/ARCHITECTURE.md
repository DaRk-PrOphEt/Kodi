# DaRk-PrOphEt 2.0 — architecture du script

Extension `script.dark-prophet2` (nouvel identifiant : aucune mise à jour possible depuis ou vers la 1.x,
même si l'utilisateur retire un dépôt ; la 2.0 ne s'installe que sur un Kodi propre). Cible : Kodi 21.3 Omega
avec Arctic Fuse 3. Un seul profil Kodi. Le catalogue 1.x (`repo/`, `packs/`, `tests/` à la racine) est gelé
à la 1.17.8 et n'est jamais modifié par la 2.0.

## Arborescence

```
v2/
  script.dark-prophet2/          l'extension
    addon.xml
    default.py                   point d'entrée du menu et de la recherche (léger)
    service.py                   point d'entrée du service (léger : n'importe pas l'interface graphique)
    contexte.py                  menu contextuel « Chercher dans vStream » (Full)
    resources/players/vstream.json
    resources/lib/dp/            le code, en modules
    resources/lib/tiers/         python-ecdsa et six, copies vérifiées (PROVENANCE.json)
  generateur/                    fabrication des packs af3-<formule>-<version>.zip
  packs/                         packs versionnés et immuables + derniere.json signé
  depot/                         dépôt Kodi 2.x (repository.dark-prophet2, zips/, dépôts tiers copiés)
  distribution/                  outils : dépôt, signature (éditeur), publication, contrôles de la CI, provenance
  tests/                         tests sans Kodi (faux modules xbmc*)
  ARCHITECTURE.md
  DISTRIBUTION.md                distribution, signature, publication, limites de sécurité
```

## Modules (`resources/lib/dp/`)

| Module | Responsabilité | Importe Kodi |
| --- | --- | --- |
| `constantes` | identifiants, chemins, limites, textes partagés | xbmcvfs |
| `kodi` | journal (sans secrets), JSON-RPC, attentes bornées, réglages de Kodi, changement d'habillage, dialogues (créés à la demande) | xbmc (+ xbmcgui à la demande) |
| `formules` | définition déclarative des trois formules (Allégée, Standard, Full) et formule retenue | — |
| `extensions` | catalogue des dépôts, installation des dépendances obligatoires et facultatives, attentes bornées, activation / désactivation selon la formule | xbmc |
| `reglages` | réglages de Kodi et des extensions (français, confort, touches), état d'avant l'installation | xbmc, xbmcaddon |
| `archives` | téléchargements bornés, validation des packs (chemins sûrs, tailles, liens, doublons), manifeste et empreintes | — |
| `transactions` | remplacement transactionnel des dossiers d'habillage, reprise après coupure, contrôle de place | — |
| `verrou` | verrou par opération (identifiant, /proc, battement) : Linux, Android, Windows | — |
| `sauvegardes` | sauvegarde d'avant installation, restauration | — |
| `packs` | application d'un pack (hors de l'habillage, transaction, sauvegarde), reprise au lancement et au démarrage | xbmc |
| `interface` | menus Options, fonds (aucun distribué en 2.0 : fond natif d'AF3, aussi écran de démarrage fixe ; téléchargement vérifié par les métadonnées signées conservé pour plus tard), image « Plus », lecteurs TMDb Helper, retour à l'accueil | xbmc |
| `listes` | rafraîchissement des rangées de reprise / favoris (service) | xbmc |
| `stockage` | place nécessaire, nettoyage des archives de Kodi, « Nettoyer Kodi » | xbmc |
| `catchup` | identifiants Catch-up TV | xbmcaddon, xbmcgui |
| `recherche` | recherche limitée au catalogue alkoFlix | xbmc, xbmcaddon |
| `signature` | vérification Ed25519 des métadonnées (python-ecdsa, importé seulement au moment de vérifier), enveloppe, clés révoquées | — |
| `mises_a_jour` | métadonnées signées `derniere.json` : forme, anti-retour arrière (`confiance.json`), fraîcheur, choix et téléchargement vérifié du pack, vérification à l'ouverture et en arrière-plan | xbmc, xbmcgui (à la demande) |
| `verification` | module minuscule chargé par le service : vérification due ? alarme de Kodi 10 min après le démarrage | xbmc |
| `installation` | parcours « Installer / Mettre à jour / Réinitialiser » communs aux trois formules | tout ce qui précède |
| `menu` | menu principal | — |

Règle de code : un module appelle les autres par leur nom (`kodi.installe(...)`, `C.SAUVEGARDE`), jamais par
`from x import y`. Ainsi un test qui remplace une fonction ou une constante la remplace pour tout le code.
Les points d'entrée n'importent que ce dont ils ont besoin : le service n'importe ni `xbmcgui` ni l'installation.

## Les trois formules

Définies une seule fois (`formules.FORMULES`), lues par tout le reste : extensions à installer, pack à appliquer,
composants propres à la Full, présence de rangées dynamiques. Aucune branche « si Full » dispersée dans le code.

| | Allégée | Standard | Full |
| --- | --- | --- | --- |
| alkoFlix, Catch-up TV | oui | oui | oui |
| rangées dynamiques | aucune | 1 par grande rubrique + reprise | comme Standard |
| vStream, menu contextuel, DNS Python, TheIntroDB | non | non | oui |
| surveillance des listes | non | oui (ciblée) | oui (ciblée) |

Passer d'une formule à l'autre = « Mettre l'interface à jour ou changer de formule ». Ordre : extensions
obligatoires installées, puis pack de la formule téléchargé ET vérifié ; seulement ensuite réglages, extensions
propres à la Full allumées ou éteintes (Kodi n'a pas de désinstallation par JSON-RPC), formule « visée » notée,
pack appliqué en transaction. Si la bascule est interrompue, la reprise (assistant ou service) la termine puis
note la formule visée ; sinon la visée est oubliée. Pas de pack = rien d'autre ne change.

Composants de la Full hors de la Full : seulement désactivés (réversible, données gardées, retour à la Full sans
rien retélécharger). Kodi 21 n'offre aucune désinstallation par script (ni JSON-RPC ni commande interne) ; le gain
mesuré au banc (lot 5) est d'environ 12 Mo, le script ne propose donc rien de plus. Procédure manuelle pour qui
veut quand même les retirer : Extensions > Mes extensions > Tout > vStream (puis DNS Python, TheIntroDB) >
Désinstaller ; à la question sur la suppression des données, répondre **Non** (réglages et comptes conservés).
Une extension dont une autre extension active a besoin ne doit pas être désinstallée (Kodi le signale). Pour
revenir à la Full, relancer l'installation de la Full : elle réinstalle ce qui manque.

## Packs et manifeste

Les packs ne sont plus servis à une adresse fixe : le script lit d'abord `v2/packs/derniere.json` (signé Ed25519,
voir `DISTRIBUTION.md`), qui désigne pour chaque formule l'archive versionnée, sa taille et son SHA-256. Ordre
des contrôles : signature, forme, numéro (anti-retour arrière), script minimal et dépendances bloquées, taille et
empreinte de l'archive, puis manifeste ci-dessous (dont `version_pack` identique à celle annoncée).

Un pack = zip des dossiers d'habillage (`addon_data/skin.arctic.fuse.3`, `addon_data/script.skinvariables`) +
`manifeste.json` : `format`, `formule`, `version_pack`, `script_min`, `fichiers` {chemin : sha256}. Refusé avant
toute écriture si : format inconnu, formule différente de celle demandée, script trop ancien, fichier absent ou en
trop, empreinte différente, plus toutes les règles 1.x (tailles, chemins, liens, doublons, CRC).

### Générateur (`v2/generateur`)

`python3 v2/generateur/generer.py` refait les trois packs dans `v2/packs` ; `--verifier` dit seulement s'ils sont à
jour (test `test_packs_du_depot_a_jour`). `definition.py` décrit UNE fois ce qui est commun (menu latéral, sous-menus =
vraies catégories d'alkoFlix et de Catch-up TV, Options, recherche) ; les formules ne diffèrent que par `rangees()` et
`REGLAGES`. `socle/` = réglages d'Arctic Fuse 3 communs et vues. Fabrication reproductible : fichiers triés, date fixe,
zip non compressé (mêmes octets quelle que soit la version de zlib). Tout est contrôlé avant d'écrire : fichiers
autorisés, mots interdits (clé, mot de passe, chemin personnel, `@`, restes de la 1.x), JSON/XML lisibles, menus
référencés présents, icônes connues, aucune rangée dynamique ni Spotlight en Allégée, aucun composant Full ailleurs.

Icônes (constaté au banc) : dans une rangée de tuiles, l'élément choisi devient une tuile blanche ; une icône blanche
(alkoFlix, `extras/icons`) y disparaît. Seules les icônes `Default….png` de l'habillage sont redessinées sombres au
focus, mais elles débordent dans la liste du menu latéral. Chaque sous-menu est donc écrit deux fois :
`<menu>submenu` (menu latéral, glyphes `extras/icons`) et `<menu>tuilessubmenu` (rangées, icônes `Default…`) ;
`definition.ICONES` donne pour chaque entrée le couple (tuile, glyphe).
Exception, les services de TV & Replay (`definition.LOGOS`, lot 5) : en tuile, un logo local statique lisible
sur les deux états — celui de Catch-up TV pour TF1+ et L'Équipe, notre variante (logo blanc sur bandeau sombre,
`script.dark-prophet2/resources/media/chaines`, provenance à côté) pour France TV et 6play ; au menu latéral, le
glyphe `tv`. Aucune rangée dynamique de logos. Rangées vides masquées (`Widgets.DisableNoResultsItem`, lot 5) : la
reprise reste accessible par l'accès rapide « Reprendre ».

## Transactions, verrou, sauvegardes (repris tels quels de la 1.17.8)

Préparation dans `addon_data/script.dark-prophet2/transaction`, contrôle de l'inventaire, bascule notée sur disque,
annulation rejouable, reprise au lancement et au démarrage (seulement hors d'Arctic Fuse 3). Verrou par opération
avec preuve d'abandon (/proc, redémarrage) ou battement (Windows). Sauvegarde des dossiers d'habillage d'avant la
première installation, restaurée par « Réinitialiser ». Les identifiants, favoris, progressions et réglages des
extensions ne sont jamais dans un pack ni touchés par une transaction.

## Rafraîchissement des rangées (`listes`)

Remplace l'ancienne boucle qui rechargeait TOUTES les rangées dès qu'une date de fichier changeait (y compris au
premier démarrage : 3-4 appels alkoFlix inutiles mesurés au lot 1).
- Inactif en Allégée (aucune rangée dynamique).
- État de référence = contenu (empreinte) des favoris et lectures d'alkoFlix et des favoris de Catch-up, lu en
  lecture seule ; pendant la période de démarrage (90 s) la référence est mise à jour sans rafraîchir.
- Une date de fichier qui change ne déclenche qu'une relecture du contenu ; seule une empreinte différente compte.
- Changements regroupés (attente de 5 s de calme), jamais pendant une lecture, au plus un rafraîchissement par
  30 s, au plus 6 par 10 min (protection contre les boucles), référence relue après chaque rafraîchissement.
- Rafraîchissement ciblé : propriété `DarkProphet.Listes` de la fenêtre d'accueil, présente dans l'adresse des
  seules rangées concernées (`&reload=$INFO[Window(Home).Property(DarkProphet.Listes)]`) ; les autres rangées
  ne sont pas rechargées.
- Relecture illisible (base en cours d'écriture) : le signal est gardé, on réessaie au tour suivant ; table
  absente = contenu vide.
- La formule est relue toutes les 30 s : Kodi neuf (installation après le démarrage du service) ou passage
  Allégée ↔ Standard sans redémarrer. En Allégée, le service ne fait que relire la formule.
- Coût au repos : un `stat` de 5 fichiers toutes les 5 s, aucune requête à l'interface.

## Saisie des identifiants

Dans Kodi seulement (télécommande ou clavier USB/Bluetooth), par « Mes identifiants Catch-up TV ». La saisie depuis
un téléphone a été abandonnée pour la 2.0 (aucun serveur de saisie dans le script) : voir
`ETUDE-SAISIE-TELEPHONE.md`.

## Stockage et mesures

- Archives de Kodi (`addons/packages`) : après une installation réussie, les zips des versions installées sont
  supprimés (Kodi les retélécharge si besoin) ; au démarrage, ceux de plus d'un jour comme avant. Jamais de
  nettoyage global des caches.
- Mesures : `kodi.chrono()` journalise en niveau débogage la durée des étapes et des imports du service.

## Tests (`v2/tests/tout.sh`, sans Kodi)

| Fichier | Contenu |
| --- | --- |
| `test_v2_installation.py` | manifeste, formules, parcours d'installation (ordre, visée, reprise), archives de Kodi, modules chargés seuls, service léger, aucun reste de la 1.x |
| `test_v2_listes.py` | surveillance : démarrage, absence de changement, changements regroupés, lecture, anti-boucle, illisible, formules, vraies bases SQLite |
| `test_lot0_telechargements.py` | 1.x porté : téléchargements bornés, validation des archives |
| `test_lot1_transactions.py` | 1.x porté : sauvegardes, transactions, coupures à chaque étape, reprise, verrou |
| `test_lot2.py`, `test_lot3.py` | 1.x porté : verrou multiprocessus, place avant installation |
| `test_extensions_facultatives.py` | 1.x porté : catalogue incomplet, attentes bornées |
