# OCN 1.0.1 — Pilote Sonceboz · client complet

Objectif : 5 à 10 postes volontaires sous Windows 10/11 x64. Validation IT
préalable obligatoire : l’exécutable n’est pas signé. Ne pas contourner une
alerte Windows. Le pilote n’est ni une certification de conformité ni une
installation gérée par Intune.

## Sur chaque nouveau poste

1. Se connecter au portail membres avec Entra. Choisir **une seule** variante.
   Comparer `Get-FileHash .\OpenCompute-Offline-x64.exe` ou
   `Get-FileHash .\OCN-Pilote-1.0.1-x64.zip` au SHA-256 validé par l’IT.
   En cas d’écart, ne rien exécuter. Fermer toute autre instance OCN.
2. EXE : conserver le rôle Communauté Azure. Pour participer, cocher la
   publication matérielle sans les statistiques de jetons. Lancer OCN.
   ZIP : extraire dans un dossier neuf et court, accessible uniquement à
   l’utilisateur. Lancer `OpenCompute.exe` et répondre au consentement initial.
   Refuser laisse le partage désactivé. Aucun VPN ni port entrant nécessaire.
3. Après accord, la sonde démarre avec OCN. Seuls les PC approuvés peuvent
   publier. L’EXE et le ZIP ont des identités distinctes. Ne pas changer de
   variante en cours de recette. Les agents CPU/GPU sont inclus mais ne
   démarrent pas automatiquement. Ne lancer aucun calcul pendant la recette.
   CUDA et Vulkan sont fournis sans poids. Pour activer l’IA locale, choisir
   un GGUF de confiance dans le gestionnaire de modèles et confirmer le
   redémarrage. Conserver le mode communautaire pour la première recette.
4. Si vous souhaitez participer, ouvrir « Observatoire public Azure » →
   « Portail Azure · mon compte Entra » puis se connecter. Copier l’empreinte
   d’inscription depuis l’icône et la transmettre à l’administrateur par un
   canal interne vérifié. Ne jamais envoyer le fichier agent.dpapi.
5. Après approbation, si nécessaire choisir « Activer / réessayer » et lire
   la demande de consentement. L’accord est mémorisé
   pour les prochains lancements de ce profil, même après réextraction du ZIP.

## Données et retrait

Toutes les 20 secondes environ : charge CPU/GPU, RAM, VRAM, température
et puissance disponibles. Aucun texte, document, pays, nom ou statistique
de jetons envoyé en mode matériel seul. L’administration associe l’identité du PC
au compte Entra. Les agrégats publics peuvent refléter un seul poste.

« Désactiver le partage » arrête les envois. La présence expire après
60 secondes sans rapport ; le dernier rapport reste conservé côté service.
Demander à l’administrateur de révoquer le PC avant retrait définitif.
Quitter OCN puis désinstaller via Windows ou retirer le dossier extrait et,
après validation IT, les données portables dans `%LOCALAPPDATA%\OCN-Portable`. Ne pas retirer
le dossier OCN du client complet. Ne pas redistribuer un profil déjà utilisé.

## Recette administrateur

- Tester d’abord un volontaire, puis étendre progressivement à 5–10 postes.
- Vérifier le propriétaire et l’empreinte dans Administration → Ordinateurs.
  Autoriser la télémétrie seule ; laisser CPU et GPU désactivés.
- Contrôler le passage hors ligne → en ligne après accord, puis hors ligne
  après retrait et expiration. Relancer et vérifier que le retrait persiste.
- Arrêter le déploiement si un poste publie sans accord, lance un calcul
  automatiquement ou présente un problème de stabilité. Consigner le résultat sans
  clé, empreinte complète ni données personnelles dans le bilan partagé.

Le code OCN est sous AGPL-3.0. Distribuer les sources correspondantes aux
participants avec le kit. Les dépendances conservent leurs licences.
