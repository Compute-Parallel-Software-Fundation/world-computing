# OpenCompute Network — décisions initiales

État initial : dossier vide, sans dépôt Git. Le monorepo commence avec
`apps/web` (interface), `apps/api` (monolithe modulaire, migrations et tests),
`docs` et Compose à la racine. Pas de service vide ni de file de messages
tant qu'aucune tâche n'est exécutée.

## Périmètre et trajectoire

1. Fondation locale : un opérateur inscrit des machines de confiance,
   observe leur présence et leur mémoire GPU déclarée. Vérifier la persistance,
   le cloisonnement des jetons et le passage hors ligne après 60 secondes.
2. [Prototype privé](trois-pc.md) : agent Windows/Linux, détection et plafonds matériels,
   réseau chiffré, identités mTLS révocables, trois machines. Simuler coupures,
   GPU absent, latence et saturation avant de distribuer des tâches.
3. Inférence : ordonnanceur déterministe (compatibilité et mémoire obligatoires,
   puis latence et fiabilité), baux et reprises bornées. D'abord une requête
   par réplique llama.cpp, puis partition expérimentale sur machines approuvées.
   Perdre un fragment peut invalider le cache et interrompre le flux : signaler
   l'échec, proposer un nouveau départ explicite, jamais concaténer deux essais.
4. Communauté : comptes, contributions vérifiées et crédits non monétaires.
5. Durcissement : protocole fermé, isolation, quotas, audit indépendant.
6. Ouverture progressive uniquement après validation de sécurité et de charge.
7. Étudier la fédération et la découverte décentralisée.

Les cinq couches sont l'agent, la découverte (collecteur et registre SQL),
l'ordonnanceur en prévisualisation, le moteur [local facultatif](inference-locale.md)
et la passerelle FastAPI. Le navigateur interroge les tâches toutes les 2 s,
les machines toutes les 5 s et l'historique toutes les 10 s. Sur trois
machines, ces lectures bornées réutilisent l'authentification HTTP sans
maintenir de canal supplémentaire côté navigateur. Pas de WebSocket,
Redis, Celery ni magasin global côté client. Avant de grandir : paginer,
mesurer les écritures de présence, séparer découverte et calcul si nécessaire,
instrumenter avec OpenTelemetry, Prometheus et Grafana. Aucun débit garanti.

## Données et contrat v1

`nodes` : UUID primaire, alias unique, GPU et VRAM totale en Mio, dernière
VRAM libre, dernière présence UTC nullable, empreinte du jeton et expiration.
`telemetry` JSON nullable contient la dernière mesure de l'agent mTLS.
Une ligne par machine : chaque signal remplace le précédent dans le registre.
`readings` conserve séparément l'heure, l'UUID de la sonde, les charges CPU
et GPU et les watts GPU. `generations` conserve l'identifiant de tâche,
l'heure de départ, le mode, les alias successifs, l'état, la latence, le
nombre de jetons et le débit. La fenêtre visible est de 24 h glissantes.
L'API et le collecteur purgent au démarrage puis chaque minute. Si les
deux sont arrêtés, la suppression reprend au prochain lancement.
Révoquer en supprimant la ligne ; les inscriptions expirées sont purgées
à la prochaine inscription réussie. Aucun prompt, nom civil ou jeton brut en base.

Évolution prévue : users → nodes → capabilities, resource_limits (1:1),
heartbeats (7 jours) ; users et models → inference_requests → compute_tasks
→ task_assignments (FK node, index état/fin de bail) → contribution_records
(affectation unique vérifiée) → credit_transactions (clé d'idempotence unique).
Audit_logs : acteur, action, cible, date, sans contenu. Revoir les durées
avant ouverture, sans prolonger l'historique de supervision.

Sous `/api/v1`, JSON, authentification `Authorization: Bearer …` sauf santé :

- `GET /health` : disponibilité SQL, 200 ou 503.
- `GET /monitoring` (opérateur) : agents de calcul libres, occupés ou sans
  signal, compteurs sur 24 h et 30 dernières tâches, tâches en cours
  prioritaires. Une interruption compte comme échec.
- `GET /monitoring/history?minutes=1440` (opérateur) : 15, 60 ou 1440 minutes,
  agrégées par pas de 10 s, 30 s ou 10 min. Chaque point porte l'heure de
  début du pas. Moyennes CPU/GPU par sonde, somme des puissances moyennes
  disponibles, débit et latence moyens des succès par heure de départ.
  Estimation en Wh par intégration trapézoïdale de chaque sonde, sans
  interpolation au-delà de 60 s ou en l'absence de mesure.
- `POST /nodes/register` (opérateur) : `name`, `gpu` facultatif,
  `vram_total_mib` ; 201 avec `id`, `token` affiché une fois et `expires_at`.
  Alias déjà pris : 409. Limite : trois inscriptions locales.
- `POST /nodes/{id}/heartbeat` (jeton de ce nœud) : `vram_free_mib`,
  204. Envoyer toutes les 20 s. L'inscription seule ne vaut pas présence.
- `GET /nodes` (opérateur) : liste des profils, présence et mémoire.
  L'interface ne somme que les machines en ligne.
- `POST /scheduler/preview` (opérateur) : `backend` (`cpu` ou `nvidia`),
  `ram_mib` positive et `vram_mib` (0 pour CPU, positive pour NVIDIA).
  Retourne un profil actif avec télémétrie et mémoire suffisante ou 409.
  Ordre : connexion TLS la plus rapide, puis mémoire libre décroissante
  (RAM ou VRAM selon le cas), puis alias. Ni réservation ni exécution.
- `POST /scheduler/replicas` (opérateur) : mêmes contraintes **par machine**,
  plus `model_sha256` (64 chiffres hexadécimaux minuscules) et `replicas`
  (1 à 3). Liste ordonnée de machines distinctes ayant déclaré la même
  empreinte, ou 409 sans résultat partiel. Voir le [test de placement](trois-pc.md#5-préparer-des-requêtes-indépendantes).
- `GET /models` (opérateur) : liste des alias configurés, vide par défaut.
- `POST /inference` (opérateur) : `prompt` de 1 à 1 024 caractères,
  `max_tokens` de 1 à 256 (128 par défaut). Retour : `text`, `tokens`,
  `latency_ms`, `tokens_per_second` nullable, `truncated`. 429 si occupé,
  502 si le moteur échoue, 503 si désactivé, 504 si le délai est dépassé.
  Appel sur le coordinateur, sans réservation ni persistance du contenu.
- `GET /inference/agents` (opérateur) : alias libres sur le canal mTLS, liste
  vide quand il est désactivé. Un signal de télémétrie seul ne suffit pas.
- `POST /inference/distributed` (opérateur) : depuis 0.7.1, ajouter obligatoirement
  `"scope": "trusted"` au corps de `/inference` (sinon 422, y compris pour
  `"public"`). Cette autorisation concerne la transmission de cette seule
  question et une réattribution au maximum. Retour enrichi de `agent` et
  `attempts` (1 ou 2), latence totale des tentatives, débit du dernier moteur.
  Erreur 503 si aucun agent libre au départ, 502 après échec sans reprise
  possible. Aucun basculement implicite entre local et distant.

Le coordinateur natif est mono-processus. La connexion sortante de chaque
agent est épinglée à son certificat et à l'empreinte déclarée du GGUF chargé.
La répartition tourne entre les connexions libres ; une seule question
en vol par agent. Le contrôle de disponibilité est envoyé au repos toutes
les 8 s, avec exclusion après 20 s sans signal. Chaque tentative reçoit
un identifiant aléatoire et un bail de 95 s. À la déconnexion, au dépassement
du délai ou en cas de réponse invalide, le canal est fermé et seul un autre
agent libre peut reprendre le calcul. Les réponses tardives sont écartées.
Les prompts et réponses restent en mémoire, sans garantie de calcul unique.
Au redémarrage de l'API monoprocédée, les tâches en cours sont signalées
comme interrompues, jamais rejouées.

401 : accès refusé ; 422 : données invalides. Schéma exécutable : `/openapi.json`.
Voir [les risques](../SECURITY.md).
## Ordonnancement des répliques

Le canal mTLS vérifie l'identité et l'empreinte du modèle. Une demande
distante ne réserve qu'un agent libre, dont le canal est actif depuis moins
de 20 secondes sans interruption de signal. Un filtre `zone` est facultatif
sur `/api/v1/inference/distributed` et les deux routes de placement. Il
n'est jamais déduit de l'IP ni retransmis dans la question. À chaque essai
le coordinateur relit les mesures et exclut les autres zones, les identités
non liées au certificat ou les mesures périmées si le filtre est actif.

Score des agents libres : 35 % de fiabilité lissée `(succès + 2)/(essais + 3)`,
25 % de débit `t/(t+10)` en jetons/s, 15 % de mémoire libre `m/(m+4096)`
en Mio, 15 % de latence `50/(50+ms)` et 10 % de charge disponible.
Le débit observé pour ce modèle (moyenne mobile, dernier résultat pondéré
à 30 %) estime la puissance utile, pas les FLOPS ni les watts. Débit et
charge inconnus valent une note neutre. Sans sonde récente, seuls fiabilité
et débit contribuent, sauf filtre de zone qui impose une mesure récente.
Les compteurs par alias sont en mémoire et repartent à zéro au redémarrage.
En cas d'égalité, rotation des agents. Les modèles partagés utilisent un
protocole séparé, sans substitution automatique entre modes.
