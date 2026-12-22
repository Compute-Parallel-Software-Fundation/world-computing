# World Computing Network — dossier de validation avant 2.5.1

**Décision en attente.** L’objet de l’analyse est le client Windows x64 **2.5.0.0**,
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
  a été testée localement uniquement. Le lien de l’observatoire ouvre
  `https://opensource4manufacturing.github.io/world-computing/` dans le navigateur.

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
