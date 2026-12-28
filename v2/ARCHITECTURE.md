# DaRk-PrOphEt 2.x — architecture du script

Extension `script.dark-prophet2`, installée sur un Kodi propre. Cible : Kodi 21.3 Omega avec Arctic Fuse 3. Un
seul profil Kodi. La 1.x est abandonnée : ses fichiers ont été retirés du dépôt (2.0.2), l'historique Git les garde.

## Arborescence

```
v2/
  script.dark-prophet2/          l'extension
    addon.xml
    default.py                   point d'entrée du menu et de la recherche (léger)
    service.py                   point d'entrée du service (léger : n'importe pas l'interface graphique)
    contexte.py                  menu contextuel « Chercher dans vStream » (si vStream est installé)
    resources/players/vstream.json
    resources/lib/dp/            le code, en modules
    resources/lib/tiers/         python-ecdsa et six, copies vérifiées (PROVENANCE.json)
  generateur/                    fabrication du pack de l'interface (af3-full-<version>.zip depuis la 2.0.1)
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
| `formules` | l'installation unique (`UNIQUE`), les trois formules de la 2.0.0 (reconnues pour la migration), installation retenue | — |
| `extensions` | catalogue des dépôts, installation des dépendances obligatoires et facultatives (liste des facultatives restées absentes), rallumage d'une extension éteinte, attentes bornées | xbmc |
| `reglages` | réglages de Kodi et des extensions (français, confort, touches), état d'avant l'installation | xbmc, xbmcaddon |
| `archives` | téléchargements bornés, validation des packs (chemins sûrs, tailles, liens, doublons), manifeste et empreintes | — |
| `transactions` | remplacement transactionnel des dossiers d'habillage, reprise après coupure, contrôle de place | — |
| `verrou` | verrou par opération (identifiant, /proc, battement) : Linux, Android, Windows | — |
| `sauvegardes` | sauvegarde d'avant installation, restauration | — |
| `packs` | application d'un pack (hors de l'habillage, transaction, sauvegarde), reprise au lancement et au démarrage | xbmc |
| `interface` | fonds (aucun distribué en 2.0 : fond natif d'AF3, aussi écran de démarrage fixe ; téléchargement vérifié par les métadonnées signées conservé pour plus tard), réglages texte de l'habillage | xbmc |
| `listes` | rafraîchissement des rangées de reprise / favoris (service ; Standard et Full 2.0.0 non migrées seulement) | xbmc |
| `stockage` | place nécessaire, nettoyage des archives de Kodi, « Nettoyer Kodi » | xbmc |
| `diagnostic` | bilan local à la demande dans l’assistant. Versions, espace libre et dernier contrôle en arrière-plan. Seul un code de résultat complète les dates de `verification.json`. Aucun journal de lecture ni envoi du bilan. | — |
| `catchup` | identifiants Catch-up TV (télécommande, ou depuis un téléphone) | xbmcaddon, xbmcgui |
| `telephone` | saisie temporaire depuis un téléphone du réseau local (QR code), chargé seulement à la demande | xbmc, xbmcgui (à la demande) |
| `recherche` | recherche limitée au catalogue alkoFlix ; accès à vStream du menu « Autres » | xbmc, xbmcaddon |
| `signature` | vérification Ed25519 des métadonnées (python-ecdsa, importé seulement au moment de vérifier), enveloppe, clés révoquées | — |
| `mises_a_jour` | métadonnées signées `derniere.json` : forme, anti-retour arrière (`confiance.json`), fraîcheur, choix et téléchargement vérifié du pack, vérification à l'ouverture et en arrière-plan | xbmc, xbmcgui (à la demande) |
| `verification` | module minuscule chargé par le service : vérification due ? alarme de Kodi 10 min après le démarrage | xbmc |
| `installation` | parcours « Installer / Mettre à jour / Réparer / Passer à la version unique / Installer les extensions manquantes / Réinitialiser » | tout ce qui précède |
| `menu` | menu principal | — |

Règle de code : un module appelle les autres par leur nom (`kodi.installe(...)`, `C.SAUVEGARDE`), jamais par
`from x import y`. Ainsi un test qui remplace une fonction ou une constante la remplace pour tout le code.
Les points d'entrée n'importent que ce dont ils ont besoin : le service n'importe ni `xbmcgui` ni l'installation.

## Présentation réversible (2.1.1)

La première installation propose **Classique** par défaut ou **Jaquettes**. Les deux modes placent
**Films par diffuseur** sous les accès rapides. Les sept logos locaux proviennent des images TMDb
mises en cache par alkoFlix. Chaque tuile ouvre son catalogue Films avec le filtre du diffuseur.
Canal VOD utilise le filtre régional français. Les listes ne sont demandées qu’au clic.

**Jaquettes** ajoute les tendances Films et Séries sur l’accueil. Les rubriques Films et Séries
affichent leurs derniers ajouts. Dans Dessins animés, les catégories de films et de séries ont
chacune leur rangée de tendances. Chaque bandeau propose jusqu’à dix affiches puis **Voir plus**,
qui ouvre la première page du catalogue alkoFlix correspondant.

Le pack 2.0.3 reste inchangé. Pour les installations existantes, **Actualiser l’accueil • Diffuseurs**
dans l’assistant conserve le mode choisi. **Présentation** permet de passer d’un mode à l’autre
sans téléchargement. Kodi recharge l’habillage après confirmation, hors lecture.

Le module `jaquettes` prépare les deux dossiers d’habillage hors d’Arctic Fuse 3 avec le verrou et la
transaction de l’installation. Le marqueur local conserve le mode antérieur des trois rubriques. Le retour
en Classique retire les rangées identifiées par leur GUID et leur cible, en conservant les autres rangées.
Une réparation ou une mise à jour réapplique le choix après contrôle du pack signé.

Le module `affiches` interroge le catalogue alkoFlix à la demande et conserve les données publiques
d’affichage pendant 30 minutes avant rafraîchissement à la prochaine requête. Les films, animés ou non,
ouvrent un aperçu avec accès à la fiche complète. Les séries ouvrent les saisons directement, avec la fiche
dans le menu contextuel. Aucun traitement périodique supplémentaire dans le service.

## Installation unique (2.0.1)

Une seule installation (`formules.UNIQUE`) : l'interface de l'Allégée de la 2.0.0 (7 accès rapides depuis la 2.0.2, menus cliquables,
jaquettes seulement après ouverture d'une catégorie, aucune rangée dynamique ni Spotlight, fond natif d'AF3, démarrage
fixe) et les extensions de la Full. Aucun choix de formule.

| Extensions | Statut |
| --- | --- |
| Arctic Fuse 3, alkoFlix, Catch-up TV & More | indispensables : sans elles, rien n'est modifié |
| vStream, DNS Python, TheIntroDB, Up Next, YouTube, InputStream Adaptive, langue, sons, suggestions du clavier, QR code (pyqrcode) | facultatives : une indisponibilité n'arrête rien ; elles sont citées à la fin, et « Installer les extensions manquantes » les réessaie sans toucher à l'interface |

Les entrées vStream du menu « Autres » passent par le script (`RunScript(script.dark-prophet2,vstream)`) : sans
vStream, un message dit comment l'installer au lieu d'une erreur de Kodi. Le pack n'appelle jamais directement une
extension facultative (contrôlé par le générateur). DNS Python ne touche pas aux DNS du système.

Ordre : pack téléchargé ET vérifié, contrôle de place, extensions (installées ou rallumées), réglages, installation
« visée » notée, pack appliqué en transaction ; la reprise (assistant ou service) termine une bascule interrompue.
Plus aucune extension n'est éteinte ni désinstallée par le script.

### Passage depuis la 2.0.0

Une Allégée, une Standard ou une Full de la 2.0.0 restent telles quelles tant que l'utilisateur ne choisit pas
« Passer à la version unique de DaRk-PrOphEt » (assistant), proposé une seule fois par notification (vérification en
arrière-plan, jamais pendant une lecture). Kodi n'est pas réinstallé. Le passage :
- installe les extensions manquantes et rallume celles que la 2.0.0 avait éteintes (passage Full -> Standard) ;
- ne règle que ces extensions-là (et le lecteur vStream de TMDb Helper) : les réglages de Kodi, des extensions déjà
  là, les comptes, favoris, reprises, listes et synchronisations ne sont pas touchés ;
- applique le pack de l'interface unique (même transaction que les mises à jour).
Jusque-là, la surveillance des rangées d'une Standard ou d'une Full continue. Une mise en place 2.0.0 interrompue
avant la mise à jour du script est terminée comme avant (sa formule est conclue), puis le passage est proposé.
« Réparer » sur une 2.0.0 (notée ou en place) propose le passage.
Une extension seulement rallumée garde ses propres réglages (seul le lecteur vStream de TMDb Helper est relié). Les
mises à jour suivantes de l'interface (2.0.2…) gardent de même les réglages de Kodi et des extensions. Installation,
passage, mise à jour, réparation et réinitialisation sont refusés pendant une lecture.

## Packs et manifeste

Les packs ne sont plus servis à une adresse fixe : le script lit d'abord `v2/packs/derniere.json` (signé Ed25519,
voir `DISTRIBUTION.md`), qui désigne pour chaque clé l'archive versionnée (2.0.1 : l'interface unique sous la clé
`full`, son manifeste dit `unique` ; les entrées `allegee` et `standard` 2.0.0 restent pour les scripts 2.0.0), sa taille et son SHA-256. Ordre
des contrôles : signature, forme, numéro (anti-retour arrière), script minimal et dépendances bloquées, taille et
empreinte de l'archive, puis manifeste ci-dessous (dont `version_pack` identique à celle annoncée).

Un pack = zip des dossiers d'habillage (`addon_data/skin.arctic.fuse.3`, `addon_data/script.skinvariables`) +
`manifeste.json` : `format`, `formule`, `version_pack`, `script_min`, `fichiers` {chemin : sha256}. Refusé avant
toute écriture si : format inconnu, formule différente de celle demandée, script trop ancien, fichier absent ou en
trop, empreinte différente, plus toutes les règles 1.x (tailles, chemins, liens, doublons, CRC).

### Générateur (`v2/generateur`)

`python3 v2/generateur/generer.py` refait le pack de l'interface unique dans `v2/packs` (`af3-full-<version>.zip`) ;
`--verifier` dit seulement s'il est à jour. Les packs 2.0.0 publiés ne sont plus fabriqués ni modifiés. `definition.py`
décrit l'interface (menu latéral, sous-menus = vraies catégories d'alkoFlix et de Catch-up TV, rangées de menus,
Options, recherche, `REGLAGES`). Les tests comparent les packs successifs. Une mise à jour directe depuis la 2.0.1
applique aussi la désactivation de la recherche native introduite en 2.0.2. Depuis ces deux versions,
le contraste de la 2.0.3 est appliqué uniquement si les trois réglages de sélection sont restés à leur valeur
d'origine. Les autres réglages AF3 sont conservés. `socle/` contient les réglages communs et les vues.
Fabrication reproductible avec fichiers triés, date fixe,
zip non compressé (mêmes octets quelle que soit la version de zlib). Tout est contrôlé avant d'écrire : fichiers
autorisés, mots interdits (clé, mot de passe, chemin personnel, `@`, restes de la 1.x), JSON/XML lisibles, menus
référencés présents, icônes connues, aucune rangée dynamique ni Spotlight, aucun appel direct à une extension facultative.

Icônes (constaté au banc) : dans une rangée de tuiles, l'élément choisi devient une tuile blanche ; une icône blanche
(alkoFlix, `extras/icons`) y disparaît. Seules les icônes `Default….png` de l'habillage sont redessinées sombres au
focus, mais elles débordent dans la liste du menu latéral. Chaque sous-menu est donc écrit deux fois :
`<menu>submenu` (menu latéral, glyphes `extras/icons`) et `<menu>tuilessubmenu` (rangées, icônes `Default…`) ;
`definition.ICONES` donne pour chaque entrée le couple (tuile, glyphe).
Exception, les services de TV & Replay (`definition.LOGOS`, lot 5) : en tuile, un logo local statique lisible
sur les deux états — celui de Catch-up TV pour TF1+ et L'Équipe, notre variante (logo blanc sur bandeau sombre,
`script.dark-prophet2/resources/media/chaines`, provenance à côté) pour France TV et 6play ; au menu latéral, le
glyphe `tv`. Aucune rangée dynamique de logos.
2.0.2 : une tuile de rangée sans cible est lue comme une vidéo par Skin Variables (`isPlayable`) ; un `RunScript`
y finit en « erreur de lecture ». Les tuiles qui passent par le script (Rechercher, vStream) visent donc sa source
« plugin » (`plugin://script.dark-prophet2/?action=…`, `definition.par_le_script`) : dossier refusé sans message, puis
la recherche (clavier de Kodi, une seule recherche après validation) ou vStream. « Mes favoris » ouvre le premier
niveau des favoris d'alkoFlix en tuiles Skin Variables (`favoristuilessubmenu`, icônes `Default…`). La fenêtre
Recherche d'AF3 est retirée (`homeswitcher.disablesearch`) : son clavier de lettres, fixé dans Skin Variables, lançait
une recherche à chaque touche. Sous-menus latéraux écrits vides (`definition.SOUS_MENUS_LATERAUX = False` ; True pour
les remettre). Rangées vides masquées (`Widgets.DisableNoResultsItem`, lot 5) : la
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
- Actif seulement pour une Standard ou une Full de la 2.0.0 pas encore passée à la version unique.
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
- En version unique, le service se termine après la programmation de l'alarme de mise à jour gérée par Kodi.
  Il ne charge pas `listes`. Pour les anciennes formules ou avant installation, il relit la formule toutes les
  30 s et se termine dès le passage à la version unique, sans redémarrer Kodi.
- Standard et Full 2.0.0 au repos : un `stat` de 5 fichiers toutes les 5 s, aucune requête à l'interface.

## Saisie des identifiants

Dans Kodi (télécommande ou clavier USB/Bluetooth), par « Mes identifiants Catch-up TV ». Depuis la 2.0.1, les
identifiants complets (**adresses et mots de passe**) peuvent aussi être saisis depuis un téléphone du même réseau
(`dp/telephone.py` ; chiffrement de la page `resources/telephone.js` repris tel quel de la 2.0 lot 2, décision de
l'éditeur du 10/12/2026) :
- seulement à la demande (« Saisir depuis mon téléphone (QR code)… »), après un avertissement : réseau de confiance
  seulement, page non protégée comme un site HTTPS, Kodi non authentifié ; aucun serveur au démarrage ni permanent ;
- adresse privée exigée (10/8, 172.16/12, 192.168/16, 169.254/16), écoute sur elle seule, ports 8765-8770, aucune
  ouverture de port sur la box ;
- jeton aléatoire de 128 bits et clé de 256 bits par session ; la clé est dans le fragment de l'adresse du QR code
  (#…), que le navigateur n'envoie jamais ; la page chiffre et signe la saisie (taille fixe de 4 096 octets) avant
  l'envoi : aucun identifiant ni mot de passe en clair sur le Wi-Fi ;
- une seule saisie acceptée, 5 requêtes refusées au plus (signature fausse, autre session, message modifié…) ;
- arrêt du serveur dès la saisie enregistrée, à Retour, au bout de 5 minutes ou à la première erreur ;
- seuls les champs `<compte>.login` et `<compte>.password` attendus, valeurs bornées et contrôlées ; requêtes bornées,
  une requête par connexion, 4 connexions à la fois, délais par connexion ; aucun identifiant renvoyé au téléphone ;
- rien de la saisie, du jeton ni de la clé dans le journal ; image du QR code effacée à la fermeture.
Limite : protège de l'écoute du réseau, pas d'un appareil malveillant du même réseau qui modifierait la page servie.
Voir `ETUDE-SAISIE-TELEPHONE.md` pour les limites (attaquant actif du réseau local).

## Stockage et mesures

- Archives de Kodi (`addons/packages`) : après une installation réussie, les zips des versions installées sont
  supprimés (Kodi les retélécharge si besoin) ; au démarrage, ceux de plus d'un jour comme avant. Jamais de
  nettoyage global des caches.
- Mesures : `kodi.chrono()` journalise en niveau débogage la durée des étapes et des imports du service.

## Tests (`v2/tests/tout.sh`, sans Kodi)

| Fichier | Contenu |
| --- | --- |
| `test_v2_installation.py` | manifeste, installation unique, passage depuis chaque formule 2.0.0 (coupure à chaque étape), extensions manquantes, archives de Kodi, modules chargés seuls, service léger, un seul serveur réseau (saisie à la demande), aucun reste de la 1.x |
| `test_v2_telephone.py` | saisie depuis un téléphone : chiffrement (vrai telephone.js exécuté par Node), validation, annulation, expiration, connexions non autorisées, arrêt effectif du serveur |
| `test_v2_generateur.py` | pack unique reproductible, identique à l'Allégée 2.0.0 plus vStream, gardes du générateur |
| `test_v2_listes.py` | surveillance : démarrage, absence de changement, changements regroupés, lecture, anti-boucle, illisible, formules, vraies bases SQLite |
| `test_lot0_telechargements.py` | 1.x porté : téléchargements bornés, validation des archives |
| `test_lot1_transactions.py` | 1.x porté : sauvegardes, transactions, coupures à chaque étape, reprise, verrou |
| `test_lot2.py`, `test_lot3.py` | 1.x porté : verrou multiprocessus, place avant installation |
| `test_extensions_facultatives.py` | 1.x porté : catalogue incomplet, attentes bornées |
