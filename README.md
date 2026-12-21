# OpenCompute Network · Prototype privé

> « La puissance de calcul de demain ne devrait pas appartenir uniquement à ceux qui possèdent les plus grands centres de données. Elle devrait aussi pouvoir être construite et partagée par tous. »

Le code original est sous [GNU AGPL-3.0-only](LICENSE). Les dépendances,
moteurs et poids gardent leurs licences. La création d'une structure à but
non lucratif est un objectif, pas un statut acquis. Voir les [règles de
gouvernance proposées](CONTRIBUTING.md).

## Portail communautaire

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
- **Modèle distribué** : [prototype CPU sur deux postes](docs/modele-partage.md),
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
lancement. Le pilote, le modèle et le réseau privé ne sont pas fournis.

Le raccourci du Bureau est facultatif. Le démarrage à l'ouverture de session
est **désactivé par défaut**. Si coché, un raccourci dans le dossier Démarrage
de l'utilisateur lance le rôle choisi (y compris le calcul si autorisé).
Pour modifier les options ou mettre à jour, quitter OCN et relancer l'assistant.
Pour désinstaller : **Paramètres → Applications → Applications installées →
OpenCompute Network**. La base, les clés et le GGUF sont conservés.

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
