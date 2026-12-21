# OCN 1.0.0 — Pilote Sonceboz · observatoire uniquement

Objectif : 5 à 10 postes volontaires sous Windows 10/11 x64. Validation IT
préalable obligatoire : l’exécutable n’est pas signé. Ne pas contourner une
alerte Windows. Le pilote n’est ni une certification de conformité ni une
installation gérée par Intune.

## Sur chaque nouveau poste

1. Recevoir le ZIP d’origine et obtenir son SHA-256 par un canal IT de
   confiance. Comparer avec `Get-FileHash .\OCN-Pilote-1.0.0-x64.zip`.
   En cas d’écart, ne rien exécuter. Ne pas utiliser l’installateur complet.
2. Extraire tout le ZIP dans un dossier neuf du profil utilisateur. Ne pas
   mélanger avec une autre installation OCN. Fermer toute autre instance.
3. Lancer `OpenCompute-Pilote.exe` sans élévation. L’icône OCN doit indiquer
   « Observatoire uniquement » et « Partage désactivé » au premier démarrage.
   Aucun modèle, VPN, calcul, démarrage automatique ou port entrant requis.
   La préparation est hors ligne. L’inscription et le partage exigent HTTPS.
4. Si vous souhaitez participer, ouvrir « Observatoire public Azure » →
   « Portail Azure · mon compte Entra » puis se connecter. Copier l’empreinte
   d’inscription depuis l’icône et la transmettre à l’administrateur par un
   canal interne vérifié. Ne jamais envoyer le fichier agent.dpapi.
5. Après approbation, choisir « Activer / réessayer » et lire la demande
   de consentement. Refuser laisse le partage désactivé. L’accord est mémorisé
   pour les prochains lancements de ce profil, même après réextraction du ZIP.

## Données et retrait

Toutes les 20 secondes environ : charge CPU/GPU, RAM, VRAM, température
et puissance disponibles. Aucun texte, document, pays, nom ou statistique
de jetons envoyé par la sonde. L’administration associe l’identité du PC
au compte Entra. Les agrégats publics peuvent refléter un seul poste.

« Désactiver le partage » arrête les envois. La présence expire après
60 secondes sans rapport ; le dernier rapport reste conservé côté service.
Demander à l’administrateur de révoquer le PC avant retrait définitif.
Quitter OCN puis retirer le dossier extrait et, après validation IT, les
données locales du pilote dans `%LOCALAPPDATA%\OCN-Pilote`. Ne pas retirer
le dossier OCN du client complet. Ne pas redistribuer un profil déjà utilisé.

## Recette administrateur

- Tester d’abord un volontaire, puis étendre progressivement à 5–10 postes.
- Vérifier le propriétaire et l’empreinte dans Administration → Ordinateurs.
  Autoriser la télémétrie seule ; laisser CPU et GPU désactivés.
- Contrôler le passage hors ligne → en ligne après accord, puis hors ligne
  après retrait et expiration. Relancer et vérifier que le retrait persiste.
- Arrêter le déploiement si un poste publie sans accord, affiche des commandes
  de calcul ou présente un problème de stabilité. Consigner le résultat sans
  clé, empreinte complète ni données personnelles dans le bilan partagé.

Le code OCN est sous AGPL-3.0. Distribuer les sources correspondantes aux
participants avec le kit. Les dépendances conservent leurs licences.
