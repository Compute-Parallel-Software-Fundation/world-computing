# Sécurité du prototype

Usage local sur un poste de confiance uniquement. HTTP sans TLS : ne pas
publier les ports, modifier la liaison locale ni installer sur un hôte partagé.
L'API et PostgreSQL n'ont pas de port publié. Le rôle SQL applicatif peut
migrer ses tables, mais n'est pas superutilisateur.

| Risque | Mesure et limite |
| --- | --- |
| Jeton volé ou rejoué | Un secret opérateur statique, jetons machine aléatoires limités à leur UUID pendant 1 h. Un porteur peut rejouer un signal. Supprimer la ligne pour révoquer une machine ; changer le secret opérateur et recréer l'API et le proxy en cas de fuite. |
| Saturation | Corps limités à 8 Kio et débit limité par Nginx, trois places, deux secondes entre signaux. Pas de protection contre un déni de service distribué. |
| Mesures falsifiées | Types et bornes contrôlés ; aucune attestation, récompense ni décision de calcul. |
| Compromission du coordinateur | Aucun canal d'exécution. Avant le réseau privé : mTLS, rotation, anti-rejeu, quotas locaux, pare-feu, isolation des fichiers et du trafic sortant. |
| Dépendances compromises | Verrouiller, examiner les mises à jour et analyser les dépendances et images avant diffusion. |

Ne jamais exposer llama.cpp RPC à Internet. Un VPN ou un conteneur ne rend
pas un pair fiable. Participation publique interdite avant revue indépendante.
Signaler les incidents en privé aux responsables, sans joindre de secrets ;
établir un canal confidentiel avant publication.
