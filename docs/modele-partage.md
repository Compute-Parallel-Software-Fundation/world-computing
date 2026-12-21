# OCN 0.18.0 · deux façons de partager les couches d’un modèle

## Deux GPU sur le même PC Windows

Sur le coordinateur installé, terminer les échanges puis ouvrir le menu OCN →
**IA privée · essayer deux GPU Vulkan**. La confirmation redémarre les services
pour cette session uniquement. Le modèle GGUF configuré ne change pas. Ouvrir
le catalogue privé pour vérifier la paire de périphériques sélectionnée.
Un redémarrage normal rétablit la sélection automatique. Si le démarrage échoue,
relancer OCN normalement ; aucun profil n’est réécrit.

Le moteur attend exactement deux périphériques Vulkan. Il déduit 1 536 Mio
par carte du budget libre déclaré. Pour Intel, il limite aussi la part selon la
RAM disponible et la taille du modèle. Les budgets relatifs guident llama.cpp,
qui affecte des couches entières ; ils ne garantissent pas que tout modèle
tiendra en mémoire. Aucune activation ne quitte le PC dans une inférence locale.

Essai local Qwen3 14B Q5_K_M : Intel Graphics, couches 0 à 3 (914 Mio de
poids), NVIDIA RTX PRO 4000, couches 4 à 40 (8 598 Mio). Le moteur a confirmé
41/41 couches sur GPU. Le partage n’implique pas un gain de vitesse.

## Deux processus privés · SmolLM2-135M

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

Les deux participants doivent utiliser la version 0.18.0 du protocole (v2).
Le CPU est le choix par défaut. L’option `--device cuda` de chaque processus
nécessite une installation PyTorch CUDA compatible, non fournie par le verrou
CPU ci-dessus. Pas de repli silencieux. Cette option n’a pas été testée sur deux GPU distants.

Une session = une complétion gloutonne, 128 jetons de contexte maximum,
32 nouveaux jetons au plus (`--tokens`, 12 par défaut). Chaque partie garde
son propre cache de clés et valeurs en mémoire. A envoie 576 flottants par
position du préfixe une seule fois, puis une position par jeton. B renvoie
576 flottants à chaque échange. Arrêt si déconnexion, sans bascule sur une réplique. Les
processus se terminent après la génération. Pas de RPC générique, de service
public ni de fichier transmis. Cette démonstration ne mesure ni les gains
sur Internet ni la faisabilité à grande échelle sur des GPU hétérogènes.

Validation en boucle locale sur un PC, deux processus CPU et TLS 1.3 mutuel :
pour 5 jetons initiaux et 8 générés, les 8 identifiants sont identiques à
la référence complète. Tenseurs aller et retour : 46 080 octets au lieu de
175 104 sans cache, hors en-têtes et TLS. Le temps aller-retour inclut le
calcul de B ; le temps de calcul déclaré par B n’est pas une mesure de réseau.
Tests sans poids : `.\.venv\Scripts\python.exe -m unittest test_pipeline`.
