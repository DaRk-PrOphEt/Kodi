# Saisie par téléphone : solutions étudiées (lot 3, 02/12/2026)

## Décision en place

Le téléphone ne transmet plus que les **adresses / identifiants** des comptes Catch-up TV (données personnelles mais
pas secrètes). Aucun champ de mot de passe dans la page ; le script refuse tout autre champ qu'un identifiant, même
envoyé par une page modifiée. Les mots de passe se saisissent dans Kodi (« Mes identifiants Catch-up TV »).
Le reste des protections du lot 2 est conservé (session unique de 10 min au plus, jeton de 128 bits, bornes,
chiffrement de la saisie contre l'écoute du Wi-Fi).

## Le problème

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
