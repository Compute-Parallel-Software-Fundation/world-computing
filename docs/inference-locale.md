# Inférence locale avec llama.cpp sur Windows

Sur le poste CUDA préparé, utiliser le [lanceur Windows](../README.md#windows-x64--démarrage-en-un-double-clic).
Il démarre aussi PostgreSQL, la sonde, le collecteur et l'interface compilée.
Les instructions suivantes concernent le lancement manuel, sans la sonde.

Ce mode utilise le GPU du PC qui héberge FastAPI, sans contacter Ollama,
Tailscale ou un agent. Le tableau de bord peut donc indiquer zéro nœud
alors que le modèle fonctionne. Le registre PostgreSQL reste requis pour
le tableau de bord. Ne pas lancer le collecteur pour ce test.

## Gestionnaire de modèles Windows (0.16.0)

Menu OCN → **Gestionnaire de modèles IA** sur un coordinateur ou un poste de
calcul. La console propose Qwen3 4B et 14B Q4_K_M (dépôts officiels Qwen,
licence Apache 2.0), ainsi que le 14B Q5_K_M historique s’il est présent.
Les fichiers restent dans le dossier du modèle configuré. Le gestionnaire
n’efface et ne remplace aucun poids. Conserver les fichiers après désinstallation.

La suggestion choisit le plus gros fichier dont la taille, majorée de 4 Gio
de RAM et 2 Gio de mémoire GPU, tient dans les disponibilités actuelles.
Les mémoires GPU ne sont pas additionnées. Le modèle en cours occupe encore
de la place ; contexte, caches et mémoire partagée rendent ces budgets indicatifs.

1. Entrer le numéro. Si le fichier manque, vérifier la source et la taille,
   puis saisir `OUI` pour le transfert HTTPS. Entrée seule annule.
2. Le client contrôle taille, en-tête GGUF et SHA-256. Saisir à nouveau
   `OUI` pour modifier le profil ; sinon le fichier reste disponible.
3. Redémarrer OCN après les calculs. Pour revenir en arrière, sélectionner
   l’ancien modèle du catalogue. Pour un GGUF personnel hors catalogue,
   utiliser la configuration de l’installateur.

Dans **IA privée → Catalogue GGUF**, comparer les débits moyens locaux
par empreinte et périphérique sur les dernières 24 h (`GET /api/v1/models/rates`,
accès opérateur). Seules les générations locales terminées avec une mesure
sont comptées. Les anciennes mesures sans empreinte sont exclues. Utiliser
la même question et un contexte vide pour comparer deux modèles. Les répliques
en ligne restent consultables sans commande d’installation distante.

## Conversation et lots (0.12.0)

Le catalogue privé (`GET /api/v1/models/catalog`, authentification opérateur)
regroupe les déclarations en ligne par empreinte et indique le modèle chargé,
sa taille et le périphérique. Une déclaration n’est pas une autorisation.
Seul le modèle chargé est utilisable ; les fichiers voisins ne sont pas analysés.

Le navigateur affiche les 20 dernières entrées en mémoire. Une question locale
peut reprendre jusqu’à quatre échanges locaux complets, du plus récent au plus
ancien dans un budget de 2 800 octets UTF-8 incluant la question. La question
courante reste entière. **Effacer les échanges** vide également le brouillon.

En mode lot, saisir 2 à 4 questions indépendantes, une par ligne. Le moteur
local a un seul créneau : il les traite successivement. Avec consentement,
le navigateur envoie simultanément autant de questions qu’il y a d’agents
libres, en série si une zone est imposée. Le coordinateur choisit la réplique
compatible selon les performances et la charge, avec une seule réattribution.
Les réponses apparaissent dans l’ordre de saisie. Ni les lots ni les questions
distantes ne reprennent ou n’alimentent le contexte local. Aucun découpage
du modèle entre GPU. Les courbes de puissance concernent les cartes entières.

## Profil Qwen3 14B sur GPU de 16 Gio

Le profil utilise [Qwen3-14B-Q5_K_M.gguf d'Unsloth](https://huggingface.co/unsloth/Qwen3-14B-GGUF/tree/a04a82c4739b3ef5fa6da7d10261db2c67dd1985)
(licence indiquée : Apache-2.0). Le fichier est externe au dépôt, sans
modification de la bibliothèque Ollama. Version testée : 10 514 570 624 octets,
SHA-256 `305309039ea44df963c01f66d65e949f8eebca238554916df437f02295a3a413`.
La taille du fichier ne représente pas le besoin total de VRAM : conserver
une marge pour le contexte et les tampons Vulkan.

Sur le PC préparé, remplacer `Read-Host` dans l'exemple ci-dessous par
`$model = 'D:\OCN\models\Qwen3-14B-Q5_K_M.gguf'` (ligne entière).
Le lanceur reconnaît cette version par son empreinte, désactive le mode de
raisonnement long pour préserver le budget de sortie et indique le profil
dans le tableau de bord. Il refuse un autre contenu sous ce nom de fichier.
Pour revenir au modèle initial, arrêter le lanceur et le relancer avec le
chemin du GGUF Gemma. Aucune bascule automatique en cas d'échec.

## Préparer le PC

1. Suivre uniquement la [préparation native de A](trois-pc.md#3-lancer-a-en-natif)
   jusqu'à la définition du jeton opérateur incluse, **sans lancer Uvicorn**.
   Utiliser une base locale persistante pour conserver le registre.
2. Le lanceur a été testé avec [llama.cpp b13562](https://github.com/ggml-org/llama.cpp/releases/tag/b13562),
   archive `llama-b13562-bin-win-vulkan-x64.zip`, SHA-256
   `5580b4be48f0246fcf0a02d63666f9916921253b6552f68f8cfed8d0d8d0d07e`.
   Sur une nouvelle machine, vérifier l'archive avec `Get-FileHash` avant
   d'extraire ses fichiers dans le répertoire ci-dessous.
3. Choisir un GGUF conversationnel fiable et compatible, autorisé par sa
   licence. Les poids ne font pas partie du dépôt. Un fichier sans extension
   est accepté si son en-tête est GGUF. Ne pas modifier les fichiers du
   magasin d'un autre gestionnaire de modèles.

## Démarrage

Dans le terminal de l'API, depuis `apps\api` :

```powershell
$server = "$env:LOCALAPPDATA\OCN\llama-b13562-vulkan\llama-server.exe"
& $server --list-devices
$model = Read-Host 'Chemin complet du modèle GGUF sans guillemets'
python local_llama.py --server $server --model $model --device Vulkan1
```

Adapter `Vulkan1` selon la liste des périphériques. Pour utiliser **CUDA**
à la place de Vulkan, exécuter ce bloc à la place du précédent :

```powershell
$server = "$env:LOCALAPPDATA\OCN\llama-b13562-cuda13\llama-server.exe"
& $server --list-devices
$model = 'D:\OCN\models\Qwen3-14B-Q5_K_M.gguf'
python local_llama.py --server $server --model $model --device CUDA0
```

Sur un autre PC Windows x64, extraire les deux archives de la même
[version b13562](https://github.com/ggml-org/llama.cpp/releases/tag/b13562)
dans ce dossier CUDA distinct après vérification SHA-256 :

- `llama-b13562-bin-win-cuda-13.5-x64.zip` :
  `38c182fd3c3708a339a95328e4d303a041be77928f553689c6ad6d82289a4c50`
- `cudart-llama-bin-win-cuda-13.5-x64.zip` :
  `c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba`

Les DLL restent à côté de l'exécutable. Vérifier que `CUDA0` correspond au
GPU souhaité. Pour revenir à Vulkan, arrêter le lanceur avant de relancer
le premier bloc.

Dans un second terminal à la racine du projet :

```powershell
cd apps\web
npm ci
$env:OCN_API_PORT='58421'
npm run dev -- --host 127.0.0.1
```

Ouvrir l'adresse Vite, saisir le jeton opérateur puis utiliser « Inférence
locale ». Ctrl+C dans chaque terminal arrête le test. Le démarrage normal
avec Uvicorn seul n'active pas cette fonctionnalité.

## Comparaison locale CUDA / Vulkan

RTX PRO 4000 Blackwell Laptop, pilote 581.42, Qwen3 14B Q5_K_M, 41/41
couches sur le GPU, contexte de 4 096 jetons. Deux séries en ordre inversé,
chacune avec un échauffement puis trois requêtes identiques par moteur
(57 jetons en entrée, 64 en sortie, température 0, aucun jeton en cache).
Médianes de six requêtes directes à llama-server, hors navigateur et API OCN :

| Mesure | CUDA | Vulkan |
| --- | ---: | ---: |
| Traitement du prompt | 335 ms | 414 ms |
| Génération | 3,798 jetons/s | 3,749 jetons/s |
| Durée totale de la requête | 16,92 s | 17,23 s |
| VRAM utilisée après la requête | 10 510 Mio | 10 311 Mio |

Le démarrage du serveur jusqu'à disponibilité a pris 10,8 à 14,5 s sous
CUDA et 16,9 à 20,3 s sous Vulkan (deux démarrages chacun, cache disque
non contrôlé). Ces résultats ne prédisent pas le débit d'autres modèles
ou de requêtes parallèles.

## Consommation GPU mesurée

Sur la même RTX avec CUDA et Qwen3 14B Q5_K_M, modèle déjà chargé,
`nvidia-smi` interrogé toutes les 250 ms a donné :

| Situation | Durée | Puissance moyenne | Énergie estimée |
| --- | ---: | ---: | ---: |
| Inactivité, modèle chargé | 10,0 s | 10,5 W | 105 J |
| 3 requêtes de 64 jetons | 50,86 s | 34,4 W | 1 750 J (0,486 Wh) |

Les 192 jetons produits ont coûté environ **9,12 J/jeton** en incluant
le traitement des prompts et la consommation de base, hors démarrage.
Estimation par moyenne des puissances multipliée par la durée de chaque
requête, pas une mesure à la prise. Température maximale observée en charge :
55 °C. Le pilote a signalé une limitation logicielle de puissance sur
196 des 198 échantillons en charge. Ce signal ne quantifie pas le gain
possible en changeant la limite. Aucun réglage d'alimentation modifié.

## Limites

Le lanceur réserve `127.0.0.1:58081` à llama.cpp, avec une clé temporaire
distincte du jeton opérateur. Ne pas publier ce port ni celui de l'API.
Le modèle est chargé hors ligne avec un contexte de 4 096 jetons et une
seule génération simultanée. Une requête indépendante par question, sans
historique. Le texte n'est ni journalisé par l'application ni sauvegardé
en base ; il transite en mémoire. Ne pas saisir de données sensibles.

La latence correspond à l'appel du moteur depuis l'API ; le débit de
génération vient de llama.cpp et exclut le traitement initial du prompt.
Une réponse limitée est signalée comme telle. Ne pas confondre rapidité
et exactitude : vérifier les réponses, notamment les calculs. Surveiller la
température et la consommation. Ces commandes n'activent ni la
[distribution privée](trois-pc.md#6-calcul-privé-sur-demande) ni le RPC.
