# Trois PC via Internet, sans port public

PC A (Windows) héberge PostgreSQL, FastAPI, Vite, le collecteur et son propre
agent. B et C (Windows ou Linux) exécutent la sonde et, uniquement sur
demande, un moteur local. Le collecteur reçoit les mesures sur 9443,
le canal facultatif de calcul utilise 9444. Ne pas faire ce test sur des
postes partagés ou non approuvés.

## 1. Préparer le réseau privé (opération manuelle)

1. Installer [Tailscale](https://tailscale.com/download) sur les trois PC et
   les inscrire dans un même réseau privé, avec authentification multifacteur
   et approbation des appareils. Vérifier les propriétaires des trois PC.
2. Exécuter `tailscale ip -4` sur chaque machine. Noter l'adresse de A.
   Ne pas utiliser son adresse Internet, son IP Wi-Fi ou une adresse inventée.
3. Dans la politique Tailscale, autoriser uniquement B et C vers A en TCP 9443.
   Exemple de [règle grants](https://tailscale.com/docs/reference/syntax/grants)
   avec des adresses fictives à remplacer :

   ```json
   {"grants":[{"src":["100.80.0.2","100.80.0.3"],"dst":["100.80.0.1"],"ip":["tcp:9443"]}]}
   ```

   Vérifier les règles existantes : les autorisations se cumulent, notamment
   une éventuelle règle par défaut autorisant tout. Ne pas écraser la politique
   d'un réseau partagé. Limiter aussi le pare-feu de A à l'interface Tailscale
   et aux deux sources. Ne pas ouvrir le routeur, Funnel, PostgreSQL, Vite,
   l'API ou un service RPC. Si ces restrictions ne sont pas vérifiables,
   rester sur `127.0.0.1` pour un essai local.

## Assistant Windows hors ligne

Cette procédure remplace les commandes manuelles des sections suivantes.
Une fois le réseau privé prêt, autoriser aussi TCP 9444 **uniquement** pour
les postes de calcul approuvés. L'assistant ne configure pas le pare-feu.

1. Quitter OCN puis exécuter `OpenCompute-Offline-x64.exe` sur chaque PC.
   Sur A, choisir **Coordinateur**, indiquer sa propre IPv4 Tailscale et
   sélectionner le GGUF. Une adresse vide garde A isolé.
2. Sur B et C, choisir **Contributeur** et entrer l'adresse de A. La sonde
   partage les mesures matérielles, sans question ni réponse. Pour accepter
   des requêtes tant qu'OCN tourne, cocher explicitement le calcul et choisir
   le même GGUF que sur A. La zone facultative (`FR`, `FR-IDF`, etc.) est
   déclarée manuellement dans l'assistant ou avec `agent.py --zone FR-IDF`.
   Laisser vide pour ne rien transmettre. Une zone choisie dans le tableau de
   bord exige une correspondance exacte et une mesure de moins de 60 secondes
   de la même identité mTLS, y compris au second essai. Il ne s'agit pas
   d'une preuve de résidence. Aucun serveur HTTP ni PostgreSQL ne démarre sur B ou C.
   Les mesures électriques et thermiques restent spécifiques à NVIDIA SMI ;
   la détection Vulkan ne les remplace pas.
3. Avant le premier lancement, ouvrir `%LOCALAPPDATA%\OCN\desktop\network`
   sur chaque PC. Copier **uniquement** `server.crt` de A chez B et C et
   `agent.crt` de B chez A sous `beta.crt`, celui de C sous `gamma.crt`.
   Ne pas remplacer `agent.crt` sur un contributeur, ni déplacer les `.key`.
   Vérifier avant lancement les empreintes de chaque original et de sa copie
   par un second canal fiable avec `Get-FileHash -Algorithm SHA256 <chemin>`.
   La présence de `beta.crt` ou `gamma.crt` vaut approbation de cette identité.
   Pour automatiser ce contrôle **à la place de la copie manuelle**, depuis
   les sources OCN avec Python et cryptography installés, laisser OCN fermé,
   placer uniquement le certificat public reçu dans un dossier temporaire,
   puis utiliser les commandes suivantes. L'empreinte à saisir est celle du
   fichier original obtenue indépendamment auprès de son propriétaire.

   ```powershell
   # Sur B ou C : remplacer l'adresse par celle de A
   .\.venv\Scripts\python.exe scripts\windows\invitation.py server .\server.crt --host 100.80.0.1
   # Sur A pour B (gamma pour C)
   .\.venv\Scripts\python.exe scripts\windows\invitation.py beta .\agent.crt
   ```

   L'outil ne remplace pas une identité existante. Pour révoquer B, fermer
   OCN sur A, retirer `beta.crt` du dossier réseau, supprimer son autorisation
   Tailscale et relancer. Renouveler l'échange avant expiration (30 jours).
   Le portail n'intervient pas dans cette confiance. Suspendre un compte web
   **ne révoque pas** une invitation privée et inversement.
4. Ouvrir A, puis B et C. Vérifier les mesures sur A. L'icône d'un contributeur
   indique le mode activé, pas une garantie de connexion. Chaque distribution
   nécessite aussi le consentement dans le tableau de bord de A.
5. Pour révoquer un poste, quitter A, retirer son certificat public puis
   relancer A. Pour retirer son consentement au calcul, quitter le contributeur
   et relancer l'assistant sans cocher le calcul. Les identités réseau durent
   30 jours : relancer l'assistant dans les dernières 24 h ou après expiration
   puis renouveler l'échange et les contrôles. Pour changer d'adresse ou de rôle,
   déplacer d'abord le dossier `network` dans un emplacement privé, puis refaire
   l'appairage. Ne jamais déplacer la base ou les certificats locaux avec lui.

## 2. Créer les identités hors du dépôt

Utiliser OpenSSL 3 ou supérieur. Sous Windows avec Git, si `openssl` est
absent du PATH, dans chaque terminal PowerShell :
`Set-Alias openssl 'C:\Program Files\Git\usr\bin\openssl.exe'`.
Travailler dans des répertoires privés neufs, accessibles uniquement à
l'utilisateur courant (sous Linux : `umask 077`). Les clés ne sont pas
chiffrées sur disque. Ne jamais transférer un fichier `.key`.

Sur A, dans `$HOME\ocn-collecte`, remplacer **100.80.0.1** par l'IP
Tailscale de A (ou `127.0.0.1` pour un essai purement local) :

```text
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -noenc -days 30 -subj "/CN=server" -addext "basicConstraints=critical,CA:FALSE" -addext "keyUsage=critical,digitalSignature" -addext "extendedKeyUsage=serverAuth" -addext "subjectAltName=IP:100.80.0.1" -keyout server.key -out server.crt
```

Sur **chaque** PC, A compris, dans un autre répertoire privé `ocn-agent`
du dossier personnel, générer localement une identité distincte :

```text
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -noenc -days 30 -subj "/CN=agent" -addext "basicConstraints=critical,CA:FALSE" -addext "keyUsage=critical,digitalSignature" -addext "extendedKeyUsage=clientAuth" -keyout agent.key -out agent.crt
```

Copier les trois `agent.crt` vers `ocn-collecte` sur A sous les noms
`alpha.crt`, `beta.crt`, `gamma.crt`. Copier `server.crt` vers chaque
`ocn-agent`. Comparer les empreintes avec les propriétaires par un autre
canal fiable : `openssl x509 -in agent.crt -noout -fingerprint -sha256`
(adapter le nom des deux côtés). **Ne pas démarrer en cas de différence.**
Avant 30 jours, renouveler dans de nouveaux dossiers et refaire la vérification.
Pour révoquer, suivre [SECURITY](../SECURITY.md).

## 3. Lancer A en natif

Installer Python 3.12+, PostgreSQL 17 local et Node 24 récent. Dans `psql`
avec un administrateur local, pour une nouvelle base uniquement :

```sql
CREATE ROLE ocn_api LOGIN;
\password ocn_api
CREATE DATABASE ocn OWNER ocn_api;
```

Garder PostgreSQL sur la boucle locale. Depuis la racine, préparer un
environnement Python (`python -m venv .venv` si absent), l'activer dans
chaque terminal Python avec `.\.venv\Scripts\Activate.ps1`. Dans le premier :

```powershell
cd apps\api
python -m pip install -r requirements.txt
$env:DATABASE_URL='postgresql+psycopg://ocn_api@127.0.0.1/ocn'
$env:PGPASSWORD=[Net.NetworkCredential]::new('',(Read-Host 'Mot de passe SQL' -AsSecureString)).Password
alembic upgrade head
$env:OCN_ADMIN_TOKEN=[Net.NetworkCredential]::new('',(Read-Host 'Jeton opérateur' -AsSecureString)).Password
uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Générer le jeton opérateur dans un gestionnaire de mots de passe (32 octets
aléatoires, 64 caractères hexadécimaux). Si 8000 est occupé, ne pas arrêter
le service existant : utiliser `--port 58421` et exécuter
`$env:OCN_API_PORT='58421'` dans le terminal web avant de lancer Vite.

Dans le deuxième terminal, depuis la racine, reprendre les deux lignes
`DATABASE_URL` et `PGPASSWORD` ci-dessus, **sans** jeton opérateur :

```powershell
cd apps\api
python collector.py 100.80.0.1 "$HOME\ocn-collecte" alpha beta gamma
```

Dans un troisième terminal, depuis la racine : `cd apps\web`, `npm ci`,
puis `npm run dev -- --host 127.0.0.1`. Ouvrir l'adresse locale indiquée
et saisir le jeton opérateur. Ne jamais partager ce jeton avec B ou C.

## 4. Démarrer les agents

Sur chaque PC, installer Python 3.12+ et copier `apps/node-agent` uniquement
si le dépôt n'y est pas présent. Dans ce dossier, utiliser un environnement
virtuel dédié (Linux : `python3 -m venv .venv` puis `source .venv/bin/activate`).
Remplacer l'IP par celle du certificat serveur :

```text
python -m pip install -r requirements.txt
python agent.py
python agent.py --host 100.80.0.1 --folder "$HOME/ocn-agent" --once
python agent.py --host 100.80.0.1 --folder "$HOME/ocn-agent"
```

La première commande de l'agent affiche les mesures sans connexion. Attendre
au moins deux secondes entre le test ponctuel et le lancement continu.
Après trois confirmations « Signal accepté », vérifier les trois alias et
les capacités sur A. Arrêter B avec Ctrl+C : après 60 s et le prochain
rafraîchissement, sa mémoire doit être exclue. Relancer B pour le réintégrer.

## 5. Préparer des requêtes indépendantes

Mode de planification uniquement. Chaque machine doit déjà posséder sa
propre copie autorisée et vérifiée du même fichier GGUF. Sur chaque PC,
ajouter `--model` à la commande de l'agent, avec son chemin **local** :

```powershell
python agent.py --host 127.0.0.1 --folder "$HOME\ocn-agent" --model 'D:\OCN\models\Qwen3-14B-Q5_K_M.gguf'
```

Cet exemple suppose un collecteur et un certificat pour la boucle locale.
Pour les trois PC, remplacer l'adresse par l'IP Tailscale du certificat
serveur. Sans `--host`, la sonde affiche simplement les mesures et l'empreinte.
Le calcul SHA-256 lit le fichier une fois au démarrage. Le collecteur reçoit
uniquement l'empreinte en plus de la télémétrie, jamais le chemin du fichier.
Après remplacement du modèle, redémarrer la sonde. L'empreinte déclarée
ne prouve ni l'intégrité du PC ni le bon fonctionnement d'un moteur.

Depuis le terminal opérateur sur A, avant de charger le modèle, vérifier
par exemple la disponibilité d'une machine avec 12 Gio de VRAM libre et
2 Gio de RAM libre. Il s'agit de budgets demandés, pas de minima mesurés :

```powershell
$plan = @{
    backend = 'nvidia'
    ram_mib = 2048
    vram_mib = 12288
    model_sha256 = '305309039ea44df963c01f66d65e949f8eebca238554916df437f02295a3a413'
    replicas = 1
}
Invoke-RestMethod 'http://127.0.0.1:58421/api/v1/scheduler/replicas' -Method Post `
    -Headers @{Authorization="Bearer $env:OCN_ADMIN_TOKEN"} `
    -ContentType 'application/json' -Body ($plan | ConvertTo-Json)
```

Adapter le port si nécessaire. Passer à 2 puis 3 répliques seulement quand
les autres machines sont prêtes. Le filtre porte sur la mémoire **libre**
au dernier signal, donc un modèle déjà chargé peut réduire le nombre de
machines éligibles. Le plan n'additionne pas les VRAM, ne réserve rien,
ne transfère aucun prompt et ne découpe pas un modèle entre plusieurs GPU.

## 6. Calcul privé sur demande

Facultatif, indépendant du collecteur. A traite les questions locales ;
B et C peuvent traiter deux questions distinctes en parallèle. Chaque PC
doit pouvoir charger **le modèle entier** et disposer de sa propre copie
vérifiée du même GGUF. Aucun assemblage de VRAM ni partage de couches.

1. Préparer les certificats de la section 2. Réserver `beta` et `gamma` à B
   et C, un certificat distinct par machine. Pour le calcul uniquement,
   autoriser TCP 9444 de B et C vers A dans Tailscale et le pare-feu privé,
   avec les mêmes restrictions que pour 9443. Ne pas exposer le port
   publiquement. Aucun port entrant requis sur B ou C.
2. Sur chaque PC, dans `apps/api`, installer les dépendances Python
   (`python -m pip install -r requirements.txt`). Préparer un binaire
   llama-server compatible avec le système et le GPU ; définir `$server`
   et `$model` comme dans le [guide local](inference-locale.md). Vérifier
   le GPU avec `--list-devices`. Remplacer `100.80.0.1` par l'IPv4 Tailscale
   réellement certifiée de A. Pour Linux, utiliser les chemins Linux.
3. Sur A, avec les variables SQL et opérateur configurées, lancer **à la
   place** de la commande locale habituelle :

   ```powershell
   python local_llama.py --server $server --model $model --device CUDA0 --coordinate 100.80.0.1 --folder "$HOME\ocn-collecte" --peers beta gamma
   ```

4. Sur B puis C, sans jeton opérateur ni accès SQL :

   ```powershell
   python local_llama.py --server $server --model $model --device CUDA0 --join 100.80.0.1 --folder "$HOME/ocn-agent"
   ```

5. Ouvrir le tableau de bord sur A avec le proxy configuré sur 58421.
   La liste des agents libres est indépendante des cartes de télémétrie.
   Pour une question non sensible, cocher l'autorisation **après** avoir
   saisi le texte, puis « Envoyer aux agents ». Toute modification ou tout
   envoi réinitialise ce choix. Sans autorisation, seul A traite la demande.
6. Pour tester la reprise, arrêter avec Ctrl+C le premier agent affecté
   pendant une génération longue, l'autre restant libre. Vérifier le nom
   du second agent et la mention de réattribution. La génération recommence
   depuis le début, sans concaténation. Relancer manuellement un moteur
   arrêté ; une simple coupure réseau déclenche une tentative de reconnexion
   toutes les 5 s. Arrêter les lanceurs avant de changer les certificats.

Un agent peut lire l'intégralité du prompt. En cas de coupure, le premier
calcul peut continuer alors que le second commence. Un seul résultat est
retenu. Les demandes en cours ne survivent pas au redémarrage du coordinateur.
La publication sur Internet et la participation de machines non approuvées
restent désactivées.

## Limites et confidentialité

- Une mesure JSON par connexion TLS 1.3 mutuelle toutes les 5 s, 4 Kio
  maximum. L'alias vient du certificat approuvé, pas du contenu du message.
  Un signal renouvelle la place pour 5 minutes ; après expiration, la prochaine
  inscription ou mesure peut récupérer la place. Ne pas inscrire les mêmes
  agents par HTTP. Les alias de démonstration HTTP occupent aussi des places.
- Les mesures révèlent le matériel et l'activité du poste. La latence inclut
  TCP et TLS, pas le débit. Premier GPU NVIDIA via `nvidia-smi` uniquement ;
  sans cet outil, mode CPU. Les pilotes, CUDA et les modèles ne sont pas
  validés. Une panne de la sonde interrompt les mesures, sans données fictives.
- Participation manuelle, arrêt avec Ctrl+C. Surveiller consommation,
  température et bande passante. La sonde seule n'autorise jamais le calcul.
  Le lanceur de calcul limite la concurrence à une requête par agent,
  mais ne fixe ni quota électrique ni température maximale.
