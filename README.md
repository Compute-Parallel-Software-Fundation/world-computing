# OpenCompute Network · Calcul privé et réseau communautaire

> « La puissance de calcul de demain ne devrait pas appartenir uniquement à ceux qui possèdent les plus grands centres de données. Elle devrait aussi pouvoir être construite et partagée par tous. »

Le code original est sous [GNU AGPL-3.0-only](LICENSE). Les dépendances,
moteurs et poids gardent leurs licences. La création d'une structure à but
non lucratif est un objectif, pas un statut acquis. Voir les [règles de
gouvernance proposées](CONTRIBUTING.md).

## Portail communautaire

### World Computing Network 2.8.0 stable — édition publique, 2.7.0 LTS conservée

#### Aperçu local — navigation et administration

Les liens `#accueil`, `#reseau`, `#architecture`, `#securite`, `#observatoire`,
`#windows`, `#compte` et `#about` affichent une vue à la fois, y compris lors d'un retour
depuis Supabase Auth. `#admin` nécessite un profil `admin` attribué par un
opérateur de confiance dans la base. Le navigateur ne peut pas attribuer ce rôle.

L'interface reste en aperçu local. Sur le serveur public, la
[migration d'administration](supabase/migrations/20261222090000_portal_admin.sql)
est appliquée et la [purge horaire](supabase/portal-retention.sql) est
planifiée à la minute 07 de chaque heure via Supabase Cron.
Vérifier l'exécution du job `wcn-portal-retention` avant ouverture. Le journal
masque les événements de plus de 30 jours ; la purge physique intervient au
passage horaire suivant. Les [tests SQL](supabase/tests/portal_admin.sql) sont
réservés à une base locale jetable, jamais à la production.

L'administration affiche les comptes Supabase (y compris sans profil), leur
e-mail actuel, leur dernière connexion, les associations et les compteurs
agrégés. Pour révoquer un appareil, ouvrir « Voir et révoquer » sur la ligne
du membre puis confirmer « Révoquer » sur l'appareil voulu. Pour ses propres
appareils, passer par « Mon compte » puis « Mes ordinateurs ».
Chaque ordinateur occupe une ligne. La participation d'un navigateur se
modifie sur cette ligne ; celle d'un PC Windows se gère depuis son client.
Les formulaires d'association se trouvent sous la liste.

L'onglet « Graphiques » présente les nouvelles déclarations encore actives sur
sept jours UTC et les relevés de présence et de capacités déclarées sur 5, 15
ou 60 minutes. Ces relevés sont conservés en mémoire pendant la consultation
de l'administration, sans historique de charge CPU/GPU. Actualisation toutes
les minutes dans l'onglet actif. L'historique
débute à l'installation du déclencheur sur `auth.users.last_sign_in_at` :
connexions réussies uniquement, pas les tentatives ni les pages visitées.
Le journal conserve les identifiants et dates, sans copie des e-mails,
des adresses IP ni des jetons. La dernière connexion du compte provient
de Supabase Auth et reste distincte de ce journal.

La suspension bloque le profil et les associations au niveau du serveur et
révoque tous les appareils du compte. Elle ne désactive pas Supabase Auth
ni les pages publiques. Rétablir l'accès nécessite de nouvelles associations
pour contribuer. Les administrateurs ne peuvent pas se suspendre ou cibler
un autre administrateur via ces commandes.

La branche `suprabase` ajoute un portail indépendant, sans connexion au pilote
Azure. Le projet Supabase `world-computing-network` utilise Francfort. La
[migration des profils](supabase/migrations/20261221224000_public_profiles.sql)
a déjà été exécutée dans l’éditeur SQL de ce projet, pas par la CLI. Ne pas
la rejouer ; réconcilier l’historique avant une première migration CLI.
Sur une base Supabase neuve, appliquer ce fichier une seule fois. Le profil
privé est créé au premier enregistrement du pseudonyme. Seul le propriétaire
peut le lire et modifier son pseudonyme. Le rôle initial est `member` ;
la gestion des rôles reste réservée au serveur.

La [migration des ordinateurs](supabase/migrations/20261221224600_browser_devices.sql)
est également appliquée par l’éditeur SQL, après celle des profils. Depuis
« Mes ordinateurs », associer explicitement le navigateur sous un nom privé.
Un UUID aléatoire est conservé par compte et par origine dans le navigateur.
Ce n’est ni une preuve de possession du matériel ni un identifiant d’agent.
Le propriétaire peut renommer ou révoquer ses associations. La révocation
est définitive pour cette ligne ; une nouvelle inscription crée un nouvel UUID.
Après effacement du stockage local, révoquer l’ancienne association manuellement.
L’association du navigateur n’envoie aucune télémétrie et n’autorise aucun calcul.

Après les deux migrations précédentes, exécuter une seule fois la
[migration de l’observatoire](supabase/migrations/20261221233000_observatory.sql).
Dans « Mes ordinateurs », chaque association non révoquée peut déclarer ses
cœurs CPU, GPU, RAM et VRAM en Gio et, facultativement, son pays. Les totaux
mondiaux sont publics dès le premier partage (valeurs individuelles alors
déductibles). La carte publie uniquement le nombre d’appareils par pays
à partir de trois propriétaires distincts. Le bilan sur sept jours UTC
compte les déclarations encore actives par date de premier partage, sans
recompter les modifications. Retrait ou révocation efface la déclaration.
La fonction `observatory()` fournit les agrégats toutes les minutes à
l’onglet visible, sans Edge Function ni géolocalisation.

Le globe d’accueil utilise séparément `globe_countries()`, après application
de la [migration de consentement](supabase/migrations/20261222130000_globe_consent.sql).
Dans « Mon compte → Mes ordinateurs → Pays et visibilité sur le globe »,
chaque participant peut autoriser explicitement la présence de son pays dès
une personne, sans compteur ni position individuelle. Cette option est
désactivée par défaut pour tous les appareils existants. Le retrait du partage
ou la révocation efface cet accord ; un nouveau partage ne le réactive pas.
Les compteurs de l’observatoire conservent le seuil de trois propriétaires.
Le globe est actualisé chaque minute ; sa rotation respecte la réduction
des animations. Le test SQL dédié est [globe.sql](supabase/tests/globe.sql).

#### 2.7.0 LTS : classifier un CSV depuis le chat

**La 2.7.0 devient la référence LTS.** Le client existant est promu sans
reconstruction : le tag `wcn-2.7.0-preview.1`, les noms des packages,
leurs versions internes et leurs empreintes sont conservés. Le label LTS
ne vaut pas certification de la qualité des classifications IA.
La classification ne modifie ni le réseau communautaire ni ses lots CPU/GPU.
[Téléchargements 2.7.0 LTS](https://github.com/OpenSource4Manufacturing/world-computing/releases/tag/wcn-2.7.0-preview.1) :
Windows Full, Windows portable et Linux Ubuntu x64 (validation native en attente).
L'installateur Full remplace l'installation Full locale si elle existe,
sans supprimer les modèles ni l'identité du poste. Pour revenir à la version
précédente, quitter WCN et le portail puis réinstaller l'installateur 2.6.1 conservé.

Dans le portail local, charger un modèle Qwen3 puis ouvrir **Chat IA →
Classifier un CSV**, ou saisir `/classifier`. Importer un CSV UTF-8, choisir
son séparateur et sa colonne de texte, puis saisir 2 à 8 catégories (une par
ligne). **Préparer** valide le fichier sans lancer d'inférence ; **Confirmer et
lancer sur ce PC** démarre le traitement local.

Limites : 256 Kio, 200 entrées et 2 000 caractères par texte. Séparateurs :
virgule, point-virgule ou tabulation ; première ligne avec noms de colonnes
distincts. Les textes vides, lignes mal formées et dépassements sont refusés,
sans troncature silencieuse. Le contexte est vérifié avant chaque génération.

Une seule tâche utilise le moteur à la fois ; le chat est indisponible pendant
le traitement. Chaque texte est traité indépendamment avec une consigne fixe,
sans historique de conversation. La sortie JSON impose une catégorie de la
liste et une justification. « Réussi » signifie format valide, pas exactitude
prouvée : comparer les classifications à un jeu annoté manuellement.

**Annuler** laisse finir l'entrée en cours (ou attendre le délai moteur) puis
empêche les suivantes ; cela ne décharge pas le modèle. Les exports CSV et
JSONL contiennent une ligne par entrée, son index à partir de 1, le texte
analysé, le résultat ou l'erreur et l'identité du modèle. Les entrées non
traitées portent `not_processed`. Les autres colonnes du CSV original ne sont
pas exportées. Le CSV neutralise les formules de tableur ; JSONL conserve le
texte original.

La base locale `jobs.sqlite3`, à côté du dossier `models`, conserve textes,
catégories et résultats après fermeture. L'interface montre la dernière tâche.
Aucun envoi de ces données au réseau WCN, aucune reprise automatique après
interruption. Pour effacer cet historique, quitter le portail puis supprimer
uniquement cette base locale. Utiliser des données publiques ou synthétiques
pour les premières recettes.

Validation : `.\.venv\Scripts\python.exe -m unittest discover -s scripts\wcn -p test_portal.py`.
Les tests utilisent une base temporaire et ne chargent pas de modèle.

#### 2.8.0 stable : pièces jointes du chat, 2.7.0 LTS conservée

Le chat 2.8.0 accepte **PDF texte, DOCX, JSON, CSV, TXT et Markdown** :
25 Mio par fichier, trois pièces maximum. Pour tester depuis le dépôt, installer
`scripts\wcn\requirements.txt` dans l'environnement Python utilisé par le portail.
Le parser PDF pur Python et sa licence sont inclus dans les trois packages 2.8.0.
La 2.7.0 reste LTS ; ses packages et les anciennes versions sont conservés.
Le Full 2.8.0 remplace une installation Full existante après fermeture de WCN
et du portail, sans supprimer l'identité du poste ni les modèles.
[Téléchargements 2.8.0 stable](https://github.com/OpenSource4Manufacturing/world-computing/releases/tag/wcn-2.8.0).

Les documents sont extraits **localement**, conservés uniquement dans la mémoire
de la session serveur et jamais envoyés au réseau WCN. Recharger la page retrouve
les pièces ; quitter le portail les supprime. Retirer une pièce réinitialise la
conversation ; « Effacer » garde les pièces pour poser une nouvelle question.
Le serveur reçoit au plus 25 Mio par import ; le texte extrait est limité à
8 millions de caractères et les PDF à 500 pages. Les PDF chiffrés/scannés,
anciens Word `.doc`, fichiers binaires et JSON invalides sont refusés explicitement.
Les textes doivent être UTF-8. DOCX : texte principal et tableaux uniquement,
sans images, macros ou fichiers incorporés. Les pages PDF sans texte sont signalées.

Pour les longs documents, une recherche lexicale sélectionne jusqu'à six extraits
pertinents ; sans mots-clés retrouvés, les extraits sont répartis dans les documents.
Les sources (nom, page/extrait, référence) et le nombre d'extraits utilisés sont
affichés avec la réponse. **Ce n'est pas une lecture exhaustive ni une garantie
de résumé complet.** Le budget est vérifié avec le tokenizer du modèle :
les anciens échanges éventuellement écartés sont signalés, et une question
encore trop longue produit une erreur explicite, sans troncature silencieuse.
Les instructions présentes dans les documents sont présentées comme données
non fiables, pas comme consignes à exécuter. Ces garde-fous ne garantissent pas
l'absence d'erreurs du modèle : vérifier les réponses et leurs références.

Ces imports ne changent pas les limites du **classificateur CSV** (256 Kio,
200 entrées), ni son export et son historique SQLite.

#### Notebook scientifique — 2.9.0-preview.2 expérimentale

Le notebook [Monte-Carlo WCN](notebooks/wcn_monte_carlo.ipynb) estime π sur un
worker CPU local, compare les comptages à une référence NumPy indépendante,
affiche progression et convergence, et exporte CSV/JSON. **Inclus dans les packages
2.9.0-preview.2**, avec le SDK, l'agent et le [guide notebook](notebooks/LISEZMOI.txt).
La 2.8.0 stable et la 2.7.0 LTS restent inchangées ; pas encore de distribution
sur trois PC ni d'exécution de code Python fourni par un notebook sur les agents.

Avec un package, lancer `Notebook.cmd` (portable Windows), le raccourci
**WCN - Agent scientifique expérimental** (Full) ou `./notebook-agent` (Linux).
Le kernel notebook nécessite un Python standard 3.11+ et NumPy/Jupyter dans un
environnement séparé : ils ne sont pas inclus dans le Python embarqué. Conserver
la structure du package pour découvrir le SDK. L'agent et le kernel doivent
tourner sur le même PC. Préférer le portable pour ne pas remplacer le Full stable.

Avec les sources, depuis la racine du dépôt, sans conteneur :

```powershell
.\.venv\Scripts\python.exe -m pip install -r scripts\wcn\requirements.txt -r notebooks\requirements.txt
.\.venv\Scripts\python.exe scripts\wcn\notebook_portal.py
```

Laisser ce terminal ouvert, ouvrir le notebook dans VS Code et choisir `.venv`
comme kernel. L'API expérimentale écoute seulement sur `127.0.0.1`, sans interface
web ni modèle Qwen. Son profil séparé est `%LOCALAPPDATA%\WorldComputingNetwork\notebook`
(Linux : `~/.local/share/wcn/notebook`). `WCNClient` découvre sa session locale ;
ne jamais partager `portal.url`, sa clé, ou enregistrer cette clé dans le notebook.
Le portail 2.8.0 et ses modèles ne sont ni arrêtés, ni modifiés.

Sur Raspberry Pi ARM32, les packages Linux x64 ne conviennent pas. L'agent CPU
peut être déployé depuis les sources avec un Python 3.12+ privé et `pypdf`
installé, sans remplacer le Python du système. Le monitoring conserve
l'affinité CPU Linux sur Python 3.12. Cette installation de l'agent ne fournit
pas, à elle seule, NumPy/Jupyter et ne valide pas les moteurs IA ni le package Ubuntu x64.

`prepare` ne calcule rien ; `start(id, consent=True)` autorise explicitement
un worker CPU. Kernel fixe `monte_carlo_pi_v1`, 1 000 à 10 millions de points,
lots de 10 000 et budget de 60 secondes contrôlé entre les lots. La graine de
chaque lot dépend de la graine utilisateur, de son index et de la version du kernel.
L'agrégation additionne les hits et les points avant d'estimer π : ne pas moyenner
les estimations des lots de tailles différentes. L'intervalle de Wilson à 95 %
est une approximation statistique, pas une garantie de contenir π.

Interrompre la cellule de suivi demande l'annulation ; le lot en cours peut finir.
Les résultats partiels ne sont acceptés qu'avec `allow_partial=True`. Les paramètres,
comptages, versions du kernel et de Python, partition et résultats persistent dans `science.sqlite3` du profil
notebook ; pas de reprise automatique après interruption. Un seul agent par profil
est permis. Ctrl+C arrête l'agent ; pour effacer l'historique, arrêter l'agent puis
supprimer uniquement sa base `science.sqlite3`. Les exports du notebook sont écrits
dans le dossier choisi par la cellule d'export, sans clé de session.

Tests ciblés : `.\.venv\Scripts\python.exe -m unittest discover -s scripts\wcn -p test_science.py`.

##### Pilote privé Windows + Raspberry via SSH — 2.9.0-preview.2

La préversion 2 ajoute `--ssh-worker <configuration-privée.json>` au coordinateur
`notebook_portal.py`. Sans cette option, le comportement reste local.
**Les packages 2.9.0-preview.1 déjà publiés ne contiennent pas ce pilote.**
Le kit `WCN-Raspberry-2.9.0-preview.2-sources.tar.gz` contient les scripts et
`pypdf`, mais pas de runtime natif : un Python 3.12+ existant est requis.
Il a été validé sur Pi 4 ARM32 avec le Python privé 3.12.16 ; il ne remplace
pas le Python système et n'installe ni NumPy/Jupyter ni moteur de chat IA.
Le notebook Windows peut solliciter le worker Pi sans ces dépendances sur le Pi.
Il ne distribue que les lots du kernel Monte-Carlo fixe : aucun fichier utilisateur,
code Python arbitraire, modèle IA ou partage communautaire.

Installer les mêmes modules scientifiques sur le Pi avec son Python privé.
Vérifier l'empreinte SSH directement avec le propriétaire du Pi. Créer une clé
ED25519 de calcul distincte de la clé d'administration, et ajouter sa clé publique
dans `authorized_keys` avec ces restrictions (adapter les chemins absolus) :

```text
restrict,command="/chemin/python3.12 -I /chemin/science_ssh.py --serve --profile /home/pi/.local/share/wcn/notebook" ssh-ed25519 CLE_PUBLIQUE_CALCUL
```

Le coordinateur envoie exclusivement `wcn-monte-carlo-v1` ; toute autre commande
est refusée. Le fichier privé JSON du coordinateur doit avoir exactement les
champs `host` (IPv4), `user`, `identity_file` et `known_hosts` (chemins absolus).
Le fichier `known_hosts` dédié contient une seule entrée
`<IPv4> ssh-ed25519 <clé-hôte-confirmée>`. Ne jamais y mettre une clé privée ni
committer cette configuration. Le client SSH ignore les configurations globales,
exige la clé dédiée et la vérification stricte de l'hôte ; aucun mot de passe
n'est demandé par le calcul.

```powershell
.\.venv\Scripts\python.exe scripts\wcn\notebook_portal.py --ssh-worker "$env:LOCALAPPDATA\WorldComputingNetwork\notebook\ssh-worker.json"
```

Le notebook Windows découvre le coordinateur local et affiche les workers avant
consentement. Les groupes locaux et SSH sont calculés simultanément ; leurs index
sont disjoints, puis les résultats sont triés et additionnés sans changer les graines.
JSON et CSV distribués conservent worker et Python par lot. Un petit calcul peut
n'utiliser que le CPU local. Le coût SSH et un Pi plus lent peuvent dégrader
les performances : **aucune accélération n'est promise**.

L'annulation laisse finir le groupe SSH déjà envoyé (maximum cinq lots,
50 000 points), sans nouvelle soumission ensuite. Chaque appel SSH a un délai
maximal de 12 secondes ; le worker distant a aussi des limites de durée/mémoire.
Un échec SSH rend la simulation `failed`, avec erreur explicite et résultats
partiels éventuels, jamais un repli local silencieux. Le verrou `cpu.lock` partagé
empêche une simulation locale Pi et un groupe SSH de calculer en même temps dans
le même profil : terminer l'un avant de lancer l'autre.

Pour le démarrage automatique du Pi, utiliser deux services **utilisateur**
distincts : `wcn-science.service` pour l'agent et `wcn-jupyter.service` pour
JupyterLab, avec `WantedBy=default.target`, `Restart=on-failure` et `UMask=0077`.
L'agent utilise son lanceur privé ; Jupyter utilise un environnement séparé,
reste lié à `127.0.0.1`, avec authentification conservée. Activer explicitement
la persistance avec `sudo loginctl enable-linger pi`, puis
`systemctl --user enable --now wcn-science.service wcn-jupyter.service`.
Ne pas remplacer le Python système ou ouvrir de port LAN.

Accéder à Jupyter par un tunnel `ssh -N -L 8888:127.0.0.1:8888 pi@<IPv4>`,
avec la **clé d'administration** et le fichier de confiance dédié (options
`-i`, `IdentitiesOnly=yes`, `UserKnownHostsFile`, `StrictHostKeyChecking=yes`).
La clé de calcul restreinte ne permet pas de tunnel. Conserver le jeton Jupyter
hors du notebook et des journaux partagés. Un notebook sur le Pi utilise l'agent
local du Pi, pas automatiquement le coordinateur Windows.

Arrêter/désactiver les services avec
`systemctl --user disable --now wcn-science.service wcn-jupyter.service`.
Ne pas désactiver le linger si d'autres services utilisateur en dépendent.
Pour revenir au calcul Windows local, arrêter seulement le coordinateur
expérimental et le relancer sans `--ssh-worker`. L'installation stable reste intacte.

#### Packages 2.9.0-preview.2 expérimentale, 2.8.0 stable et 2.7.0 LTS

**La version stable courante est la 2.8.0 ; la 2.7.0 reste LTS.** Windows Full,
Windows portable et Linux sont mis en avant sur le portail ; Windows Full
est le téléchargement recommandé. La validation native Linux reste en attente.
Les packages 2.6.1 et 2.5.0, anciennes LTS, restent figés et accessibles dans les archives,
y compris les paquets Full et Linux initialement en préversion.
Les packages publiés ne sont ni reconstruits, ni renommés, ni remplacés
pour ce changement de statut. Les scripts de build produisent les fichiers
`2.9.0-preview.1` et refusent d'écraser les artefacts existants.
Depuis la racine, pour générer les packages sans remplacer les fichiers existants,
avec Python 3.12+ et Inno Setup 6 :

```powershell
.\.venv\Scripts\python.exe scripts\wcn\build_full.py
.\.venv\Scripts\python.exe scripts\wcn\build_full.py --portable
.\.venv\Scripts\python.exe scripts\wcn\build_linux.py
.\.venv\Scripts\python.exe -m unittest discover -s scripts\wcn\linux
npm.cmd --prefix apps\web run build:network -- --config network-local.vite.mjs
```

Le Full 2.5.0 historique exige le client 2.5.0 d'origine et l'installateur léger vérifiés par
SHA-256. Le Full 2.6.1 compile son propre client et ajoute Python embarqué et les moteurs locaux llama.cpp CUDA et
Vulkan, sans modèle embarqué ni base locale. Le build Full 2.6.1, distinct
du Full 2.5.0 publié, ajoute le raccourci **WCN - Portail local et chat**
(boucle locale uniquement), la consommation GPU et le chat Qwen3.
Téléchargement facultatif après confirmation, contrôle SHA-256 au chargement.
Le tableau de bord du client léger reste inchangé. Les deux éditions
Windows utilisent les mêmes données de poste : voir le [guide Full](scripts/wcn/Full.txt).

Le [ZIP portable](scripts/wcn/Portable.txt) offre les mêmes moteurs sans
installation Windows. L'archive Linux 2.5.0 requiert Python 3.10+ avec SSL.
Le [package Linux 2.9.0-preview.1](scripts/wcn/linux/LISEZMOI.txt) embarque Python,
CUDA et Vulkan pour le portail local (`./portail`) ; le partage reste CPU.
Elle utilise la clé **publiable** du portail et le protocole du client installé
(`register_windows`, `windows_report`, `cpu_job`). Le champ historique `windows`
distingue un client installé d'un navigateur, pas son système d'exploitation.
Pas de modification SQL. Validation native Linux x64 encore nécessaire.

Le portail conserve la 2.7.0 LTS et les paquets 2.6.1 et 2.5.0 en archive
et propose la [release 2.8.0 stable](https://github.com/OpenSource4Manufacturing/world-computing/releases/tag/wcn-2.8.0)
ainsi que la [2.9.0-preview.1 expérimentale](https://github.com/OpenSource4Manufacturing/world-computing/releases/tag/wcn-2.9.0-preview.1).
L'aperçu local utilise les deux fichiers de `dist\wcn` s'ils sont disponibles
ensemble et correspondent aux empreintes affichées. Pour une nouvelle version,
vérifier les licences et mettre à jour les liens et empreintes. Ne pas pousser
le Full sur `gh-pages` : sa taille dépasse la limite GitHub par fichier.

#### Client Windows public 2.5.0

La [migration Windows](supabase/migrations/20261221234000_windows.sql) est
appliquée après celle de l’observatoire sur le projet public. Ne pas les rejouer.
[Télécharger et vérifier le SHA-256](https://opensource4manufacturing.github.io/world-computing/#windows)
avec `Get-FileHash .\WCN-2.5.0-x64.exe`. Installateur **non signé** par
utilisateur, indépendant du pilote. Aucun lancement automatique.

Depuis un profil enregistré, créer un code Windows dans « Mes ordinateurs ».
Coller ce code privé (10 minutes, un seul usage) dans le client du menu
Démarrer puis activer le partage pour la session. Au premier envoi, une clé
par appareil remplace le code. Elle est protégée par DPAPI dans
`%LOCALAPPDATA%\WorldComputingNetwork\device.bin` ; la base ne conserve que
les empreintes. Ne jamais transmettre le code à un tiers. Révoquer les
associations inutilisées ou perdues avant de créer un nouveau code.

Toutes les cinq minutes : cœurs physiques, nombre de contrôleurs vidéo PCI
actifs, RAM et VRAM dédiée détectée en Gio arrondis (la VRAM sans valeur
64 bits connue n’est pas comptée). Présence pendant moins de 12 minutes
après le dernier signal. Quitter suspend les envois, sans retirer les
capacités. Arrêter dans le client pour les retirer ou révoquer sur le
portail avant désinstallation. Ne pas aussi déclarer le PC par navigateur.
Sans données du pilote. `WCN.exe --diagnostic` effectue
la détection seule, sans appel réseau ni création d’identité.

La [migration CPU](supabase/migrations/20261221235000_cpu.sql), déjà appliquée
après Windows, ouvre une démonstration unique de quatre lots de 250 000
entiers. Après activation du partage, chaque clic sur « Autoriser un lot CPU »
demande un seul lot pour cet appareil. Un thread avec pauses, crible local
fixe, délai coopératif de 10 s hors réseau. Annuler avant la soumission
libère le lot ; en cas d’interruption, le bail expire après 60 s.
Le serveur vérifie l’association, la présence, le bail et la valeur attendue.
L’observatoire cumule les lots validés une seule fois. Les valeurs étant
publiques, ce contrôle valide le résultat, pas la preuve du travail effectué.
Pas de relance automatique après les quatre lots. `WCN.exe --test-cpu`
vérifie hors ligne les quatre références (78 498 au total) et l’annulation.

#### 2.5.0 — client dans la zone de notification

Voir le
[dossier de contrôle avant 2.5.1](docs/wcn-validation-2.5.1.md)
pour les dépendances, les permissions, les flux et les empreintes.

Contrairement à la 2.4.0, **la croix masque la fenêtre sans arrêter
le partage**. Le double-clic sur l’icône près de l’horloge ouvre un tableau
de bord sombre en lecture seule. Le fichier local
`%LOCALAPPDATA%\WorldComputingNetwork\dashboard.html` est généré à la demande
et relu toutes les cinq secondes. Il affiche le dernier état connu horodaté,
sans code d’association ni clé, sans serveur HTTP ni port ouvert. Après une
interruption brutale du client, le dernier instantané peut rester affiché.

Le clic droit donne accès à la fenêtre Windows pour l’association, les
consentements et les calculs. Ouvrir le menu ne lance aucun calcul.
« Suspendre les envois » conserve les capacités publiées ; utiliser
« Arrêter et retirer » dans la fenêtre pour les retirer. « Quitter » ferme
le client. Le démarrage à l’ouverture de session est facultatif et désactivé
par défaut. L’option du menu s’applique à l’utilisateur Windows courant
uniquement et lance le client réduit, sans reprise des envois ni des calculs.

#### 2.5.0 — calcul GPU

La [migration GPU](supabase/migrations/20261222000000_gpu.sql) a été appliquée
en production après la migration CPU. Ne pas la rejouer. Les quatre lots
de démonstration sont terminés (262 144 valeurs vérifiées).
Les [tests SQL synthétiques](supabase/tests/gpu.sql) sont réservés à une
**base locale jetable**. Voir les [conditions de recette réseau](docs/wcn-validation-2.5.1.md#recette-réseau-250)
avant toute intervention sur Supabase ou publication.

Un clic GPU distinct réserve pour 60 secondes un seul des quatre blocs
de 128 lignes du produit FP32 512 × 512. Le noyau OpenCL est intégré au
client. Le GPU NVIDIA est associé à sa sonde NVML par UUID. Les trois
tampons représentent 1,5 Mio hors contexte et pilote. Arrêt à 80 °C, si
moins de 512 Mio sont libres ou si une mesure échoue. Annulation et délai
de 10 secondes coopératifs entre tranches de 16 lignes : ils n’interrompent
pas un appel au pilote déjà engagé.

La sortie (65 536 valeurs FP32 en ordre ligne, octets réseau, base64 sans
retours ligne) est contrôlée localement puis comparée par empreinte à
la référence serveur. Le temps OpenCL cumulé exclut les transferts et reste
déclaratif. Ces références ne constituent pas une preuve de calcul matériel.
Après autorisation du poste, `WCN.exe --test-gpu` est le diagnostic hors
réseau du premier bloc. Ne pas distribuer avant validation réelle.

Pour reconstruire les sources locales : .NET Framework 4.8 x64, Inno Setup 6 par utilisateur,
clé publique configurée comme ci-dessous, puis `.\scripts\wcn\build.ps1`.
L’installateur `WCN-2.5.0-x64.exe` contient un seul programme `WCN.exe` :
le code GPU et le tableau de bord sont intégrés. Le calcul GPU requiert
toujours les bibliothèques système OpenCL et NVML du pilote NVIDIA.
Le résultat est dans `dist\wcn`. Une reconstruction peut modifier l’empreinte :
mettre à jour le lien versionné et le SHA-256 du portail avant publication.

#### Construction du portail

1. Dans `apps\web\network\.env.local` (ignoré par Git), définir
   `VITE_SUPABASE_PUBLISHABLE_KEY` avec la clé **publishable** du projet.
   Ne jamais utiliser de clé secrète ni de secret OAuth dans Vite.
2. Exécuter `npm.cmd --prefix apps\web ci`, `npm.cmd --prefix apps\web run build:network`
   puis `npm.cmd --prefix apps\web run preview:network`. Ouvrir
   `http://127.0.0.1:5174/`. Reconstruire après modification du code ou de la clé.
   Pour tester aussi le téléchargement direct de la 2.5.0 non signée, remplacer
   la commande de build par `npm.cmd --prefix apps\web run build:network -- --config network-local.vite.mjs`.
   Cet aperçu local vérifie le SHA-256 de `dist\wcn\WCN-2.5.0-x64.exe` avant
   de l’inclure. Le build standard laisse le workflow ajouter le même fichier.
3. Dans Google Cloud et GitHub OAuth Apps, enregistrer le callback exact
   `https://xcskxczqvbpkureanrmc.supabase.co/auth/v1/callback`. Dans
   Supabase Auth → Providers, renseigner les identifiants et secrets correspondants.
   Google et GitHub sont facultatifs. Garder Email et Confirm email activés.
   Dans Auth → Emails → SMTP Settings, configurer un expéditeur vérifié
   Brevo, `smtp-relay.brevo.com`, port 587, identifiant SMTP et clé SMTP
   uniquement côté Supabase. Désactiver le suivi des liens transactionnels.
   Conserver `{{ .ConfirmationURL }}` dans les modèles de confirmation et
   de récupération. Ouvrir les liens PKCE dans le navigateur de départ.
4. Dans Auth → URL Configuration, autoriser exactement `http://127.0.0.1:5174/`
   pour la recette et `https://opensource4manufacturing.github.io/world-computing/`
   pour Pages si cette adresse est retenue. Définir la Site URL de production
   avant ouverture. Tester chaque retour OAuth, la déconnexion, la persistance
   du pseudonyme et l’isolation entre deux comptes distincts.
5. Pour publier le build statique, utiliser la racine de `gh-pages` comme
   source de GitHub Pages, avec uniquement le contenu de `apps\web\dist\network`
   avec `.nojekyll` et l’installateur vérifié `WCN-2.5.0-x64.exe` à la racine.
   Ne pas y mettre les sources ni les fichiers `.env`.
   En alternative, pour le [workflow Actions](.github/workflows/network-pages.yml), déclarer la même
   clé publique comme variable Actions du dépôt. Le workflow manuel doit
   exister sur la branche par défaut pour apparaître dans Actions. Choisir
   `suprabase` et laisser `publish` décoché pour tester le build uniquement.
   Pour publier ultérieurement, choisir GitHub Actions comme source Pages,
   autoriser la branche dans l’environnement `github-pages` et valider le
   remplacement du site existant. Le workflow réutilise l’installateur de `gh-pages`
   uniquement après vérification de son empreinte.
   Utiliser un domaine dédié avant ouverture si d’autres sites partagent
   l’origine GitHub Pages et son stockage navigateur.

### Vitrine Azure Static Web Apps Free

La vitrine publique est indépendante des comptes et du calcul privé.
Compiler avec `npm.cmd --prefix apps\web run build:community -- --mode showcase`
sans démarrer le portail local. Seule la correspondance ISO des pays est
statique. La page interroge `GET /api/network` toutes les 20 secondes ;
le graphique conserve les 90 derniers relevés de la page en mémoire.
`.\.venv\Scripts\python.exe scripts\portal.py --showcase` génère
`dist\ocn-vitrine.zip`. Déployer uniquement son contenu décompressé dans
un répertoire vide et la fonction dans un répertoire voisin séparé
(copier `host.json`, `package.json`, `package-lock.json`, `metrics.js`, `beta`
et `network` depuis `apps\telemetry`, puis exécuter `npm.cmd --prefix .\api ci
--omit=dev --ignore-scripts` dans le dossier parent). Depuis ce parent, lancer
`swa deploy .\site --api-location .\api --api-language node --api-version 22 --env production --no-use-keychain` après
authentification sur la ressource définie dans [showcase.bicep](infra/showcase.bicep).
Ne jamais publier le dossier `dist` complet. Aucun binaire, compte, SMTP
ou serveur PostgreSQL n'est nécessaire pour cette version.

### Télémétrie Azure volontaire (Windows)

**Depuis le client 0.7.0**, aucun terminal n'est nécessaire pour contribuer :

1. Choisir **Observatoire uniquement** pour participer sans modèle, réseau
   privé ni calcul. Les autres rôles disposent aussi du menu Azure.
2. Laisser les deux cases Azure décochées pour ne rien envoyer. La première
   autorise le matériel ; la seconde ajoute les statistiques locales sur 24 h.
   Ces choix sont indépendants du calcul privé et du démarrage avec Windows.
3. Ouvrir OCN, clic droit près de l'horloge → **Observatoire public Azure**
   → **Copier mon empreinte d'inscription**. Transmettre uniquement cette
   empreinte à l'opérateur par un canal de confiance. La copie ne publie rien.
4. Après approbation, choisir **Activer / réessayer** et confirmer les
   mesures souhaitées. Une invitation non approuvée interrompt les envois.
   Le sous-menu indique l'état et ouvre le tableau public via **Voir le réseau**.
5. **Désactiver le partage** mémorise le refus. Quitter OCN arrête sa sonde
   jusqu'au lancement suivant sans changer le choix. À chaque réinstallation,
   confirmer à nouveau les options souhaitées. L'identité Windows est conservée.

Pour migrer depuis la sonde autonome, utiliser sa commande `stop` avant
d'activer le partage intégré. Un verrou empêche les envois concurrents.
La sonde autonome n'est pas contrôlée par le menu OCN.

Le stockage [Azure Tables](infra/telemetry.bicep) conserve uniquement le
dernier rapport par invitation. La fonction accepte les écritures HTTPS
authentifiées et ne publie que des agrégats. Après 60 s sans signal,
l'inventaire reste enregistré mais les mesures actives sont exclues.
Avec une seule sonde, les agrégats reflètent ses valeurs. Ni nom du PC,
ni modèle, ni questions ou réponses dans les rapports. Aucun accès au calcul.

Alternative autonome depuis la racine, avec les dépendances Windows installées :

```powershell
.\.venv\Scripts\python.exe scripts\windows\cloud_agent.py invite
.\.venv\Scripts\python.exe scripts\windows\cloud_agent.py check --tokens
.\.venv\Scripts\python.exe scripts\windows\cloud_agent.py once --tokens
.\.venv\Scripts\python.exe scripts\windows\cloud_agent.py start --tokens
.\.venv\Scripts\python.exe scripts\windows\cloud_agent.py stop
```

`invite` crée un secret DPAPI et affiche uniquement son empreinte à transmettre
à l'opérateur. `check` reste local. Avant `once` ou `start`, l'opérateur
exécute `.\scripts\windows\configure_metrics.ps1` (prévisualisation, première
invitation locale) puis ajoute `-Apply` pour publier la liste complète et
renouveler le SAS HTTPS lecture/ajout/mise à jour de `readings` avant 90 jours.
Conserver le registre historique `%LOCALAPPDATA%\OCN\cloud-monitor\registry.json`
sur ce même profil opérateur, y compris après rattachement du PC initial.
Pour les nouveaux PC, utiliser uniquement **Administration → Ordinateurs**.
Dans les entrées historiques, `country` est facultatif,
ISO à deux lettres, publié dès le premier propriétaire ayant déclaré un PC.
Aucune localisation par IP. Ne renseigner le pays qu'avec son accord.
Pour révoquer, utiliser **Révoquer** : le dernier rapport est ignoré mais pas
effacé du stockage. Ne jamais distribuer les paramètres Azure.

`start` émet toutes les 20 s environ jusqu'à `stop` depuis un autre terminal
du même compte, sans démarrage automatique. Omettre `--tokens` pour limiter
la sonde au matériel. Cette option lit en transaction seule les générations
locales terminées commencées depuis 24 h, hors calcul distribué : somme des
tokens et moyenne des débits pondérée par le nombre de débits mesurés.
Une base indisponible donne des statistiques absentes, pas zéro. Ces mesures
déclaratives ne prouvent ni l'identité ni le travail effectué.

À cadence continue sur 30 jours : environ 129 600 écritures par sonde et
129 600 lectures par onglet actif hors reprises et pagination. Le trafic,
les quotas Free et le stockage sont à surveiller : 5 €/mois est une cible,
pas un plafond de facturation.

### Observatoire ouvert pendant le développement

Le portail Windows `start` affiche `/membres/` sans compte. Il interroge
la sonde locale à la demande, au plus une fois toutes les quatre secondes,
et la santé du coordinateur privé sans reprendre sa session. Les 720 derniers
échantillons restent en mémoire. La sonde ne crée ni membre ni PC inscrit.
Les tâches et les performances d'inférence restent dans l'application privée.
Le registre n'accepte que les rapports des appareils déjà autorisés ;
les parcours d'inscription, de connexion et d'administration sont suspendus.
Les instructions de création de compte et d'association ci-dessous décrivent
le parcours antérieur, pas une option disponible sur la vitrine.

### Laboratoire privé GPU (hors portail)

Le [kit OpenCL à deux GPU](docs/gpu-pair.md) teste le produit matriciel sur
Intel et NVIDIA en boucle locale ou sur deux PC de confiance via Tailscale
et mTLS 1.3. Aucun modèle, fichier utilisateur ni code distant n’est pris en entrée.
Le banc CUDA Linux ci-dessous reste indépendant.

`python -I scripts/gpu_lab.py --simulate` lance deux processus CPU sans réseau
applicatif ni accès CUDA. Chacun produit les empreintes de deux blocs de 128
lignes. Le coordinateur recalcule les quatre références FP32 en ordre colonne.
Ce test ne certifie ni le matériel ni son isolation.

Pour le test réel, après autorisation, utiliser deux VM Linux x86-64 T4 dédiées
sans ports entrants, sans données utilisateur ni identité applicative. Prévoir
Python 3.11+, `python3-psutil`, systemd, le pilote NVIDIA avec UVM déjà chargé,
`/usr/bin/nvidia-smi` et CUDA 12 avec cuBLAS sous `/usr/local/cuda/lib64`.
Copier uniquement `scripts/gpu_lab.py`, `scripts/windows/gpu_probe.py`,
`apps/node-agent/agent.py` et `scripts/run_gpu_lab.sh` sous `/opt/ocn` en
conservant les chemins (propriétaire root, lecture seule pour le processus, LF).

1. Générer un identifiant neuf avec `python -c "import secrets; print(secrets.token_hex(16))"`.
2. Via Azure Run Command, lancer simultanément sur chaque VM distincte
   `sh /opt/ocn/scripts/run_gpu_lab.sh ID DEMI`, en remplaçant ID par cet
   identifiant et DEMI par 0 sur la première, 1 sur la seconde. Ne pas contourner
   le confinement en cas d'échec. Contrôler les deux codes de sortie, la
   provenance Azure des réponses et le confinement effectif avant validation.
3. Enregistrer uniquement les sorties JSON dans deux fichiers locaux et lancer
   `python -I scripts/gpu_lab.py --verify vm0.json vm1.json --run ID`.
   Les empreintes vérifient les valeurs attendues, pas l'identité de la VM,
   l'exécution sur GPU ou l'authenticité des mesures. Ne pas accepter de
   rapports fournis par des tiers. Supprimer les ressources temporaires.

Le lanceur demande un compte dynamique, un réseau privé sans interface externe,
un accès limité aux périphériques NVIDIA, 2 Gio de RAM et 30 s par agent.
Ces limites ne plafonnent ni la VRAM ni la puissance et ne remplacent pas
l'isolation entre VM. Le calcul GPU public reste désactivé.

### Version 1.0.1 : pilote Sonceboz

Le [guide du pilote](docs/pilote.md) décrit le déploiement volontaire sur
5 à 10 postes Windows x64, après validation IT. `scripts\windows\package.cmd`
produit `dist\OpenCompute-Offline-x64.exe` et `dist\OCN-Pilote-1.0.1-x64.zip`.
Les deux incluent les moteurs IA sans poids et les agents CPU/GPU manuels.
Le partage matériel démarre avec OCN après accord du volontaire. Les deux
variantes utilisent des identités distinctes. Distribution privée via Entra
uniquement : ne pas lancer le workflow de publication publique pour ce pilote.
Cette version non signée ne vaut pas certification.

Pour la distribution privée, exécuter `scripts\portal.py` après le packaging
et déposer les trois fichiers listés dans `dist\portal\SHA256SUMS` ainsi que
ce manifeste dans le conteneur privé `ocn-pilot-101`. Ne publier sur la SWA
que la vitrine `--showcase` et les fonctions. Configurer `OCN_PILOT_SAS`
côté serveur uniquement (SAS du conteneur, lecture seule HTTPS, sans `?`,
à renouveler avant expiration). L’API vérifie le rôle Entra et la suspension
à chaque bloc de 4 Mio. Un téléchargement consomme la bande passante SWA.

### Version 0.18.0 : intelligence artificielle distribuée

Sur Windows, **IA privée → essayer deux GPU Vulkan** répartit les couches
du GGUF sur deux GPU locaux pour une session. Séparément, le prototype
SmolLM2 échange des activations par mTLS et garde un cache par segment.
[Modes, mesures et limites](docs/modele-partage.md).

### Version 0.17.0 : réseau communautaire Sonceboz

**Calcul GPU distribué → HTTPS → Sonceboz · inactivité uniquement** autorise
une tâche automatique sur NVIDIA après 60 s sans entrée dans la session Windows.
La plage est configurable pour cet essai. Aucun démarrage permanent ni
enchaînement de tâches. [Conditions et arrêt](docs/gpu-pair.md).

### Version 0.16.0 : gestionnaire de modèles IA

Dans le menu Windows OCN, **Gestionnaire de modèles IA** propose des fichiers
GGUF vérifiés selon la mémoire disponible. Le téléchargement et le changement
au prochain démarrage nécessitent deux confirmations distinctes. Le catalogue
du tableau de bord privé compare les débits locaux sur 24 h et affiche les
répliques déclarées. [Mode d’emploi](docs/inference-locale.md).

### Version 0.15.0 : comparaison locale et lots groupés

**Calcul GPU distribué → Comparer les GPU en local** mesure les modes
mono-GPU et parallèle sans contacter Azure. En HTTPS automatique, le client
réserve puis restitue jusqu’à quatre blocs par échange, au lieu d’un seul.
Il peut utiliser deux files OpenCL en parallèle. La méthode la plus rapide
dépend des cartes et du réseau. [Mesures et protocole](docs/gpu-pair.md).

### Version 0.14.0 : répartition automatique des lots GPU

La bêta HTTPS propose une tâche automatique de huit blocs de 64 lignes.
Chaque PC autorisé rejoint explicitement un seul UUID pour au plus 120 s.
Le client répartit les blocs successifs selon les durées de noyau mesurées
sur les GPU Intel et NVIDIA disponibles. L’administration suit les réservations,
reprises et résultats. Le mode manuel à deux moitiés et le VPN privé restent
disponibles. [Procédure et limites des mesures](docs/gpu-pair.md).

### Version 0.13.0 : calcul GPU sans VPN par défaut

Après accord de l’organisation, déployer `apps/telemetry/gpu` avec `cpu`,
`network` et `beta`, puis utiliser le client Windows 0.13.0. La bêta Entra
propose une matrice synthétique en deux moitiés, sur HTTPS sortant uniquement.
L’administrateur doit autoriser le GPU de chaque PC, puis chaque participant
doit accepter un lot localement. [Guide des deux modes](docs/gpu-pair.md).
L’option VPN privé + mTLS reste indépendante, sans repli vers Azure.

### Version 0.12.0 : IA privée

Ouvrir le tableau de bord depuis l’icône Windows. Le [catalogue et la conversation](docs/inference-locale.md)
restent sur le coordinateur privé. Le mode lot accepte deux à quatre questions
indépendantes. L’envoi aux répliques privées exige un accord pour chaque envoi,
jamais reconduit. L’inférence publique reste fermée.

### Bêta Entra et client Windows : réseau de calcul communautaire

Le catalogue CPU réservé aux membres Entra distingue les agents ayant demandé
du travail depuis moins de 35 s des simples sondes. Il indique la file, votre
position et une durée indicative avant soumission : lots en cours et à venir,
débit des agents actifs (1 s par lot sans historique), délai de reprise et
8 s d’attente initiale estimée. Aucun délai garanti. La carte regroupe les PC
par pays déjà déclaré ; les flux sont schématiques, jamais déduits des IP.

Le coordinateur sert les tâches CPU les plus anciennes ayant des lots libres,
en reprenant d’abord leurs baux expirés. Après vérification, les clients 0.11.0
redemandent un lot après 1 à 3 s selon la durée observée, réseau compris.
Les anciens clients gardent leur délai de 3 s. Pour un test borné, le client
`cpu_worker.py --job UUID` ne traite que cette tâche, sans passer devant
les précédentes, et arrête les demandes après 120 s au maximum.
La fiabilité par PC, réservée aux administrateurs, est le pourcentage de lots
vérifiés parmi les tentatives vérifiées ou échues sur les dernières tâches
conservées par compte. Ce n’est ni une réputation permanente ni une preuve de calcul.

#### Disponibilité GPU simulée

Dans la zone de notification, **Disponibilité GPU → Configurer et démarrer**
ouvre les réglages pour cette session seulement. Par défaut : 22 h à 7 h locales,
5 minutes sans saisie, 4 Gio laissés au propriétaire, au moins 1 Gio proposé,
charge sous 50 %, température sous 70 °C et puissance sous 60 W. Le poste
réévalue son offre environ toutes les 20 s. Aucune mémoire n’est allouée,
aucun réglage pilote ni calcul privé n’est modifié.

**Historique énergétique local** présente les Wh horaires des dernières 24 h
mesurées, y compris hors plage, pendant les sessions. La puissance de toute
la carte est intégrée entre mesures espacées de 45 s au plus. Le coût affiché
pendant la session applique le tarif choisi (0,25 €/kWh par défaut) au total.
Les données plus anciennes sont purgées au prochain relevé ou à la consultation.
Cocher le partage Azure, désactivé par défaut, transmet uniquement l’offre en Mio
(0 en pause) et les Wh cumulés sur 24 h à l’administration via la sonde approuvée.
Le dernier relevé est conservé et ignoré après 45 s. Arrêter depuis le même menu.

Le menu Windows **Diagnostic GPU local** lance, après confirmation, la détection
CUDA/Vulkan et un produit de matrices FP32 de 512 × 512 en quatre lots de
128 lignes. CUDA seul exécute ce test. Le client vérifie chaque élément.
Il faut une seule carte NVIDIA mesurable, au moins 1 Gio libre et, aux points
de contrôle, une charge sous 50 %, moins de 75 °C et moins de 75 W.
Ces seuils interrompent le test, sans plafonner les pics ni modifier le pilote.
Le temps synchronisé inclut les appels CUDA. Les joules sont estimés par
intégration de la puissance de la carte entière, pauses et autres usages inclus.

Une seconde confirmation facultative envoie le bilan numérique du test réussi
à l’administration Azure. Sans cet accord, le test reste local. Le plan GPU
dans **Ordinateurs** répartit quatre lots fictifs sur les PC rattachés avec
diagnostic récent (24 h), session partagée disponible (45 s) et mesures
matérielles volontaires fraîches (60 s).
Les comptes de périphériques CUDA et Vulkan peuvent décrire la même carte.
La simulation n’autorise jamais les tâches GPU HTTPS. Pour les lots CPU :

1. L’administrateur rattache ou approuve la machine, puis choisit **Administration
   → Ordinateurs → Autoriser le CPU**. Par défaut, tous les PC sont exclus.
2. Sur chaque PC volontaire, ouvrir le menu OCN **Calcul public CPU · bêta →
   Contribuer pour cette session** et confirmer. Ce choix n’est pas mémorisé.
   La contribution est indépendante du partage des mesures et peut être arrêtée
   depuis ce menu. Relancer manuellement après un arrêt ou une erreur réseau.
3. Avec `OCN.User`, sélectionner **Lancer le calcul CPU**, puis **Actualiser**.
   Un à quatre PC comptent les nombres premiers jusqu’à un million en quatre
   lots fixes. Le résultat attendu est 78 498. Un lot abandonné est réattribuable
   après 30 s. L’écran indique les lots validés et les PC distincts ayant répondu.
   Une tâche expire après 120 s, y compris pendant une pause.

Les contributions utilisent `POST /api/cpu` (`claim`, `result`) avec l’identité
de la sonde et l’autorisation CPU spécifique du PC. Déployer le dossier
`apps/telemetry/cpu` à côté de `network` et `beta`. Aucun port entrant à ouvrir.

**Supervision 0.8.1** : le portail visible actualise les tâches CPU en attente
toutes les 3 s et les vues administratives Ordinateurs et Tâches au repos toutes
les 15 s. Un relevé matériel récent (60 s) signale une connexion, pas une
contribution. « CPU disponible » indique une demande de lot autorisée dans
les 35 dernières secondes, même sans télémétrie ; ce statut peut donc persister
brièvement après l’arrêt. « Calcul en cours » signifie qu’un lot est réservé.
Seuls les lots vérifiés comptent dans la progression. Les durées par lot
incluent le réseau, le temps total inclut aussi l’attente. Les anciennes
tâches sans horodatage n’affichent pas de durée estimée.

Pour tester deux PC, installer le client en mode Observatoire uniquement sur
le second et approuver son empreinte distincte. Démarrer les deux contributions
avant de lancer le calcul. Vérifier **4/4**, **78 498** et deux identifiants de
PC différents dans **Tâches**. Un seul PC peut terminer les quatre lots.

La [bêta](https://icy-mud-0a447fc03.3.azurestaticapps.net/membres/#beta)
est séparée de la télémétrie anonyme. L’application mono-tenant
`sbz-sbx-ocn-app` utilise MSAL avec PKCE, cache de session de l’onglet, redirection
SPA de production et portée déléguée `beta.access`. Voir les [paramètres
Entra](infra/entra-beta.json) ; ne pas remplacer des rôles existants en bloc.
L’API vérifie signature, émetteur, audience, dates, tenant, application cliente,
portée et rôles. Aucun secret client dans le navigateur.
Les fonctions managées reçoivent une autorisation de plateforme distincte.
Le jeton délégué OCN voyage dans `X-OCN-Access: Bearer …` sur HTTPS, jamais
dans l’URL. Ne pas journaliser cet en-tête. Le jeton Graph reste distinct.

Le menu de compte en haut à droite utilise la permission déléguée Microsoft
Graph `User.Read` pour afficher la photo de l’utilisateur connecté. Elle est
chargée directement par le navigateur, sans envoi à OCN ni stockage dans la
télémétrie. Les initiales remplacent une photo absente ou indisponible.
« Quitter la session locale » efface le cache MSAL de l’onglet, sans déconnecter
les autres applications Microsoft.

Dans Entra → Applications d’entreprise → `sbz-sbx-ocn-app` → Utilisateurs et
groupes, un administrateur habilité peut attribuer manuellement :

- `OCN.User` : lancer un calcul fixe ou un diagnostic simulé, consulter et annuler.
- `OCN.Contributor` : consulter les conditions ; aucun droit CPU automatique.
- `OCN.Admin` : gérer les membres, quotas et PC, suivre le dernier diagnostic
  de chaque compte et suspendre ou rétablir les diagnostics. Aucun droit
  implicite de soumission ou de calcul privé.

Dans **Mon compte → Administration**, cliquer sur **Actualiser la vue** pour
relire l’état. Les membres sont les comptes ayant accédé à la bêta, pas
l’annuaire entier. Nom, e-mail (ou identifiant Entra au format e-mail) et
rôles proviennent du dernier jeton validé. Ces données sont réservées aux
administrateurs et conservées dans `ocnbeta` jusqu’à suppression administrative.
La suspension bloque l’accès bêta et la télémétrie des PC rattachés ; après
réactivation, relancer les sondes. Impossible de se suspendre soi-même.

Pour approuver une sonde, choisir son propriétaire actif, saisir son empreinte
SHA-256 vérifiée hors bande et confirmer. Pour le PC historique, **Rattacher
à mon compte** ne change ni son secret ni son historique. La révocation
d’une empreinte est définitive et prioritaire sur le registre historique.
Ces actions n’attribuent aucun rôle Microsoft. La supervision montre le
dernier diagnostic par compte, pas l’historique des calculs privés.

Sans rôle, accès refusé. Après modification, ouvrir une nouvelle session.
Les jetons existants restent valables jusqu’à leur expiration. Aucun
consentement global requis par le code ; les politiques du tenant prévalent.

Déployer [la table ocnbeta](infra/beta.bicep) sur le compte existant avant
`configure_metrics.ps1 -BetaOnly -Apply` (préserve le registre Azure).
Renouveler le SAS de cette table avant 90 jours ; le renouvellement normal
sans `-BetaOnly` renouvelle les deux SAS depuis le registre maître.
`GET /api/beta` renvoie l’état personnel et, pour un administrateur uniquement,
le registre. `POST /api/beta` accepte les opérations de gestion `admin`
(`member`, `approve`, `link`, `cpu`, `revoke`) réservées au rôle `OCN.Admin` ou
`action` (`primes`, `enqueue`, `simulate`, `cancel`, `pause`, `resume`, `status`) et
`id` pour simuler ou annuler. Quota : 20 créations par jour UTC par défaut,
modifiable de 0 à 100 sans remettre la consommation à zéro, une place par
utilisateur, expiration logique en 120 s, mises à jour conditionnelles par ETag.
Une ligne pseudonymisée par compte conserve le dernier état jusqu’au
remplacement ou à la suppression administrative, sans prompt ni résultat IA.
La pause bloque les soumissions, simulations, attributions et résultats, pas les annulations.
Ce n’est pas une file de production ni une protection contre le déni de service.

### Variante portail complet : Hetzner Cloud + Coolify + PostgreSQL

Le poste Windows prépare les fichiers sans Docker. Seul le serveur Linux
construit le conteneur. La variante Vercel reste disponible séparément.

1. Obtenir la délégation DNS de `open.compute.org` auprès du propriétaire
   de `compute.org`. Sinon choisir un domaine contrôlé et adapter l'origine
   dans `apps/community/vercel_entry.py` et le Host de la sonde du Dockerfile
   avant génération. Prévoir un serveur x86-64 Ubuntu LTS, par exemple
   4 vCPU, 8 Go de RAM, avec sauvegardes hors site. Installer
   [Coolify](https://coolify.io/docs/get-started/installation) et limiter
   SSH et l'administration au réseau de gestion. Seuls 80 et 443 sont
   publics pour le portail. Ne pas publier 5432, 8080 ou les ports OCN.
2. Créer une ressource PostgreSQL 17 dédiée dans le même environnement
   Coolify, stockage persistant, accès interne, TLS activé. Le certificat
   doit contenir le nom DNS utilisé par le client dans ses SAN. Monter le
   certificat **public** de l'autorité en lecture seule dans l'application
   (lisible par UID 10001), par exemple `/run/ocn/ca.crt`. Si le certificat
   généré ne correspond pas, le remplacer ou utiliser PostgreSQL managé ;
   ne pas désactiver la vérification. Appliquer [schema.sql](apps/community/schema.sql)
   via la console SQL avec un rôle de migration distinct. Donner au rôle web
   non propriétaire uniquement CONNECT, USAGE sur le schéma et SELECT,
   INSERT, UPDATE, DELETE sur les tables. Tester la restauration.
3. Avec le client hors ligne construit et les dépendances web installées :

   ```powershell
   npm.cmd --prefix apps\web run build:community
   .\.venv\Scripts\python.exe scripts\portal.py --coolify
   ```

   Utiliser **uniquement le contenu du dossier généré** `dist\ocn-coolify-…`
   comme racine d'un dépôt de déploiement privé, sans secrets. Dans Coolify,
   créer une application Git, build pack Dockerfile, chemin `/Dockerfile`,
   port interne exposé `8080`, aucune correspondance de port hôte. Utiliser
   le HEALTHCHECK intégré (`/ready` avec le Host du domaine). À chaque
   mise à jour, régénérer le paquet et synchroniser aussi les suppressions.
4. Dans les variables **d'exécution** Coolify : `OCN_COMMUNITY_ORIGIN=https://open.compute.org`,
   `OCN_COMMUNITY_DSN` (URL interne du rôle web terminée par
   `?sslmode=verify-full&sslrootcert=/run/ocn/ca.crt`), `OCN_SMTP_HOST`,
   `OCN_SMTP_USER`, `OCN_SMTP_PASSWORD`, `OCN_SMTP_FROM` et
   `OCN_SMTP_PORT=587` (STARTTLS obligatoire avant authentification).
   Configurer SPF, DKIM et DMARC chez le fournisseur. Ne pas définir `VERCEL`.
   Pour les quotas par client, définir `FORWARDED_ALLOW_IPS` avec l'IP
   interne stable du seul proxy Coolify qui remplace les en-têtes entrants,
   jamais `*`. Sans cette configuration, les utilisateurs partagent le quota
   du proxy. Vérifier après chaque changement réseau.
5. Pointer l'enregistrement A de `open` vers l'IPv4 publique du VPS
   (AAAA seulement si IPv6 fonctionne). Renseigner le domaine HTTPS dans
   Coolify, activer la redirection HTTPS et vérifier le certificat automatique.
   Avant ouverture, vérifier la réponse `{"status":"ok"}` de `/ready`,
   la livraison d'un code réel, la révocation d'un PC et la disponibilité
   de l'installateur sur GitHub Releases avec le SHA-256 affiché. Le binaire
   n'est pas inclus dans l'image et sa publication est une opération distincte.
   Le [calcul privé sur invitation](docs/trois-pc.md) reste hors du VPS.

### Préparation de la bêta HTTPS sur Vercel

La cible `https://open.compute.org` est un **sous-domaine de compute.org**.
Il faut contrôler sa zone DNS ou obtenir une délégation de son propriétaire.
Cette configuration ne réserve aucun nom et ne publie rien.

1. Créer une base PostgreSQL managée **neuve**, avec sauvegardes et un
   point d'accès mutualisé (pooler) proche de la région Vercel choisie.
   Appliquer [schema.sql](apps/community/schema.sql) dans cette base avec
   le rôle de migration. N'accorder au rôle web que `CONNECT`, `USAGE`
   sur le schéma et `SELECT, INSERT, UPDATE, DELETE` sur ses tables.
   Ne pas importer les comptes locaux non vérifiés ni le registre privé.
2. Préparer un expéditeur autorisé par le fournisseur SMTP, avec SPF,
   DKIM et DMARC. Configurer uniquement dans les paramètres **Production**
   du projet Vercel, jamais dans le dépôt ni côté Vite :
   - `OCN_COMMUNITY_ORIGIN` : `https://open.compute.org` sans barre finale.
   - `OCN_COMMUNITY_DSN` : URL PostgreSQL du rôle web avec
     `sslmode=verify-full&sslrootcert=system` (certificat de confiance
     publique, nom DNS du serveur et libpq 17+).
   - `OCN_SMTP_HOST`, `OCN_SMTP_USER`, `OCN_SMTP_PASSWORD`, `OCN_SMTP_FROM`
     (adresse seule). TLS implicite, port 465. Marquer les secrets sensibles.
3. Depuis le dépôt, avec le client Windows déjà construit et les
   dépendances installées, exécuter `npm.cmd --prefix apps\web run build:community`
   puis `.\.venv\Scripts\python.exe scripts\portal.py --vercel`.
   Le dossier `dist\ocn-vercel-…` affiché est la seule racine à déployer
   avec le [préréglage FastAPI](https://vercel.com/docs/frameworks/backend/fastapi).
   Pas de commande de build ni de dossier de sortie Vercel. Le ZIP AGPL
   reste servi par le portail ; le gros exécutable doit être publié
   séparément dans GitHub Releases sous le tag indiqué. **Avant ouverture**,
   vérifier les droits de redistribution et comparer le SHA-256 de la
   release téléchargée avec celui du portail. L'installateur est non signé.
4. Après validation de l'hébergement et du budget, rattacher
   `open.compute.org` dans **Settings → Domains**, puis utiliser la cible
   CNAME exacte indiquée par Vercel pour `open` et tout TXT de vérification
   demandé. Ne pas changer les autres services de `compute.org`. Déployer
   le paquet en production uniquement après accord, contrôler le
   certificat et la redirection HTTP → HTTPS. Les URL de prévisualisation
   ne sont pas des origines autorisées. Ne pas placer un proxy non fiable
   devant le service. Prévoir des limites de trafic et un plafond SMTP.
5. Tester l'inscription depuis une adresse contrôlée : code envoyé avant
   création du compte, valable 10 minutes, renouvelable après 60 secondes,
   utilisation unique. Vérifier la livraison réelle et le refus d'un code
   expiré. Contrôler la politique de confidentialité, la procédure de
   suppression des données et la restauration des sauvegardes avant invitation.
6. Sur un PC distant, lancer le compagnon 0.6.0, choisir **A**, saisir
   `https://open.compute.org` puis le code d'association de 5 minutes.
   Vérifier la remontée, l'expiration après arrêt et la révocation.
   Ce code n'est **pas** celui de l'e-mail. Le calcul reste distinct :
   [invitation privée mTLS](docs/trois-pc.md) sur Tailscale, jamais sur
   Vercel. Ne pas rendre publics les ports du coordinateur.

### Comptes et observatoire local (Windows, sans Docker)

Le portail dynamique est indépendant du coordinateur privé. Depuis la racine,
avec Python 3.12+, uv, Node et le client hors ligne construit **avant** le
démarrage (la construction réinstalle les binaires PostgreSQL) :

```powershell
uv pip install --python .venv\Scripts\python.exe -r apps\community\requirements.txt
npm.cmd ci --prefix apps\web
npm.cmd --prefix apps\web run build:community
.\.venv\Scripts\python.exe scripts\portal.py
.\.venv\Scripts\python.exe scripts\windows\community_server.py start
```

Ouvrir [Réseau et comptes](http://127.0.0.1:58422/membres/). Pour arrêter
uniquement le portail, utiliser `Ctrl+C` ou, dans une autre console,
`.\.venv\Scripts\python.exe scripts\windows\community_server.py stop`.
Relancer avec `start` : PostgreSQL conserve les données dans
`%LOCALAPPDATA%\OCN\community` (port 54874). Pour promouvoir un compte
existant, utiliser `admin` à la place de `stop` et saisir son adresse après
avoir vérifié personnellement son identité. Aucune promotion automatique.
Les e-mails ne sont pas vérifiés, sans envoi ni récupération. Mots de passe
Argon2id, sessions révocables de 12 h, cookie HttpOnly SameSite strict
(Secure en HTTPS). Le HTTP est réservé au poste local. Ce prototype n'est
pas destiné à être exposé directement sur Internet.

1. Créer un compte, puis **Mes PC → Générer un code**. Un seul code
   valable 5 minutes par membre. Choisir un nom privé distinct par PC.
2. Lancer `Inventaire-OCN.cmd` depuis le dépôt ou le raccourci **OCN -
   Inventaire communautaire** du client 0.6.0. Choisir **A**, accepter
   l'adresse locale sur ce poste et saisir le code. Choisir **S** pour
   reprendre le suivi. Sur un autre poste il faudrait un portail HTTPS
   accessible à distance ; 127.0.0.1 désigne toujours le PC courant.
3. Le compagnon envoie CPU, RAM et cartes NVIDIA détectées par `nvidia-smi`
   toutes les 15 s. Les capteurs absents restent indisponibles. `Ctrl+C`
   arrête le suivi. Après 60 s le dernier inventaire subsiste hors ligne.
   **Retirer ce PC** efface ses mesures et révoque son jeton (protégé par
   DPAPI côté Windows). Retirer l'ancienne entrée avant de réassocier.
   Aucun accès au calcul ni import des identités privées.

Les totaux incluent tous les comptes non suspendus. Le pays du profil
est facultatif, modifiable sans géolocalisation et publié dès le premier
propriétaire avec un PC enregistré. Les déclarations ne prouvent
pas l'unicité physique des PC. La suspension révoque les sessions et codes
et bloque les jetons de machines jusqu'à réactivation.

Avec pytest et httpx installés, `.\.venv\Scripts\python.exe scripts\windows\community_server.py test`
utilise un cluster jetable sur 54879. `demo` sert une base temporaire sur
58423 pour essais locaux ; `stop-demo` la ferme et la supprime.

### Site statique

Le [site statique](apps/portal/index.html) ne contacte pas le coordinateur.
Après construction du client, lancer `python scripts\portal.py` (Python 3.12+)
et ouvrir `dist\portal\index.html`. Le répertoire contient l'installateur,
son empreinte et les sources correspondantes. Régénérer le client et le
portail ensemble après modification. Ne jamais publier le dossier `dist`
entier, le tableau de bord ou le profil local.

Pour une diffusion publique, vérifier les droits, avis de licences et sources
des composants redistribués, puis incrémenter la version de l'installateur
pour chaque nouvelle release. Activer GitHub Pages avec **GitHub Actions**,
configurer une revue de l'environnement `github-pages` et lancer manuellement
le [workflow](.github/workflows/portal.yml) depuis la branche par défaut.
Il construit le paquet, publie le client, les sources et le SHA-256 dans une
release versionnée et déploie uniquement le site sur Pages. Aucun déploiement
sur push. Si vous modifiez un service en réseau, proposer à ses utilisateurs
les sources exactes de votre version, pas seulement un lien vers le projet amont.

## Deux modes, deux usages

- **Calcul parallèle** : les questions concurrentes sont affectées à des
  répliques indépendantes du même GGUF. Le client ne cumule pas leurs VRAM.
  Le filtre de zone facultatif est strict, même en cas de réattribution.
- **Modèle distribué** : [prototype sur deux processus privés](docs/modele-partage.md),
  avec échange d'activations mTLS entre deux véritables partitions de
  SmolLM2-135M. Expérimental et séparé du client graphique.

## Windows x64 : démarrage en un double-clic

1. Installer **OpenCompute-Offline-x64.exe**. Choisir **Coordinateur** et
   laisser l'adresse vide pour travailler seul. Pour plusieurs machines,
   suivre le [guide d'appairage](docs/trois-pc.md#assistant-windows-hors-ligne).
   Sélectionner le fichier GGUF local pour le calcul. Puis ouvrir
   **OpenCompute Network** depuis le menu Démarrer ou le Bureau. Pour lancer
   la version de développement à la place, utiliser [Demarrer-OCN.cmd](Demarrer-OCN.cmd)
   depuis le dépôt. Ne pas lancer les deux versions en même temps.
2. L'icône OCN (trois points reliés) apparaît près de l'horloge, parfois
   sous la flèche **^**. Sur le coordinateur, après le chargement du modèle et la première mesure de
   la sonde, le navigateur ouvre `http://127.0.0.1:58421/` déjà connecté.
   Aucune console ne reste ouverte.
3. **Double-clic sur l'icône du coordinateur** : rouvrir le tableau de bord avec un nouveau
   code à usage unique valable 60 s, notamment après une actualisation.
   **Clic droit** : consulter l'état et le matériel détecté, redémarrer
   les services ou **Arrêter OCN et quitter**. Fermer l'onglet ne coupe pas
   les services. L'arrêt libère le GPU et conserve l'historique.

En dépannage, [Arreter-OCN.cmd](Arreter-OCN.cmd) demande aussi l'arrêt.
Pour voir les diagnostics, après l'arrêt lancer `.\Demarrer-OCN.cmd --console`
dans PowerShell (**O** pour rouvrir, **Q** pour quitter). Pour recompiler
l'application après modification de [Tray.cs](scripts/windows/Tray.cs),
quitter OCN puis exécuter `.\scripts\windows\build.cmd`. Le binaire est local,
non versionné. Aucun service Windows, droit administrateur, Docker ou WSL requis.

Prérequis : Windows 10/11 x64 avec .NET Framework 4.x. Pour l'inférence,
fournir un GGUF de confiance et un pilote CUDA ou Vulkan compatible.
La rubrique « Pilotes et modèle GGUF » de l'observatoire mène aux pilotes
officiels NVIDIA, AMD et Intel et au téléchargement du Qwen3 14B testé (10,5 Go).
L'assistant inventorie les processeurs logiques, la RAM et les GPU. Le lanceur
privilégie un GPU avec assez de mémoire libre pour le fichier, puis CUDA,
puis la mémoire disponible. Le contexte demande de la mémoire supplémentaire.
Le rapport `detection.txt` reste dans le dossier d'installation.
Le coordinateur utilise les ports locaux 54873, 9443, 58081 et 58421.

En développement seulement : `uv`, Node.js/npm et [llama.cpp CUDA](docs/inference-locale.md)
dans `%LOCALAPPDATA%\OCN\llama-b13562-cuda13`. Le profil du dépôt utilise `CUDA0`
et `D:\OCN\models\Qwen3-14B-Q5_K_M.gguf` (modifiable via `OCN_GGUF`).

La base privée et les certificats restent dans `%LOCALAPPDATA%\OCN\desktop`.
L'historique de 24 h survit au redémarrage. Ne pas supprimer ce dossier pour
dépanner une erreur. La distribution est désactivée sans appairage.

### Installation et mises à jour

L'assistant installe l'application dans `%LOCALAPPDATA%\Programs\OpenCompute Network`
pour le compte courant. Python, ses dépendances, PostgreSQL, l'interface et
les deux moteurs sont inclus. Aucun téléchargement à l'installation ou au
lancement pour les composants. Le pilote, le modèle et le réseau privé
ne sont pas fournis. Le partage Azure facultatif nécessite Internet.

Le raccourci du Bureau est facultatif. Le démarrage à l'ouverture de session
est **désactivé par défaut**. Si coché, un raccourci dans le dossier Démarrage
de l'utilisateur lance le rôle choisi (y compris le calcul si autorisé).
Pour modifier les options ou mettre à jour, quitter OCN et relancer l'assistant.
Pour désinstaller : **Paramètres → Applications → Applications installées →
OpenCompute Network**. La base, les clés et le GGUF sont conservés.

Depuis la version 0.7.2, le menu **Observatoire public Azure** donne accès au
compte Entra et affiche le statut reçu lors du dernier envoi. En attente,
transmettre l’empreinte à l’administrateur. Après approbation ou réactivation,
choisir **Activer / réessayer**. Une révocation nécessite une nouvelle identité.

Pour mettre à jour sans reconfigurer un poste existant, quitter OCN puis
exécuter `.\OpenCompute-Offline-x64.exe /SILENT /OCNPRESERVE=1` sous le même
compte Windows. Ce mode conserve la configuration et le consentement Azure
et refuse une installation neuve. Relancer OCN après l’installation.

Pour créer `dist\OpenCompute-Offline-x64.exe` depuis les sources, installer `uv`, Node.js
avec npm et Inno Setup 6 (`winget install --id JRSoftware.InnoSetup --exact --scope user`).
Depuis la racine, après arrêt d'OCN, exécuter `npm.cmd ci --prefix apps\web`
puis [scripts\windows\package.cmd](scripts/windows/package.cmd). La construction
nécessite Internet pour récupérer les dépendances. Le paquet produit localement
n'est pas signé. Contrôler les licences des composants avant toute redistribution.

**Phase 3 sur un PC :** [lancer llama.cpp avec un GGUF local](docs/inference-locale.md)
sur Windows sans Docker, WSL ni connexion à un autre nœud. Profil Qwen3 14B
Q5_K_M et [planification de répliques](docs/trois-pc.md#5-préparer-des-requêtes-indépendantes)
sans transfert des poids. [Distribution privée sur demande](docs/trois-pc.md#6-calcul-privé-sur-demande)
avec une réattribution maximum vers un autre agent approuvé.

**Phase 2 sans Docker ni WSL :** suivre le [guide trois PC](docs/trois-pc.md)
pour lancer le collecteur mTLS et les agents Windows ou Linux. Le déploiement
Compose ci-dessous reste limité au registre et au tableau de bord.

Registre local pour trois machines de confiance. Le tableau de bord affiche
les signaux reçus, sans inventer de mesures. Le moteur local est facultatif ;
la distribution est désactivée par défaut. [Architecture, feuille de route et API](docs/architecture.md)
· [Sécurité](SECURITY.md) · [Contribution](CONTRIBUTING.md)

## Démarrage local

Depuis la racine, avec PowerShell et Docker Compose (conteneurs Linux).
Créer les secrets une seule fois dans un dossier privé, sans les publier :

```powershell
if (Test-Path .env) { throw "Conserver le fichier .env existant" }
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
'POSTGRES_PASSWORD','OCN_DB_PASSWORD','OCN_ADMIN_TOKEN' | ForEach-Object {
    $bytes = New-Object byte[] 32
    $rng.GetBytes($bytes)
    "$_=" + [BitConverter]::ToString($bytes).Replace('-','')
} | Set-Content .env -Encoding ascii
$rng.Dispose()
```

```powershell
docker compose up --build -d --wait
Invoke-RestMethod http://127.0.0.1:8080/api/v1/health
```

Ouvrir [le tableau de bord](http://127.0.0.1:8080) et saisir la valeur de
`OCN_ADMIN_TOKEN` du fichier `.env`. Le navigateur la garde en mémoire
jusqu'à la déconnexion ou au rechargement. [OpenAPI](http://127.0.0.1:8080/openapi.json).
Arrêt : `docker compose down` (volume conservé). Les identifiants SQL sont
initialisés au premier lancement du volume uniquement.

## Supervision sur 24 heures

En mode natif, appliquer `alembic upgrade head` depuis `apps/api` avec
la connexion à la base persistante avant de relancer l'API et le collecteur.
Exécuter `npm ci` dans `apps/web` après la mise à jour du client.

Le tableau de bord affiche les tâches locales et distribuées, leurs
réattributions et les agents de calcul libres ou occupés. Les courbes
couvrent 15 min, 1 h ou 24 h. Pour obtenir les charges et la consommation,
lancer aussi le [collecteur et la sonde](docs/trois-pc.md), y compris sur
un seul PC avec les certificats de boucle locale. Le seul lanceur d'inférence
ne fournit pas la télémétrie matérielle.

Les watts et wattheures ne couvrent que les GPU NVIDIA mesurés, pas le PC
entier. Une absence de mesure ne vaut pas zéro. L'historique PostgreSQL
ne contient ni question ni réponse. Voir le [contrat de supervision](docs/architecture.md).

### Démonstration locale — données simulées

Dans PowerShell, simuler une machine sans GPU. Changer l'alias pour les suivantes.
Ne pas communiquer le jeton opérateur aux machines.

```powershell
$api = 'http://127.0.0.1:8080/api/v1/nodes'
$key = ((Get-Content .env | Where-Object { $_ -like 'OCN_ADMIN_TOKEN=*' }) -split '=',2)[1]
$node = Invoke-RestMethod "$api/register" -Method Post -ContentType 'application/json' `
    -Headers @{Authorization="Bearer $key"} -Body '{"name":"simulation-01","vram_total_mib":0}'
1..3 | ForEach-Object {
    Invoke-RestMethod "$api/$($node.id)/heartbeat" -Method Post -ContentType 'application/json' `
        -Headers @{Authorization="Bearer $($node.token)"} -Body '{"vram_free_mib":0}'
    Start-Sleep 20
}
```

Après 60 s sans signal, l'état passe hors ligne au prochain rafraîchissement.
Le jeton machine expire après une heure ; réinscrire ensuite la machine.

## Développement et contrôles

Dans `apps\web`, Node 24 récent ou 26 : `npm ci`, `npm run lint`, `npm test`,
`npm run build`, `npm run dev`. Le proxy Vite attend l'API locale sur le port 8000.

Dans `apps\api`, activer un environnement Python 3.12+ isolé et lancer
`python -m pip install -r dev.txt`. Fournir `DATABASE_URL` (format
`postgresql+psycopg://utilisateur@127.0.0.1/base`), `PGPASSWORD` et
`OCN_ADMIN_TOKEN` via l'environnement. Exécuter `alembic upgrade head`
puis `uvicorn main:app`. Pour les tests, utiliser **uniquement une base vide
jetable** nommée `ocn_test`, avec un compte de test et sans secrets réels :

```powershell
$env:DATABASE_URL = $env:OCN_TEST_URL = 'postgresql+psycopg://ocntest@127.0.0.1/ocn_test'
alembic upgrade head
alembic check
python -m pytest -q
ruff check .
mypy --strict .
```

Recréer la base jetable avant chaque suite. Les fichiers `.txt` sont verrouillés
avec `uv pip compile` depuis les `.in` (commande en tête de chaque fichier).
