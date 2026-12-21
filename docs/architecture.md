# OpenCompute Network — décisions initiales

État initial : dossier vide, sans dépôt Git. Le monorepo commence avec
`apps/web` (interface), `apps/api` (monolithe modulaire, migrations et tests),
`docs` et Compose à la racine. Pas de service vide ni de file de messages
tant qu'aucune tâche n'est exécutée.

## Périmètre et trajectoire

1. Fondation locale : un opérateur inscrit des machines de confiance,
   observe leur présence et leur mémoire GPU déclarée. Vérifier la persistance,
   le cloisonnement des jetons et le passage hors ligne après 60 secondes.
2. Prototype privé : agent Windows/Linux, détection et plafonds matériels,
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

Les cinq couches sont l'agent (futur client), la découverte (registre SQL),
l'ordonnanceur et le moteur (désactivés), et la passerelle FastAPI. Le navigateur
interroge cette dernière toutes les 10 s. Pour trois nœuds, pas de WebSocket,
Redis, Celery ni magasin global côté client. Avant de grandir : paginer,
mesurer les écritures de présence, séparer découverte et calcul si nécessaire,
instrumenter avec OpenTelemetry, Prometheus et Grafana. Aucun débit garanti.

## Données et contrat v1

`nodes` : UUID primaire, alias unique, GPU et VRAM totale en Mio, dernière
VRAM libre, dernière présence UTC nullable, empreinte du jeton et expiration.
Une ligne par machine, pas d'historique : chaque signal remplace le précédent.
Révoquer en supprimant la ligne ; les inscriptions expirées sont purgées
à la prochaine inscription réussie. Aucun prompt, nom civil ou jeton brut en base.

Évolution prévue : users → nodes → capabilities, resource_limits (1:1),
heartbeats (7 jours) ; users et models → inference_requests → compute_tasks
→ task_assignments (FK node, index état/fin de bail) → contribution_records
(affectation unique vérifiée) → credit_transactions (clé d'idempotence unique).
Audit_logs : acteur, action, cible, date, sans contenu ; 30 jours comme les
métadonnées de tâches. Revoir ces durées avant ouverture.

Sous `/api/v1`, JSON, authentification `Authorization: Bearer …` sauf santé :

- `GET /health` : disponibilité SQL, 200 ou 503.
- `POST /nodes/register` (opérateur) : `name`, `gpu` facultatif,
  `vram_total_mib` ; 201 avec `id`, `token` affiché une fois et `expires_at`.
  Alias déjà pris : 409. Limite : trois inscriptions locales.
- `POST /nodes/{id}/heartbeat` (jeton de ce nœud) : `vram_free_mib`,
  204. Envoyer toutes les 20 s. L'inscription seule ne vaut pas présence.
- `GET /nodes` (opérateur) : liste des profils, présence et mémoire.
  L'interface ne somme que les machines en ligne.

401 : accès refusé ; 422 : données invalides. Schéma exécutable : `/openapi.json`.
Voir [les risques](../SECURITY.md).
