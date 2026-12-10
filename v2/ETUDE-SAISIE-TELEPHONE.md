# Saisie par téléphone : solutions étudiées (lots 2 à 5, 2.0.1)

## Décision 2.0.1 bis (10/12/2026, éditeur) : identifiants complets, chiffrement du lot 2 repris

Après validation du rapport 2.0.1, l'éditeur demande la saisie complète (adresses et mots de passe), sans mot de
passe en clair, en réutilisant l'ancienne implémentation et sans nouvelle refonte de sécurité ; il accepte les
risques résiduels sur un réseau local de confiance. Seule implémentation passée qui ne transmet rien en clair : celle
du lot 2 (`telephone.js` : SHA-256 et HMAC écrits en JavaScript, clé dans le fragment de l'adresse, flux
SHA-256(clé ‖ nonce ‖ compteur), puis HMAC-SHA256). Elle est reprise **à l'octet près** (empreinte figée par un
test) sur le serveur de la 2.0.1, qui garde ses protections (jeton, 5 min, une saisie, arrêt automatique, validation,
réseau privé, rien dans le journal). Construction maison, non auditée : elle protège de l'écoute du Wi-Fi, pas d'un
appareil du même réseau qui modifierait la page servie (Kodi n'est pas authentifié). Ce n'est pas l'équivalent de
HTTPS, et l'avertissement le dit.

## Décision 2.0.1 (10/12/2026) : rétablie pour les adresses, sans cryptographie écrite à la main (remplacée ci-dessus)

À la demande de l'éditeur, la saisie des **adresses** (identifiants) Catch-up TV depuis un téléphone revient, à partir
du code du lot 3 (`dp/telephone.py`), avec ces différences : plus de chiffrement ni de signature en JavaScript (une
construction maison, exclue), un simple formulaire HTML sans JavaScript ; session de 5 minutes au plus ; adresse
privée exigée ; arrêt aussi à la première erreur ; avertissement affiché avant l'ouverture, sur Kodi et sur la page :
« réseau de confiance seulement ; la page n'est ni chiffrée ni authentifiée ». Les mots de passe restent saisis dans
Kodi : la conclusion ci-dessous n'a pas changé (aucune solution simple n'authentifie Kodi auprès du téléphone).

Risques résiduels, acceptés pour des adresses (qui ne sont pas des secrets) : sur le même réseau, un appareil
malveillant peut lire l'adresse saisie et le jeton de la session (HTTP en clair), répondre à la place de Kodi ou
envoyer une saisie avant l'utilisateur (une seule est acceptée : l'utilisateur voit ensuite l'adresse enregistrée dans
« Mes identifiants Catch-up TV » et peut la corriger). Un Wi-Fi public ou partagé ne convient pas.

## Décision (lot 5, 03/12/2026) : abandonnée pour la 2.0

La saisie depuis un téléphone est **retirée** du script : plus de serveur HTTP de saisie, plus de page JavaScript,
plus de chiffrement écrit à la main (SHA-256 en mode compteur + HMAC en JavaScript, assimilable à de la
cryptographie maison), plus de dépendance au module QR code, plus d'entrée de menu. Les identifiants (adresses et
mots de passe) se saisissent dans Kodi, à la télécommande ou avec un clavier USB/Bluetooth, par « Mes identifiants
Catch-up TV ». Aucune autre solution complexe n'est recherchée pour la 2.0 : le tableau ci-dessous montre qu'aucune
option ne réunit simplicité, absence de service en ligne et authentification réelle de Kodi.

Version précédente (lots 2-3, retirée) : le téléphone transmettait seulement les adresses, chiffrées contre
l'écoute du Wi-Fi, mais sans protection contre un attaquant actif du réseau local.

## Problème

Une page servie en HTTP sur le réseau local peut être **modifiée** par un attaquant actif du même réseau (ARP
spoofing, point d'accès pirate) : il peut y injecter du code qui lit ce qu'on tape. Seule une **authentification du
serveur** par le navigateur l'empêche, c'est-à-dire HTTPS avec un certificat que le téléphone reconnaît.

## Solutions envisagées

| Solution | Authentifie Kodi ? | Contraintes | Verdict |
| --- | --- | --- | --- |
| HTTPS avec certificat auto-signé créé sur l'appareil | non (avertissement du navigateur à ignorer) | aucune | exclu : exige d'ignorer un avertissement |
| HTTPS avec certificat auto-signé installé sur le téléphone | oui | installation d'un certificat par utilisateur et par appareil, manipulation délicate sur iOS/Android | exclu par la consigne |
| HTTPS avec certificat public (domaine + Let's Encrypt, à la manière de plex.direct) | oui | un domaine, un service DNS en ligne, une clé privée de certificat distribuée ou obtenue par chaque appareil | exclu : service en ligne, et une clé partagée n'authentifie rien |
| Échange de clé authentifié par mot de passe (PAKE) dans la page | non : la page elle-même peut être remplacée | cryptographie à implémenter en JavaScript | exclu : même faille, algorithme maison |
| Application compagnon sur le téléphone (Kore, Yatse : saisie envoyée au clavier de Kodi) | non (JSON-RPC en HTTP) | serveur web de Kodi actif en permanence, application tierce | exclu : serveur permanent, pas d'authentification |
| Relais par un service en ligne (le téléphone et Kodi passent par HTTPS) | oui (côté service) | compte ou service tiers, disponibilité, données qui sortent de la maison | exclu : service cloud inutile |
| Saisie à la télécommande (clavier de Kodi), éventuellement clavier USB/Bluetooth | sans objet (rien sur le réseau) | plus lente pour un long mot de passe | **retenue pour les secrets** |
| Téléphone pour les adresses seulement | sans objet pour les secrets | l'adresse reste visible par un attaquant actif (pas un secret) | **retenue** |

## Conclusion

Aucune solution ne réunit à la fois une authentification du serveur par des protocoles éprouvés, l'absence de
certificat à installer, l'absence d'avertissement et l'absence de service en ligne : c'est une limite du web (un
navigateur n'authentifie qu'un nom de domaine public). Les secrets restent donc saisis sur l'appareil. À réexaminer si
Kodi ou Catch-up TV proposent un jour une connexion par code (« activer l'appareil sur un site »), qui supprimerait le
besoin de transmettre un mot de passe.
