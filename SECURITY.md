# Sécurité du prototype

## Conditions de sortie de la bêta

En 0.12.0, la conversation reste en mémoire dans le navigateur. Seule la route
locale accepte des échanges antérieurs, sous forme de paires question/réponse.
La route distribuée refuse l’historique, exige `scope: "trusted"` et ne reçoit
que les questions autorisées pour cet envoi. Ne pas transmettre de contenu
confidentiel aux agents : leur opérateur peut lire chaque question reçue.
Le catalogue GGUF et les textes ne sont pas publiés dans Azure.

En 0.11.0, les membres Entra non suspendus voient les effectifs CPU et les
flux agrégés par pays volontairement déclaré, même pour un seul PC. Aucune IP
ne sert à la carte. Les tentatives réattribuées conservent les identifiants
pseudonymes sur la dernière tâche pour calculer les scores administratifs.
L’identifiant de tâche facultatif du client de test ne remplace ni la clé de
machine ni l’autorisation CPU ; il restreint uniquement les lots acceptés.

Une session volontaire peut déclarer la VRAM proposée et les Wh
mesurés sur 24 h. La partition privée `gpuSession` conserve le dernier couple
par PC avec l’heure serveur. Sans offre de moins de 45 s, aucun lot simulé.
L’offre peut indiquer indirectement une période d’activité. Horaires, tarif
et temps d’inactivité ne sont pas transmis. Aucun consentement n’est reconduit.
Les seuils ne pilotent ni le matériel ni le diagnostic ponctuel.

Le diagnostic GPU Windows est un processus local ponctuel sous
le compte utilisateur, sans isolation matérielle. Il ne reçoit ni commandes,
ni matrices, ni modèle du réseau. Le partage facultatif utilise le canal de
la sonde approuvée. La partition privée `gpuProbe` conserve le dernier bilan
par PC (horodatage, nombres de périphériques CUDA/Vulkan, millisecondes,
watts et joules). Ces déclarations ne prouvent pas le calcul. Le plan GPU est
une prévisualisation administrative sans bail, autorisation ou exécution distante.

En 0.18.0, la répartition Vulkan ne crée aucun port réseau supplémentaire.
Le prototype SmolLM2 reste séparé : mTLS 1.3, un pair approuvé, une génération
et des caches en mémoire limités à cette session. Les activations peuvent
révéler le texte au pair. Utiliser uniquement des entrées non sensibles.
Une rupture arrête la génération, sans retransmission à un autre poste.

En 0.17.0, le mode volontaire Sonceboz consulte seulement l’horodatage de
la dernière entrée de la session Windows courante, sans lire les touches ni
les mouvements. Il ne détecte ni les autres sessions ni un utilisateur
passif. L’horaire et l’inactivité ne sont ni enregistrés ni transmis.
Azure reçoit les mêmes résultats et métadonnées qu’en automatique, pas
une preuve d’inactivité. Le mode ne remplace pas les autorisations du PC.

Le gestionnaire 0.16.0 ne contacte Hugging Face qu’après confirmation locale.
Le fournisseur voit l’adresse IP et la révision demandée. Pas d’URL libre :
HTTPS, révision fixe, redirections limitées aux domaines du fournisseur,
taille bornée et SHA-256 vérifié avant publication locale. Les noms réservés
du catalogue sont contrôlés à nouveau par le moteur au chargement. L’empreinte
vérifie l’intégrité, pas l’innocuité. Le suivi privé associe empreinte et
périphérique aux mesures locales pendant 24 h, sans question ni réponse.

En 0.15.0, le client peut réserver jusqu’à quatre blocs à la fois (`reserve`).
Chaque résultat reste lié à son propre bail et au PC. Le serveur vérifie le
groupe entier avant écriture conditionnelle (`submit`). La comparaison locale
n’utilise ni l’identité de la sonde ni le réseau.

Depuis la 0.14.0, l’option automatique limite le consentement à un UUID et 120 s,
avec huit blocs fixes. Elle transmet en plus le fabricant (Intel ou NVIDIA)
et la durée du noyau en microsecondes à l’administration. Ces mesures sont
déclaratives, sans valeur d’attestation. Le coût et l’énergie du test restent
locaux. Un arrêt local laisse expirer le bail de 30 s pour une éventuelle reprise.

En mode manuel, `POST /api/gpu` reçoit par HTTPS l’identité de la sonde, l’UUID
de tâche puis le bail et une demi-matrice FP32 synthétique compressée.
L’UUID ne suffit pas : autorisation GPU distincte par PC, consentement local
par lot, pause, révocation, suspension et expiration s’appliquent. Le serveur
vérifie chaque valeur et recompose les colonnes. La partition `diagnostic`
conserve la dernière tâche par membre, y compris une éventuelle moitié
incomplète jusqu’au remplacement de la tâche. Une fois la matrice complète,
seuls le bilan, les métadonnées des lots et l’empreinte sont conservés.
Le calcul fixe n’atteste ni l’usage d’un GPU ni l’indépendance des machines.
Pas d’isolation matérielle ni de données privées. Le mode direct VPN + mTLS
est distinct et ne se rabat pas sur le service Azure.

Outre la matrice GPU, la bêta Entra accepte une simulation et un seul calcul CPU prédéfini. Le
programme Windows local ne reçoit qu’un indice de lot (0 à 3) et un identifiant
temporaire. Il n’exécute ni contenu distant ni inférence. Il fonctionne sous
le compte Windows, sans sandbox : ne pas étendre ce mécanisme à du code ou
des données utilisateur. Chaque lot est lié au PC autorisé, avec un bail de
30 s. Le serveur vérifie les résultats connus, sans prouver le travail fourni :
aucun crédit ne doit être attribué sur cette base. La dernière tâche conserve
les identifiants pseudonymes des PC participants et les horaires d’attribution
et de retour. Le détail par lot est réservé aux administrateurs, sans identifiant
de bail. La partition `cpuPresence` conserve le dernier appel de recherche de lot
par PC et la version de son autorisation, indépendamment des mesures matérielles.
Ces données ne figurent pas dans l’observatoire public. Les
identifiants de ligne dérivés de `tid` et `oid` restent des données pseudonymes.
Les rôles n’activent jamais l’inférence publique.

L’API bêta réserve au rôle `OCN.Admin` la gestion des quotas, suspensions
et empreintes ainsi que la lecture des profils (nom, e-mail, rôles) et des
derniers diagnostics. L’identifiant stable est dérivé de `tid` et `oid`,
jamais de l’e-mail. La table `ocnbeta` contient donc des données personnelles.
Ne pas publier ses sauvegardes. La route publique exclut les machines
révoquées ou suspendues et ne renvoie ni profils ni identifiants. Si les
politiques de contrôle sont indisponibles, la télémétrie est indisponible
plutôt que de réautoriser une ancienne invitation.

Le profil [diagnostic.wsb](scripts/windows/diagnostic.wsb) est une base de
test hors ligne sans réseau, GPU, partage de fichiers, presse-papiers ni
commande au démarrage. [check_isolation.ps1](scripts/windows/check_isolation.ps1)
vérifie sa configuration sans installer ou lancer de VM. Ce n’est ni un
moteur GPU isolé ni une preuve d’isolation à l’exécution.

Avant toute ouverture : obtenir un rapport indépendant sur les identités,
la séparation des tâches et les quotas ; valider sur une machine dédiée
l’isolation effective des fichiers, secrets, sorties réseau et ressources
GPU ; documenter la suppression des données et les procédures d’incident ;
vérifier le consentement distinct du contributeur et l’arrêt d’urgence.
Le passage en production nécessite une décision explicite après ces contrôles.

## Confidentialité des calculs

1. **Réseau public** : l’observatoire publie des agrégats. Seules les sondes
   approuvées peuvent déposer des mesures. La bêta CPU exige une autorisation
   administrateur par PC et un accord local par session. La pause empêche
   les prochains échanges, sans interrompre un lot déjà en cours sur le PC.
   Aucun accès au coordinateur privé. L’inférence publique reste fermée.
2. **Coordinateur privé** : local par défaut. Toute distribution exige le
   jeton opérateur et `scope: "trusted"` pour cette requête. Seuls les
   agents mTLS approuvés sont éligibles, y compris pour l’unique reprise.
   Une empreinte d’observatoire ne donne aucun droit de calcul.
3. **Moteurs** : processus locaux liés à `127.0.0.1`, non publiés sur Internet.
   Cette séparation réseau n’est ni un bac à sable ni une enclave matérielle.
   Tout hôte exécutant une tâche peut lire ses entrées et sorties. Pour des
   documents confidentiels, garder le calcul sur son propre poste de confiance.

Les canaux privés utilisent mTLS 1.3. Depuis la version Windows 0.7.1,
les clients HTTPS d’inventaire et de télémétrie exigent également TLS 1.3
avec vérification du serveur. Cela ne modifie pas le minimum TLS des navigateurs
ou des services Azure gérés. L’observation locale utilise la boucle locale.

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
