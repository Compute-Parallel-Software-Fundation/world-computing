# Sécurité du prototype

Le lanceur Windows réserve `%LOCALAPPDATA%\OCN\desktop` au compte Windows
courant (ACL). Le mot de passe propriétaire PostgreSQL est protégé par DPAPI
utilisateur ; les clés mTLS sont protégées par les permissions du dossier.
Le mot de passe applicatif et le jeton opérateur changent à chaque démarrage.
Les certificats locaux sont renouvelés au démarrage à moins de 24 h de leur
expiration. Les identités réseau sont distinctes, dans le sous-dossier privé
`network`. L'assistant ne contient aucune clé de poste. Suivre le
[guide d'appairage](docs/trois-pc.md#assistant-windows-hors-ligne) pour
contrôler les certificats publics et les renouveler manuellement.

En mode bureau uniquement, un fragment d'URL contient un code aléatoire valable
60 secondes, à usage unique, remplacé à chaque ouverture. Ne pas partager ce
lien. L'interface efface le fragment puis échange le code depuis l'origine
locale exacte. Le jeton reste en mémoire, jamais dans l'URL. Utiliser un
navigateur et un poste de confiance. L'arrêt invalide toutes les connexions.

Interface et API locales sur un poste de confiance uniquement. HTTP sans TLS : ne pas
publier les ports, modifier la liaison locale ni installer sur un hôte partagé.
L'API et PostgreSQL n'ont pas de port publié. Le rôle SQL applicatif peut
migrer ses tables, mais n'est pas superutilisateur.

| Risque | Mesure et limite |
| --- | --- |
| Jeton volé ou rejoué | Un secret opérateur statique, jetons machine aléatoires limités à leur UUID pendant 1 h. Un porteur peut rejouer un signal. Supprimer la ligne pour révoquer une machine ; changer le secret opérateur et recréer l'API et le proxy en cas de fuite. |
| Saturation | Corps limités à 8 Kio et débit limité par Nginx, trois places, deux secondes entre signaux. Pas de protection contre un déni de service distribué. |
| Mesures falsifiées | Types et bornes contrôlés ; aucune attestation, récompense ni décision de calcul. |
| Compromission du coordinateur | L'agent de calcul accepte seulement une question et un budget de jetons bornés. Un coordinateur compromis peut néanmoins maintenir le GPU occupé. Lancer sans privilèges et arrêter l'agent si nécessaire. |
| Dépendances compromises | Verrouiller, examiner les mises à jour et analyser les dépendances et images avant diffusion. |

Ne jamais exposer llama.cpp RPC à Internet. Un VPN ou un conteneur ne rend
pas un pair fiable. Participation publique interdite avant revue indépendante.
Signaler les incidents en privé aux responsables, sans joindre de secrets ;
établir un canal confidentiel avant publication.

Seuls le [collecteur de télémétrie et le canal de calcul](docs/trois-pc.md)
peuvent écouter sur l'adresse Tailscale vérifiée du coordinateur (TCP 9443
et 9444 respectivement). Ils utilisent TLS 1.3 mutuel et
une liste explicite de certificats, pas les jetons HTTP. Une adresse de la
plage 100.64.0.0/10 ne prouve pas à elle seule l'appartenance à Tailscale.
Le collecteur a des droits d'écriture SQL : le lancer sous un compte dédié.
Une clé volée permet de déclarer de fausses ressources et, si autorisée au
calcul, de recevoir des prompts. Arrêter immédiatement les deux services,
retirer le certificat et l'accès Tailscale, puis redémarrer sans cet alias.
La dernière mesure reste visible, mais est écartée après 60 secondes sans signal.

Le [mode d'inférence locale](docs/inference-locale.md) utilise exclusivement
un exécutable et un GGUF choisis par l'opérateur sur le poste de confiance.
Ne jamais charger de poids reçus d'un pair non approuvé. L'API n'accepte
ni chemin, ni adresse de moteur, ni commande de la part d'un client.
Arrêter le lanceur si le processus llama.cpp disparaît ; ne pas réaffecter
son port à un autre service pendant la session.

Le calcul distant est désactivé sans `--coordinate` et liste explicite
`--peers`. Ne sélectionner que des PC approuvés : un agent peut conserver
la question ou fabriquer sa réponse. L'empreinte du modèle est déclarative.
Ne jamais transmettre de données sensibles. Les poids, chemins et commandes
ne circulent pas sur le canal de calcul. Utiliser des comptes dédiés et
protéger les clés ; arrêter les sessions avant expiration des certificats.
