# DaRk-PrOphEt 2.0.3 — validation locale avant publication

Cible exclusive de cette version, Kodi 21.3 Omega avec Arctic Fuse 3.

## Changements

- Sélection des tuiles avec les réglages natifs d’Arctic Fuse 3. Le contour bleu et le texte clair évitent le fond blanc. La migration conserve les choix de contraste déjà personnalisés.
- Le service quitte la boucle de surveillance lorsque la formule unique est active. Aucun gain de vitesse chiffré sur Android TV.
- Diagnostic local à la demande dans l’assistant. Il affiche les versions, l’espace libre et le dernier contrôle de mise à jour sans afficher les journaux de lecture.
- La source `https://dark-prophet.github.io/Kodi/` doit compléter la source historique `/Kodi/v2/`. Kodi ignore le lien indirect testé. Les deux pages proposent chacune une copie identique du ZIP du dépôt. Le catalogue et les adresses des packs restent inchangés.
- Le générateur conserve le script 2.0.0 en plus des trois versions récentes pour maintenir le test de compatibilité.

## Vérifications

- 341 tests automatiques réussis dans 12 suites. Vérification des packs et du dépôt, contrôles locaux, Pyflakes et essai de signature avec une clé temporaire réussis.
- Après relecture, la migration directe depuis le pack 2.0.1 a été testée automatiquement avec et sans couleur personnalisée. Le réglage personnel de la barre de lecture est conservé et la recherche native désactivée. Le nettoyage protège les cinq packs de référence. Les tests des adresses et de la rétention fonctionnent aussi sans OpenSSL.
- Après correction, deux migrations ont été rejouées sur LibreELEC avec le script de départ 2.0.2. La première utilisait le pack publié 2.0.1 sur une copie du profil 2.0.2, la seconde le profil 2.0.2 complet. Dans les deux cas, les 31 fichiers JSON de menus correspondent au pack 2.0.3 et les six données fictives comparées sont intactes après fermeture. Le choix « Temps restant » du premier profil a été conservé. Un profil complet avec le script 2.0.1 reste à tester.
- Banc LibreELEC isolé, données fictives et métadonnées de test. Kodi a installé le script 2.0.3 en conservant le pack 2.0.2. Après vérification des mises à jour et réouverture de l’assistant, l’installation du pack 2.0.3 a été confirmée. Les trois réglages de contraste ont été appliqués.
- Comparaison avant et après migration réussie pour les réglages Catch-up TV, les favoris Kodi et alkoFlix, la synchronisation, la position de reprise et le choix du fond.
- Lors de l’essai hors ligne antérieur aux dernières corrections, accueil Arctic Fuse 3 et assistant accessibles après redémarrage avec le script et le pack 2.0.3. Les six comparaisons restent identiques. Le banc a reçu la commande de sortie puis son environnement isolé a été fermé après le délai prévu.
- Ouverture et fermeture du diagnostic vérifiées. Kodi a lu les deux ZIP sur le serveur local avec la même empreinte SHA-256.
- Pauses sur source HTTP de test de 30 secondes, 2, 5, 10, 15 et 30 minutes avec reprise. Une expiration simulée a permis de tester la relance au point enregistré. La cause de l’incident sur Android TV reste inconnue. Aucun correctif de lecture appliqué.

## Avant diffusion

Restent à confirmer sur Android TV et Windows le contraste, la fluidité et la reprise sur les sources habituelles. Le banc ne valide ni les services réels ni les performances de ces appareils.

Les métadonnées n° 5 ont été intégrées et leur signature Ed25519 vérifiée localement. Elles expirent le 21 décembre 2027. Le script et ces métadonnées doivent être diffusés ensemble. Le contrôle GitHub Actions `controles` sur le dernier commit et la validation de la Pull Request restent nécessaires. Les deux adresses devront être vérifiées sur GitHub Pages après publication.
