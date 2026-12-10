# DaRk-PrOphEt 2.0.1 — plan : une seule version (à valider par l'éditeur avant tout développement)

**Objectif :** remplacer les formules Allégée, Standard et Full par une seule version. Elle reprend l'interface
de l'Allégée et toutes les extensions de la Full. Les appareils en 2.0.0 y passent depuis chacune des trois
formules, sans réinstaller Kodi et sans perdre de données. Les identifiants du script, du dépôt 2.x et
l'adresse d'installation ne changent pas.

## 1. Contrainte de compatibilité (vérifiée dans le code 2.0.0)

- Un script 2.0.0 **refuse en bloc** des métadonnées qui contiennent une formule inconnue
  (`dp/mises_a_jour.py:86`, seules `allegee`, `standard` et `full` sont admises). Il exige aussi que le fichier
  s'appelle `af3-<formule>-<version>.zip` (l. 93).
- Le pack unique est donc publié sous la clé technique **`full`**, en `af3-full-2.0.1.zip` (nom neuf, donc
  immuable). Ce nom est invisible pour l'utilisateur. Son manifeste porte la formule `unique`.
- Trois barrières empêchent un script 2.0.0 d'appliquer le pack unique sans ses composants :
  - le `script_min` 2.0.1 de l'entrée, qui donne une seule notification « Kodi doit d'abord mettre DaRk-PrOphEt à jour » ;
  - le `script_min` du manifeste ;
  - la formule `unique` du manifeste, que la 2.0.0 refuse.
- Les entrées `allegee` et `standard` 2.0.0 restent publiées telles quelles : un appareil encore en 2.0.0 peut
  réparer son interface. Les trois packs 2.0.0 ne sont ni reconstruits ni supprimés.
- `NUMERO_MIN` passe à 3, et la 2.0.1 ignore un ancien contenu gardé (n° 2). Elle ne peut donc jamais installer
  l'ancien pack Full 2.0.0 comme s'il était le pack unique, même pendant le cache de GitHub.

## 2. Ordre de la transition

1. Une publication unique sur `main` contient le script 2.0.1, `af3-full-2.0.1.zip` et les métadonnées n° 3
   signées.
2. Kodi met lui-même le script 2.0.0 à jour en 2.0.1 par le dépôt. La vérification est avancée d'elle-même
   après un changement de version.
3. La 2.0.1 voit une ancienne formule et prévient **une seule fois**. L'entrée « Passer à la nouvelle version
   (2.0.1) » apparaît en tête du menu. Recommandation : laisser l'utilisateur la lancer (question 2).
4. La migration utilise le parcours d'installation existant, avec ses transactions :
   - installation des extensions manquantes : vStream, DNS Python, TheIntroDB et leurs dépôts pour une
     ex-Allégée ou ex-Standard ; vStream remis en marche s'il avait été désactivé ;
   - remplacement de l'interface par l'interface unique, pour toutes les formules (Allégée comprise : ajout des
     entrées vStream dans les menus) ;
   - la formule notée devient `unique`.
5. Les données sont conservées :
   - comptes, favoris, reprises, listes et synchronisations ne sont jamais touchés ;
   - les réglages automatiques ne s'appliquent qu'aux extensions **nouvellement** installées, ce qui respecte tes
     réglages personnels (question 3).
6. Reprise après une coupure :
   - pendant l'installation des extensions, rien n'est encore noté : la migration est reproposée et reprend ce
     qui manque ;
   - pendant le remplacement de l'interface, la reprise existante termine ou annule l'opération ;
   - une transaction 2.0.0 interrompue est terminée par la 2.0.1, qui propose ensuite la migration.
7. Tant que la migration n'est pas faite, une ex-Standard ou ex-Full garde ses rangées dynamiques et leur
   surveillance. Après la migration, la surveillance des listes ne tourne plus.

## 3. Modifications

- **Script :**
  - `formules.py` : une seule formule, et lecture des anciennes clés ;
  - `installation.py` et `menu.py` : plus aucun choix ni changement de formule, nouvelle entrée de migration,
    nouveaux textes ;
  - `mises_a_jour.py` : clé publiée `full`, formule `unique`, plancher n° 3 ;
  - `listes.py` : surveillance seulement si une ancienne formule à rangées est encore là ;
  - `constantes.py`, `reglages.py`, `service.py`, `default.py` et `addon.xml` (2.0.1, description).
- **Générateur :** le pack unique est **la définition actuelle de l'Allégée**, avec les entrées vStream dans les
  menus. Mêmes règles qu'aujourd'hui : aucune rangée dynamique, aucun Spotlight. Pas de refonte.
- **Distribution :** `publier.py` recopie les entrées 2.0.0 encore utiles et distingue la clé publiée de la
  formule du manifeste.
- **Code supprimé :** choix et changement de formule, réglages et Spotlight de la Standard et de la Full,
  désactivation des composants Full. L'historique git (`bb6cc49`) les garde pour un futur « Mode jaquettes ».
- **Mode jaquettes (non développé) :** la surveillance des listes devient conditionnelle, et les rangées restent
  décrites dans le générateur. Rien d'autre n'est ajouté.
- **Documentation :** `ARCHITECTURE.md`, `DISTRIBUTION.md` (§ 1 et § 9) et rapport final dans cette PR.

## 4. Tests (sans refaire les campagnes des lots 0 à 6)

- **Tous les tests automatiques et la CI**, avec des tests nouveaux pour la transition :
  - les métadonnées n° 3 lues par le **code exact de la 2.0.0** (`bb6cc49`) : acceptées, notification « mettre
    à jour d'abord », manifeste `unique` refusé ;
  - n° 2 gardé ignoré ;
  - transaction 2.0.0 interrompue reprise par la 2.0.1 ;
  - surveillance des listes conditionnelle ;
  - pack unique sans rangée dynamique.
- **Banc, limité à ce qui change**, à partir des instantanés 2.0.0 du lot 6 qui contiennent des données
  fictives :
  - installation neuve unique ;
  - transition depuis l'Allégée, la Standard, la Full, et une Allégée dont vStream est désactivé ;
  - pour chaque transition : script mis à jour par Kodi, migration, données comparées avant et après,
    rubriques, recherche, lecture, un redémarrage ;
  - interruptions pendant les extensions et pendant l'interface ;
  - disque plein ;
  - 2.0.0 qui lit le n° 3 ;
  - isolation de la 1.17.8.
- **Pas de longue campagne de performances.** Seulement un relevé de mémoire à l'accueil et du disque, à
  comparer à l'Allégée et à la Full du lot 6, pour détecter une régression concrète.

## 5. Décisions à prendre (recommandation en premier)

1. **vStream** : **facultatif** (l'installation continue et signale l'absence), ou obligatoire comme dans la Full ?
   Le rendre obligatoire bloquerait toutes les installations si son dépôt est en panne.
2. **Migration** : **proposée** (une notification puis l'entrée de menu), ou automatique ? En automatique,
   l'interface serait remplacée sans prévenir, éventuellement pendant une lecture.
3. **Réglages pendant la migration** : **seulement pour les extensions nouvellement installées**, ou tout
   réappliquer ?
4. **Entrées 2.0.0 dans les métadonnées** : les garder **au moins jusqu'au renouvellement annuel (12/2027)** ?
