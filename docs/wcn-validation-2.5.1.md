# World Computing Network — dossier de validation avant 2.5.1

**Clôture de l’alerte 2.5.0 signalée par l’utilisateur le 22 décembre 2026.**
Conclusion IT rapportée : « add rules ». La mise en application et la portée
des règles ne sont pas vérifiées. Cette clôture ne confirme pas un faux positif
et ne vaut pas autorisation de compiler, tester, installer ou diffuser une
nouvelle version.

L’objet de l’analyse est le client Windows x64 **2.5.0.0**,
pas une nouvelle compilation. Le 22 décembre 2026 à 01:21:19 (heure du poste),
Cortex XDR, composant Analyse locale, a signalé « Exécutable suspect détecté »
(`c0400055`). Le SHA-256 de l’application installée correspond à celui du
rapport au premier relevé. Au second relevé, le même chemin contient la
version 2.4.0.0. La cause du changement n’est pas établie. Le verdict
n’indique ni la fonction en cause ni un faux positif confirmé.

**Demande à l’équipe sécurité :** examiner l’événement et le fichier identifié
ci-dessous dans le circuit interne, confirmer la provenance du paquet, puis
statuer sur la nécessité d’une analyse éditeur. Consigner le numéro de dossier,
le verdict et le périmètre des essais autorisés. Ne joindre aucun code
d’association, jeton, profil local ou secret. Aucune demande d’exclusion.

## Manifeste SHA-256 du 22 décembre 2026

| Fichier contrôlé | Octets | Authenticode | SHA-256 |
|---|---:|---|---|
| Installateur WCN-2.4.0-x64.exe | 2 107 816 | Non signé | `2E688991893190B60B61D6CBA6887E56993D88E2D291AB9E2FCA5E0E333F1E6C` |
| Installateur WCN-2.5.0-x64.exe | 2 115 103 | Non signé | `E14C522E8F190C9053863597AF1BC6A856713D55BA509F142D394DD812BF7A7F` |
| WCN.exe 2.5.0.0, premier relevé et signalement | 45 056 | Non signé | `E1189A26728660164CA19C8CBF041FAD0D07F328EFE392826F45E3442C319D7F` |
| WCN.exe 2.4.0.0, second relevé | 25 088 | Non signé | `0A9E8598DB0377F58647FF746CC9BBABADEDFC35AABC1B0734B24CAA7EDBA4C3` |
| System32\OpenCL.dll 3.0.6.0 | 478 440 | Valide | `BECD06C9B78D2811AB4CFF59DD67143EB0F8FED9462CFDC550A1E8FAC4715275` |
| System32\nvml.dll 8.17.15.8142 | 1 322 192 | Valide | `56F6F3302B0A7DC86B99EA4FC0CCB82E05CC585F917E5F172F40F2926EA01B17` |

Les deux DLL système portent une signature Microsoft Windows Hardware
Compatibility Publisher. Leurs empreintes sont propres aux versions de ce
poste. Ce constat ne certifie ni l’application ni la chaîne complète des pilotes.
La copie de compilation `dist\wcn\WCN.exe` était absente lors du relevé ;
les empreintes des clients sont celles des copies installées successives. Aucune conclusion
sur la cause de cette absence.

## Comparaison vérifiée

- **Sonceboz** : un installateur unique ne signifie pas une application sans
  dépendances. Le [paquet du pilote](../scripts/windows/installer.iss) inclut
  notamment Python, CUDA et Vulkan. Le dossier installé contient 197 DLL,
  dont `cublas64_13.dll` et `cudart64_13.dll`. Ce décompte ne mesure pas les
  bibliothèques effectivement chargées.
- **Public 2.4.0** (référence Git `63f2ab3`) : client .NET Framework x64,
  interface Windows, identité DPAPI, télémétrie facultative et calcul CPU
  ponctuel. Fermer la fenêtre quitte le client.
- **Public 2.5.0** (sources locales non publiées) : le [script de construction](../scripts/wcn/build.ps1)
  compile le [client](../scripts/wcn/Client.cs), le [menu](../scripts/wcn/Tray.cs)
  et le [module GPU](../scripts/wcn/Gpu.cs) dans le même exécutable avec le
  [tableau de bord](../scripts/wcn/dashboard.html) embarqué. L’[installateur](../scripts/wcn/installer.iss)
  ne livre aucune DLL applicative ; zéro DLL dans le dossier installé.
  Le calcul dépend du chargeur OpenCL Windows et de NVML. La croix masque
  désormais la fenêtre : elle ne suspend pas les envois.

## Droits et flux prévus par le code, non observés en exécution

- Installation par utilisateur sans élévation demandée. Inventaire matériel
  par WMI et lecture du registre matériel. Écriture sous `%LOCALAPPDATA%`
  du programme et, dans `WorldComputingNetwork`, de l’identité protégée par
  DPAPI utilisateur et du tableau de bord local horodaté. Ce dernier conserve
  le dernier état sur disque. Aucun serveur HTTP local dans le client public.
- Démarrage à la connexion facultatif, valeur `WorldComputingNetwork.Public`
  sous `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, absente au relevé.
  Aucune reprise automatique du partage. Distinguer masquer, suspendre les
  envois, retirer les capacités et quitter dans la recette utilisateur.
- Client : HTTPS sortant 443, TLS 1.2, redirections HTTP refusées, vers
  `xcskxczqvbpkureanrmc.supabase.co/rest/v1/rpc/`. Après accord,
  `windows_report` assure l’association et transmet les capacités et la
  présence toutes les cinq minutes. Les appels sont authentifiés par appareil.
  Le portail web gère séparément la connexion du membre.
- `cpu_job` et `gpu_job` : un lot par consentement distinct, réservation,
  annulation ou soumission. Le code GPU est intégré ; la réponse attendue
  contient un indice et un identifiant de réservation, pas de code à exécuter.
  GPU : matrice FP32 de 65 536 valeurs par lot et durée déclarée. Vérification
  de résultat, pas de preuve de calcul. La [migration GPU](../supabase/migrations/20261222000000_gpu.sql)
  a été testée localement puis appliquée sur Supabase. Le lien de l’observatoire ouvre
  `https://opensource4manufacturing.github.io/world-computing/` dans le navigateur.

## Recette réseau 2.5.0

Le 22 décembre 2026, le client léger 2.5.0.0 réinstallé avec l’empreinte
signalée a terminé le diagnostic et le test GPU local avec le code 0.
Sur RTX PRO 4000 Blackwell Laptop, le bloc 0 a produit 65 536 valeurs FP32
conformes (286 µs de noyau rapportées, 49 °C avant et après). SHA-256 des
octets bruts vérifié indépendamment :
`d27e7ddcdc68a233dfea7cbd9b1202b45497bd0efa924e136f81206effee035e`.
Ce test n’a ni réservé ni soumis de lot sur le réseau.

Les six migrations et les tests SQL ont réussi sur PostgreSQL jetable.
Les quatre empreintes serveur, calculées sur le texte base64 et non sur les
octets bruts, correspondent aux références indépendantes. Après annulation
des données de test : quatre lots, zéro validation.

**Recette du 22 décembre 2026.** Les cinq prérequis étaient conformes. Sur
autorisation explicite, la migration a été appliquée une fois sans sauvegarde
confirmée. L’API publique a conservé 4 lots CPU et 78 498 nombres premiers.
Le compteur GPU est passé de 0 à 4 entre les relevés (262 144 valeurs,
1 288 µs déclarées). Le passage à 1 seul lot n’a pas été observé séparément.
Ces agrégats ne permettent pas d’attribuer les lots à un poste. Publication
autorisée pour le portail et l’installateur 2.5.0 non signé uniquement.

**Protocole de référence — ne pas rejouer la migration en production :**

1. Après accord pour la migration, vérifier le projet cible et la possibilité
   de restauration. La requête suivante doit donner `true` sur les cinq colonnes.
   Sinon, arrêter et vérifier l’état du schéma sans rejouer les migrations.

   ```sql
   select to_regclass('public.cpu_batches') is not null as cpu_present,
          to_regclass('public.gpu_batches') is null as gpu_absent,
          to_regprocedure('public.observatory()') is not null as observatory_present,
          to_regprocedure('public.cpu_totals()') is null as cpu_totals_absent,
          to_regprocedure('public.gpu_job(text,text,uuid,text,integer)') is null as gpu_job_absent;
   ```

2. Relever `select public.observatory();` puis appliquer une seule fois la
   [migration GPU](../supabase/migrations/20261222000000_gpu.sql) dans une nouvelle
   requête. Ne pas exécuter le script de test local sur Supabase. Vérifier
   les agrégats CPU inchangés, `gpu_verified = 0` et `gpu_us = null`.
3. Avec consentement explicite du participant, activer le partage et lancer
   un seul lot depuis le client 2.5.0. Vérifier le retour `verified` et le
   passage du compteur à 1 avec une durée positive. Arrêter en cas d’écart.
4. Après consentement pour chacun des trois autres lots, vérifier le total
   de 4 blocs (262 144 valeurs) et l’absence de nouvelle réservation automatique.
   Ne publier le portail et l’installateur ensemble qu’après validation de la
   recette et accord de diffusion.

## Critères de validation d’une édition publique complète

Le pilote Sonceboz d’environ 740 Mo sert de référence fonctionnelle. Sa
taille n’est ni une exigence de conformité ni une preuve d’équivalence.
Les contrôles suivants restent à réaliser sur une édition publique complète :

| Exigence | Preuve attendue |
|---|---|
| Installation unique par utilisateur | Sur un compte Windows standard, installation, lancement, mise à jour et désinstallation sans demande administrateur ni copie manuelle de DLL. |
| Dépendances du paquet | Inventaire des versions, origines, licences de redistribution et empreintes de Python, FastAPI, PostgreSQL, llama.cpp et des composants GPU. Distinguer les prérequis fournis par les pilotes. |
| Indépendance des deux éditions | Vérifier que le paquet public ne contient ni configuration privée Azure, ni certificats privés, ni données Sonceboz. La mise à jour et la désinstallation publiques doivent laisser le pilote privé intact. |
| Tableau de bord et services locaux | Vérifier que le tableau de bord et la base locale ne sont pas accessibles depuis un autre poste et qu’aucun secret ne figure dans l’interface ou les journaux. |
| Supabase et consentement | Vérifier sur un environnement de test que la contribution publique utilise une identité distincte, sans reprise des consentements privés ni calcul automatique au démarrage. |
| Protection du poste | Documenter le verdict sur les fichiers finaux avec la politique Cortex XDR inchangée. Le fonctionnement sans élévation Windows est un contrôle distinct. |

## Conditions avant toute diffusion

1. Obtenir le verdict sécurité sur la 2.5.0 et traiter les éventuelles
   corrections. Ne pas déduire l’innocuité du fonctionnement du pilote.
2. Pour une future version approuvée, figer la révision source et les versions
   des outils. Faire contrôler la provenance des compilateurs et des pilotes.
3. Faire signer par le service de signature Authenticode de l’éditeur, avec
   certificat de signature de code reconnu, clé privée protégée hors dépôt
   et horodatage de confiance. Vérifier séparément l’application et le
   paquet final ; archiver les empreintes des fichiers effectivement signés.
4. Recette autorisée sur poste protégé : installation, désinstallation,
   identité, démarrage volontaire, refus et retrait des consentements,
   fermeture, arrêt des envois, contrôles thermiques et mémoire, calcul réel
   et validation serveur. Les tests SQL synthétiques ne remplacent pas cet essai.
5. Exiger l’accord de diffusion sur les artefacts finaux. Une signature
   atteste l’origine et l’intégrité, pas l’absence de risque.
