# OCN 0.17.0 — calcul GPU Windows

## Sonceboz : une tâche pendant l’inactivité

Créer une tâche **automatique** sur le portail, puis saisir rapidement son
UUID dans **Calcul GPU distribué → HTTPS**. Sélectionner **Sonceboz ·
inactivité uniquement**, régler les heures locales (par défaut de 22 h à
7 h, fin exclue) et autoriser une fois. Laisser le poste inactif une minute.
Les 120 s côté Azure commencent à la création, pas à la première réservation.
La simulation de disponibilité ne déclenche jamais ce mode.

Le client attend sans réserver. Avant de démarrer, de réserver et de calculer
chaque bloc : charge CPU et GPU sous 50 %, RAM disponible ≥ 1 Gio, une NVIDIA
mesurable sous 70 °C et 60 W, VRAM libre ≥ 5 Gio dont 4 Gio de réserve.
Ce sont des conditions d’admission, pas des plafonds. Aucun repli Intel.
L’énergie estimée concerne la carte entière, hors attente initiale.

Une nouvelle entrée dans la session Windows après le début du travail,
une sortie de plage ou un seuil dépassé au contrôle met fin à la participation.
Le client contrôle aussi l’activité avant envoi. Un bloc ou une requête déjà
lancé peut finir ; les réservations abandonnées expirent après 30 s.
Pour réessayer, un nouvel accord est nécessaire. Aucune autre tâche ne suit.

## Comparer les GPU sans réseau

Dans **Calcul GPU distribué → Comparer les GPU en local**, confirmer le
test. Chaque configuration exécute une matrice de chauffe puis cinq autres
matrices identiques. Les huit blocs sont recomposés et vérifiés à chaque
passage. La médiane inclut la préparation des blocs et les transferts OpenCL,
pas la compilation, la vérification ni le réseau. Le client indique le mode
local le plus rapide sans lancer de tâche Azure. La concurrence des deux
files ne garantit pas que les noyaux matériels se chevauchent.

## Par défaut : HTTPS sortant, sans VPN

Attendre l’accord de l’organisation pour le calcul et les communications
avec Azure. Le client Windows 0.17.0 et les fonctions correspondantes doivent
être déployés. Le kit ZIP autonome antérieur ne propose que le mode privé.

1. Sur chaque PC, vérifier le pilote OpenCL Intel ou NVIDIA. Inscrire le PC
   dans l’observatoire. L’administrateur choisit **Ordinateurs → Autoriser
   le GPU** pour chaque PC approuvé. Ni la télémétrie, ni le CPU, ni la
   simulation de disponibilité ne donnent cette autorisation.
2. Dans le portail membre Entra, choisir **Créer une tâche GPU automatique · HTTPS**.
   Communiquer l’identifiant de tâche aux deux participants. Le quota est
   partagé avec le CPU et la simulation ; expiration après 120 secondes.
3. Dans la barre des tâches, choisir **Calcul GPU distribué → HTTPS sans
   VPN**, saisir l’identifiant, sélectionner **Automatique** et autoriser
   une fois par PC. Démarrer les PC au même moment pour partager la tâche.
   Chaque PC réserve jusqu’à quatre lots à la fois. Un lot non rendu sous 30 s redevient
   disponible. Le client attend si les lots restants sont réservés.
   Le menu **Arrêter le calcul local** arrête ce PC, pas les autres.
4. Attendre **8/8**, 262 144 valeurs FP32 et l’empreinte indiquée en fin de
   guide. Le nombre de PC compte les identités distinctes, pas les GPU.
   En cas de perte de réponse, vérifier l’état avant de redémarrer.
   Annuler dans le portail bloque les prochains échanges, sans interrompre
   un noyau déjà lancé. Aucun passage automatique à une autre tâche.

Chaque bloc contient 64 lignes. Le client retient au plus une carte OpenCL
compatible par fabricant (Intel, NVIDIA), hors sélection ambiguë. Il répartit
le premier groupe équitablement entre deux files indépendantes. Pour la suite,
il minimise le temps de fin estimé à partir de la moyenne des noyaux de chaque
carte, quitte à ne retenir qu’une carte. Un PC sans concurrence ni reprise
traite huit lots en quatre appels HTTPS au lieu de seize. Les clients 0.14.0
peuvent encore demander des lots individuels.
L’administration affiche le fabricant et les microsecondes déclarés par lot.
Le coût indicatif à 0,25 €/kWh reste local : intégration des mesures de la carte
NVIDIA entière, attentes comprises, sans Intel ni consommation du reste du PC.
Si la tâche précédente était une matrice terminée, la variation de
durée inclut les délais humains et le réseau : ce n’est pas un gain GPU isolé.

**Mode manuel** : créer une tâche GPU manuelle et choisir NVIDIA ou Intel
pour chaque lancement. Deux contributions sont nécessaires (2/2).

Le client contacte uniquement `https://icy-mud-0a447fc03.3.azurestaticapps.net/api/gpu`
pour ce calcul (TCP 443, TLS 1.3), sans port entrant. Azure reçoit l’identité
du PC, le numéro de tâche, le bail et les valeurs synthétiques compressées,
ainsi que le fabricant et la durée du noyau en mode automatique.
Ni modèle ni document. Le contrôle NVIDIA est ponctuel et il n’y a pas de
contrôle thermique Intel. Les horaires de simulation ne limitent pas ce test.

## Option privée : GPU Pair sur VPN + mTLS

Ne pas créer de tâche Azure. Le mode direct nécessite un VPN Tailscale
autorisé pour deux PC ; aucun VPN n’est installé automatiquement.
Avec le client Windows 0.17.0, ouvrir PowerShell dans le répertoire
d’installation, utiliser `$python = '.\python\python.exe'` à la place du
Python du kit et passer directement à « Deux PC de confiance ».

Le PC A calcule les lignes 0 à 255, B les lignes 256 à 511. A reçoit 512 Kio
de valeurs FP32, recompose les colonnes et vérifie quatre empreintes contre
une référence CPU. Matrices fixes 512 × 512. Ce test ne distribue pas de LLM,
ne mutualise pas la VRAM et ne prouve pas le matériel utilisé par un tiers.

## Préparation sur chaque PC avec le kit autonome

Extraire le kit dans un dossier personnel, ouvrir PowerShell à sa racine.
Utiliser Python 3.14 x64 et un pilote OpenCL Intel ou NVIDIA compatible.
Les roues du kit Windows sont prévues pour cette version de Python.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --find-links .\wheels -r .\scripts\requirements-gpu-pair.txt
```

Depuis le dépôt sans roues, retirer `--no-index --find-links .\wheels`.
Pour tester uniquement le PC équipé d’un GPU Intel et d’un GPU NVIDIA :

```powershell
.\.venv\Scripts\python.exe .\scripts\gpu_pair.py local
```

Ce mode crée des certificats temporaires et écoute seulement sur 127.0.0.1.
Une carte compatible par fabricant est requise. Le test vérifie les seuils
NVIDIA via nvidia-smi ; aucune mesure thermique équivalente côté Intel.
Éviter les charges concurrentes. Aucun changement de pilote ou de limite matérielle.

## Deux PC de confiance

Connecter manuellement les deux clients Tailscale au même réseau privé.
Limiter les règles Tailscale et le pare-feu de A à B vers A en TCP 9446
sur l’interface Tailscale seulement. Ne pas ouvrir de port Internet. Si ces
restrictions ne sont pas vérifiables, rester en mode local. Les autres ports
OCN ne sont pas requis. Utiliser l’adresse **de A** sur les deux PC :

```powershell
$A = Read-Host 'IPv4 Tailscale de A'
$certs = Join-Path $env:LOCALAPPDATA 'OCN-GPU-Pair'
$python = '.\.venv\Scripts\python.exe'
$lab = '.\scripts\gpu_pair.py'
```

Sur A uniquement :

```powershell
& $python $lab init-server --folder $certs --host $A
Get-FileHash "$certs\server.crt"
```

Sur B uniquement :

```powershell
& $python $lab init-agent --folder $certs --host $A
Get-FileHash "$certs\agent.crt"
```

Copier uniquement `server.crt` de A vers `$certs\server.crt` sur B, puis
`agent.crt` de B vers `$certs\beta.crt` sur A. Comparer les deux copies avec
`Get-FileHash` et les originaux par un canal fiable indépendant. Ne jamais
transférer les `.key` ni réutiliser les certificats de production.
Ces identités expirent après 30 jours. Pour remplacer une identité, utiliser
un nouveau dossier et refaire l’appairage. Retirer `beta.crt` pour retirer l’accès.

Sur A (adapter `--vendor` à la carte de chaque PC, `intel` ou `nvidia`) :

```powershell
& $python $lab serve --folder $certs --host $A --vendor nvidia
```

Dès le message d’attente de A, sous 60 secondes, sur B :

```powershell
& $python $lab join --folder $certs --host $A --vendor intel
```

Le serveur s’arrête après une tentative. En cas d’échec corriger la cause et
relancer les deux commandes. Succès : TLSv1.3, 4/4 lots, 262 144 valeurs et
SHA-256 `b1facd1e0de99fda6a6375283b7f529737f8ad7d8ff3a58dc15020accc0dc3b2`.
Les temps de noyau excluent compilation et transferts. Le temps de l’échange
exclut la préparation et la négociation TLS. Aucune publication Azure.
