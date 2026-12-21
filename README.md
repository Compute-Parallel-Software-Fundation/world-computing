# OpenCompute Network · Phase 1

Registre local pour trois machines de confiance. Le tableau de bord affiche
les signaux reçus, sans inventer de mesures. Aucun modèle ni travail distribué
n'est exécuté. [Architecture, feuille de route et API](docs/architecture.md)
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
