# Modèle distribué · prototype CPU expérimental

Deux PC de confiance, un seul modèle SmolLM2-135M. Ce prototype Python
séparé n'est pas intégré au client graphique ni au routage des répliques.
A conserve le vocabulaire et les couches 1 à 15 ; B les couches 16 à 30
et la normalisation. A applique la projection de sortie à poids liés.
Chaque poste d'exécution ne lit que sa partition. Les poids sont convertis
en float32 en mémoire. La préparation initiale nécessite le modèle entier.

Sur les deux postes, partir des sources OCN. Depuis `apps\split`, sous
Windows x64 avec uv et Python 3.12 :

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe --torch-backend cpu -r requirements.txt
```

Sur la machine de préparation, placer `config.json`, `tokenizer.json` et
`model.safetensors` de HuggingFaceTB/SmolLM2-135M dans un dossier local.
Révision : https://huggingface.co/HuggingFaceTB/SmolLM2-135M/tree/93efa2f097d58c2a74874c7e644dbc9b0cee75a2
Vérifier la licence des poids séparément. Aucune exécution de code distant.

```powershell
.\.venv\Scripts\python.exe pipeline.py prepare D:\model D:\segments
```

La commande exige un dossier de sortie inexistant, vérifie les empreintes et
compare les logits avec le modèle non découpé. Transférer uniquement `front`
sur A et `back` sur B par un canal de confiance. Ne pas copier les clés.
Utiliser les identités mTLS approuvées du guide trois PC. Autoriser uniquement
B vers A sur TCP 9445 via le réseau privé, jamais sur Internet. Les activations
peuvent révéler le contenu du texte : utiliser des entrées non sensibles.

Sur A, remplacer l'adresse par l'IPv4 Tailscale de A et `beta` par l'alias
du certificat public de B. Saisir le début du texte, attendre le message prêt.

```powershell
.\.venv\Scripts\python.exe pipeline.py coordinate D:\segments\front "$env:LOCALAPPDATA\OCN\desktop\network" 100.80.0.1 beta
```

Sur B, donner son accord pour cette génération en lançant :

```powershell
.\.venv\Scripts\python.exe pipeline.py join D:\segments\back "$env:LOCALAPPDATA\OCN\desktop\network" 100.80.0.1
```

Une session = une complétion gloutonne, 128 jetons de contexte maximum,
32 nouveaux jetons au plus (`--tokens`, 12 par défaut). Le préfixe entier
est recalculé par jeton ; A envoie 576 flottants par position et B renvoie
576 flottants. Arrêt si déconnexion, sans bascule sur une réplique. Les
processus se terminent après la génération. Pas de RPC générique, de service
public ni de fichier transmis. Cette démonstration ne mesure ni les gains
sur Internet ni la faisabilité à grande échelle sur des GPU hétérogènes.
