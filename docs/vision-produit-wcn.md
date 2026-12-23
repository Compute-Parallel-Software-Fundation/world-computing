# World Computing Network : tient-on un produit ?

Note de décision — 22 décembre 2026  
Périmètre : analyse uniquement, sans changement du logiciel ou des services.

## 1. Mon avis, franchement

**Oui, il y a une vraie base de produit et une idée qui mérite d'être développée.
Non, nous n'avons pas encore démontré un produit adopté, économiquement viable
ou capable de remplacer une infrastructure de calcul professionnelle.**

Ce n'est plus seulement une présentation : un utilisateur peut installer un
client, utiliser une IA locale, consulter des mesures matérielles et choisir
de contribuer à des démonstrations de calcul. C'est un acquis concret.

Mais un produit ne se valide pas au nombre de fonctionnalités ou de versions.
Il se valide quand des personnes reviennent résoudre un problème important,
avec un résultat fiable, et acceptent d'y consacrer du temps ou un budget.

**Le potentiel n'est pas simplement « additionner les ordinateurs du monde ».
Il est de rendre une capacité de calcul existante réellement utilisable,
compréhensible et contrôlable par ses propriétaires.**

L'idée peut devenir excellente par son exécution et son utilité. Son caractère
unique ou « génial » n'est pas établi par le prototype : il reste à trouver un
usage pour lequel WCN est nettement préférable aux solutions déjà disponibles.

## 2. Ce que nous avons, ce que nous n'avons pas encore

Cette lecture s'appuie sur le dépôt et les validations réalisées pendant le
développement. Ce n'est ni un audit indépendant, ni une étude de marché,
ni une campagne de mesures sur un parc de machines.

| Sujet | Situation actuelle | Ce que cela prouve, et sa limite |
|---|---|---|
| Client et distribution | Packages 2.6.1 publiés, désormais désignés LTS | Une distribution existe ; cela ne prouve pas une installation fiable sur un parc varié. |
| IA locale | Chat local et moteurs CUDA/Vulkan ; inférence réelle validée sur une configuration | Une utilité immédiate existe, sans démontrer la compatibilité générale. |
| Monitoring | CPU, RAM, GPU, VRAM et mesures NVIDIA disponibles | Une visibilité matérielle existe. Les watts GPU ne représentent pas la consommation du PC entier. |
| Identité et contrôle | Comptes, association, révocation, administration et consentements | Des mécanismes de contrôle existent ; ils ne constituent pas une certification de sécurité. |
| Calcul communautaire | Démonstrations CPU/GPU avec résultats contrôlés | Le parcours de contribution fonctionne ; aucune application scientifique ou métier récurrente n'est encore démontrée. |
| Réseau de machines | Présence et capacités déclarées | Une capacité déclarée n'est ni une disponibilité garantie ni une puissance réellement mobilisable. |
| IA répartie | Travaux expérimentaux distincts documentés | Pas de service public de grand modèle réparti entre participants anonymes. |
| Linux | Package disponible | Validation native encore en attente. |
| Adoption et revenus | Pas de données suffisantes dans les éléments examinés | Ni rétention, ni demande commerciale, ni rentabilité démontrées. |

Le statut **LTS** est un engagement de maintenance à définir, pas un certificat
de maturité. Il faudra annoncer sa durée, les plateformes couvertes et la
politique de correctifs. Ne pas inventer ces engagements avant de pouvoir les tenir.

## 3. La proposition de valeur à privilégier

### Pour celui qui prête son ordinateur

> « Mon PC m'est déjà utile localement. Je peux aussi donner une part de ses
> ressources à un projet identifié, en comprenant ce qu'il fait et en gardant
> la possibilité de l'arrêter. »

Le chat local constitue une bonne porte d'entrée : il donne une raison
d'installer WCN même lorsque le réseau n'a pas encore beaucoup de participants.
Mais le chat seul ne suffit pas à différencier durablement le projet.

### Pour celui qui a du travail à faire exécuter

> « Je soumets un traitement précis à un groupe de machines autorisées,
> je récupère un résultat exploitable et je sais ce qui a réussi ou échoué. »

**C'est cette deuxième promesse qu'il reste surtout à construire et à prouver.**
Sans demandeur et sans travail utile, un réseau de contributeurs reste un parc
de ressources potentielles.

### Le premier positionnement que je testerais

**Un petit réseau de confiance pour exécuter des traitements IA par lots,
sur des données publiques ou explicitement autorisées.**

Exemple de premier usage, à développer et non disponible aujourd'hui :
calculer les embeddings d'un corpus public, réparti en lots indépendants,
puis restituer un fichier complet et vérifiable au porteur du projet.

Pourquoi ce choix :

- Un demandeur peut définir un résultat attendu et un délai.
- Les lots indépendants tolèrent mieux les départs de machines qu'un modèle
  unique découpé en couches.
- La comparaison avec une seule machine est mesurable.
- Un corpus public évite de commencer par la difficulté des données sensibles.
- Un groupe de confiance limite le périmètre initial sans promettre qu'il
  supprime tous les risques.

Ce choix reste une hypothèse. Si aucun utilisateur interrogé n'a ce besoin,
il faut changer de traitement, pas construire malgré tout cette fonction.

## 4. Ce que je ne promettrais pas

### « Plusieurs petits GPU deviennent automatiquement un grand GPU »

Non. La mémoire n'est pas un espace partagé magique entre ordinateurs.
Découpage, compatibilité, transferts, synchronisation et pannes ont un coût.
Une chaîne de calcul peut attendre son maillon le plus lent.

La répartition de requêtes indépendantes et le découpage d'un même modèle
sont deux problèmes différents. Le second doit rester une piste de recherche,
pas la promesse centrale du lancement.

### « Ce sera forcément plus rapide ou moins cher que le cloud »

Ce n'est pas démontré. Il faut compter les transferts, le temps perdu,
les résultats à refaire, la validation, l'exploitation et le support.
Une ressource offerte ne rend pas le service gratuit à exploiter.

### « Réutiliser les PC est forcément écologique »

Non démontré également. Une machine peu efficace ou réveillée uniquement pour
contribuer peut consommer davantage qu'une autre solution. Il faut comparer
l'énergie totale par résultat utile, à périmètre équivalent.

### « Le chiffrement permet d'envoyer des données sensibles à n'importe qui »

Non. La protection du transport ne rend pas un poste destinataire digne de
confiance. Un calcul distant peut nécessiter l'accès aux entrées ; les
représentations intermédiaires ne doivent pas être présumées anonymes.

### « Un beau portail et beaucoup de machines prouvent le marché »

Non. L'indicateur décisif est le **travail utile terminé pour un utilisateur
qui souhaite recommencer**, pas la somme de VRAM affichée.

## 5. Les validations à faire avant d'élargir

| Hypothèse | Expérience proposée | Signal recherché |
|---|---|---|
| Quelqu'un a un problème assez important | Dix entretiens avec des demandeurs potentiels, sans commencer par une démonstration | Plusieurs personnes décrivent spontanément un traitement récurrent, son coût et sa solution actuelle. |
| WCN apporte quelque chose de distinct | Comparer ce traitement à leur solution actuelle et à une machine unique | Un avantage précis : simplicité, accès à un parc existant, contrôle ou capacité supplémentaire. |
| Des contributeurs restent volontaires | Pilote limité, consentement explicite et observation sur deux semaines | Usage répété, contrôle compris, absence de gêne jugée inacceptable. |
| L'exploitation est soutenable | Journal des incidents, temps de support et coûts réels | Les incidents diminuent et le coût complet peut être expliqué. |
| Le résultat est digne de confiance | Validation adaptée au traitement et injections de pannes sur le pilote autorisé | Pas de résultat incomplet présenté comme réussi ; erreurs et reprises visibles. |

Les dix entretiens sont un objectif de travail, pas une preuve statistique
de marché. Demander des engagements concrets : un jeu de données public,
une date de pilote, un interlocuteur et un critère d'acceptation.

L'étude concurrentielle reste à faire : outils d'IA locale, ordonnanceurs
de parc, plateformes de calcul volontaire et services de GPU à la demande.
Ne pas revendiquer une nouveauté exclusive avant cette comparaison.

## 6. Feuille de route proposée sur 90 jours

Les nombres ci-dessous sont des **seuils de décision proposés**, pas des
résultats acquis ni des engagements de service.

### Jours 1 à 15 : choisir un problème, pas ajouter des options

- Réaliser les dix entretiens et sélectionner un seul profil de demandeur.
- Obtenir un partenaire pilote avec un traitement récurrent et des entrées
  non sensibles, dont l'utilisation est autorisée.
- Définir les sorties, leur validation et le scénario de référence sur un PC.
- Définir la politique LTS et une procédure de signalement des incidents.

**Passage à la suite :** un demandeur fournit un cas précis et accepte une date
de test. Sinon, poursuivre la découverte plutôt que construire un ordonnanceur
générique.

### Jours 16 à 30 : rendre le socle répétable

- Tester installation, mise à jour et désinstallation sur au moins trois
  configurations Windows autorisées, dont une sans GPU compatible.
- Vérifier dix cycles d'ouverture/fermeture du client et du portail, sans
  console parasite, perte d'identité ou processus oublié.
- Vérifier la révocation, le retrait du partage et l'absence de reprise
  non consentie.
- Valider Linux sur une vraie machine avant de le déclarer pris en charge.
- Préparer signature des distributions, inventaire des dépendances,
  sauvegarde/restauration et revue de sécurité indépendante avant élargissement.

**Passage à la suite :** aucun défaut bloquant connu sur le parcours pilote.
Les contrôles de sécurité des postes sont respectés ; aucun contournement
ou affaiblissement de l'EDR n'entre dans ce plan.

### Jours 31 à 60 : un seul traitement utile de bout en bout

- Un type de tâche intégré et borné, pas l'exécution de programmes arbitraires.
- Un modèle et un format de données identifiés, avec licences vérifiées.
- Une file, des réservations, des délais et des reprises limités.
- Des limites matérielles effectives et un arrêt utilisateur testable.
- Une restitution complète, avec état explicite des lots manquants ou invalides.
- Un protocole de validation défini avant le test : référence, tolérance
  numérique appropriée et détection des résultats absents ou incorrects.

**Objectif de recette :** cinq machines autorisées, au moins deux configurations
matérielles, et 500 lots uniques. Viser au moins 95 % de lots valides dans le
délai convenu, avec un budget de reprises fixé à l'avance. Les reprises et
duplicatas ne comptent pas comme du travail utile supplémentaire.

La réussite de cette recette prouverait un pilote, pas le passage à l'échelle.

### Jours 61 à 90 : vérifier l'envie de recommencer

- Faire utiliser le système à trois demandeurs pilotes indépendants.
- Comparer les résultats à leur méthode habituelle.
- Mesurer leurs retours, leur réutilisation et le temps de support nécessaire.
- Demander un nouvel engagement : campagne suivante, moyens de maintenance,
  financement d'un pilote ou contribution opérationnelle.

**Décision à 90 jours :**

- **Continuer** si au moins deux demandeurs relancent un usage réel et qu'un
  avantage mesuré justifie la complexité.
- **Recentrer** si l'utilité existe surtout pour l'IA locale ou un parc privé.
- **Ralentir l'ouverture publique** si la fiabilité, la sécurité ou l'exploitation
  ne tiennent pas encore. Ce n'est pas un échec de l'idée.

## 7. Le tableau de bord qui décidera de la suite

Ne pas confondre comptes créés, machines associées, machines disponibles et
machines effectivement capables d'exécuter le traitement choisi.

Mesurer au minimum :

- Délai jusqu'au premier résultat utile pour un nouveau demandeur.
- Demandeurs qui reviennent lancer un deuxième traitement.
- Résultats acceptés dans le délai / lots uniques soumis.
- Reprises, abandons, erreurs de validation et incidents par campagne.
- Débit utile de bout en bout, transferts et validation compris.
- Temps de support par installation et par campagne.
- Coût par résultat utile accepté.
- Satisfaction des contributeurs et compréhension du bouton d'arrêt.

Pour l'économie :

> Coût complet = coordination + stockage + transferts + validation +
> reprises + exploitation + support + éventuelle contrepartie aux contributeurs.

Présenter séparément les coûts payés par l'opérateur et ceux supportés par
les contributeurs, notamment électricité et matériel.

Pour l'énergie, ne pas transformer les watts GPU actuels en bilan carbone du
réseau. Il faudrait une mesure système et un scénario de référence comparables.

## 8. Comment financer sans dénaturer l'idée

Le dépôt décrit une structure non lucrative comme un objectif, pas un statut
juridique acquis. Le nom « Foundation » ne suffit pas à constituer cette structure.

Pistes à tester, sans revenu présumé :

1. Financement de pilotes par des organisations ayant un besoin identifié.
2. Installation, exploitation et support d'un réseau de confiance.
3. Partenariats de recherche ou financement de campagnes publiques d'intérêt
   collectif, avec budget et résultats transparents.
4. Hébergement géré et services complémentaires compatibles avec les licences.

Un socle ouvert et des services payants ne sont pas nécessairement incompatibles,
mais les obligations AGPL et les licences des moteurs et modèles doivent être
respectées et examinées pour l'offre choisie.

Avant une collecte ou une commercialisation : clarifier responsables, statuts,
contrats, traitement des données, responsabilité et règles d'affectation des fonds
avec les interlocuteurs juridiques compétents.

**Je ne commencerais ni par une cryptomonnaie, ni par une place de marché,
ni par une rémunération automatique des GPU.** Ces mécanismes ajoutent des
problèmes économiques et opérationnels avant de valider l'utilité du calcul.

## 9. Où se construira la différence

Pas dans le globe animé, le nombre de versions ou le seul fait de proposer
un chat local. Ces éléments peuvent améliorer l'expérience, sans constituer
à eux seuls une barrière durable.

Une différence crédible pourrait venir de :

- L'installation réellement simple sur des postes hétérogènes.
- Un consentement compréhensible et des limites effectivement appliquées.
- Des recettes de traitement utiles, reproductibles et faciles à lancer.
- Une gestion honnête des pannes et de la disponibilité.
- Une communauté qui fait confiance au projet et obtient des résultats.
- Une gouvernance claire et une exploitation soutenable.

Ces avantages doivent être observés chez des utilisateurs extérieurs au
développement, pas seulement affirmés par nous.

## 10. Ma recommandation finale

**Garder la vision mondiale ; réduire fortement le premier problème à résoudre.**

Vous avez dépassé le stade de l'idée abstraite. Il y a assez de concret pour
convaincre un premier partenaire de tester. Il n'y a pas encore assez de preuves
pour promettre un cloud mondial, une économie garantie ou une confidentialité
sur des machines inconnues.

La prochaine étape décisive n'est donc pas « ajouter davantage de fonctions » :

> Trouver une personne qui a un vrai traitement à faire, le terminer sur un
> petit réseau autorisé, mesurer l'intérêt, puis vérifier qu'elle revient.

**Mon verdict : potentiel réel, prototype utilisable, produit encore à valider.
Cela mérite un pilote ciblé et mesuré, pas encore une ouverture massive.**

### Références internes consultées

- [État du projet et distribution publique](../README.md)
- [Promesses et limites affichées sur le portail](../apps/web/network/index.html)
- [Architecture et trajectoire du prototype privé](architecture.md)
- [Limites documentées du partage de modèle](modele-partage.md)
- [Licence des contributions et gouvernance proposée](../CONTRIBUTING.md)

Les documents historiques peuvent décrire un état antérieur. Leur présence
ne prouve pas qu'une fonctionnalité a été intégrée, déployée ou testée sur
plusieurs machines réelles dans l'édition publique.
