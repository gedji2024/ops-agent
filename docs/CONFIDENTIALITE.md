# Confidentialité : Loi 25 et RGPD

Note de travail, pas un avis juridique. Sources consultées le 24 décembre 2026.

**Aujourd'hui, l'application n'utilise que des données synthétiques.** Cette note décrit ce qu'il faudrait faire avant de lui donner de vrais journaux.

## Où pourraient se trouver des renseignements personnels

- **Journaux et métriques** : nom de compte, adresse IP, courriel ou identifiant de client dans un message d'erreur.
- **Traces** (`TRACE_FILE`) : arguments des outils et jusqu'à 600 caractères de chaque réponse.
- **Approbations** : nom de la personne qui approuve ou refuse, en mémoire ou dans `APPROVAL_DB`.
- **Appels au modèle** : l'alarme et tout ce que l'agent a lu.

Un renseignement personnel est celui qui concerne une personne physique et permet, directement ou indirectement, de l'identifier ([Loi sur le privé, art. 2](https://www.legisquebec.gouv.qc.ca/fr/document/lc/P-39.1)). Le RGPD a une définition proche et cite les identifiants en ligne ([art. 4](https://eur-lex.europa.eu/legal-content/FR/TXT/HTML/?uri=CELEX:32016R0679)).

## Quelle loi s'applique

- **Loi 25** : elle a modifié les lois québécoises existantes. Pour une entreprise, le texte à lire est la [Loi sur le privé (P-39.1)](https://www.legisquebec.gouv.qc.ca/fr/document/lc/P-39.1). Un organisme public suit une autre loi. La Commission d'accès à l'information (CAI) présente les [principaux changements](https://www.cai.gouv.qc.ca/protection-renseignements-personnels/sujets-et-domaines-dinteret/principaux-changements-loi-25).
- **RGPD** : il s'applique si l'organisation est établie dans l'Union, ou si elle y offre des biens ou des services à des personnes ou y suit leur comportement ([art. 3](https://eur-lex.europa.eu/legal-content/FR/TXT/HTML/?uri=CELEX:32016R0679)). Il ne s'applique donc pas à tous les projets québécois.

## Ce que l'application fait, et ce qui manque

| Sujet | Règle | Déjà en place | À faire avant de vraies données |
|---|---|---|---|
| Évaluation préalable | EFVP pour un projet de système qui traite des renseignements personnels (P-39.1, art. 3.3). Analyse d'impact si le risque est élevé (RGPD, art. 35). | Rien | La faire avant de brancher de vrais journaux |
| Minimisation | Ne recueillir que le nécessaire (P-39.1, art. 5 ; RGPD, art. 5) | L'agent ne lit que les serveurs de son incident | Masquer noms, courriels et adresses IP avant l'agent et avant les traces |
| Conservation | Détruire ou anonymiser une fois le but atteint (P-39.1, art. 23) ; durée limitée (RGPD, art. 5) | Les traces sont désactivées par défaut | Fixer une durée et effacer automatiquement : **le code ne le fait pas** |
| Sécurité | Mesures adaptées à la sensibilité (P-39.1, art. 10 ; RGPD, art. 32) | Deux clés, aucune clé stockée par la page, approbation à usage unique | Comptes individuels, chiffrement, journal des accès |
| Incident de confidentialité | Réduire le risque, aviser s'il y a un risque de préjudice sérieux, tenir un registre (P-39.1, art. 3.5 et 3.8) | Rien | Écrire la procédure et nommer un responsable |

## Appels à un modèle hors Québec

Le modèle local garde les données sur la machine. Avec Azure OpenAI ou un autre service, les journaux lus par l'agent partent chez un fournisseur.

- **Québec** : avant une communication hors Québec, y compris vers une autre province, il faut une EFVP qui conclut à une protection adéquate, puis une entente écrite (P-39.1, art. 17 ; [CAI](https://www.cai.gouv.qc.ca/protection-renseignements-personnels/information-entreprises-privees/utilisation-communication-renseignements-personnels)). La CAI publie un [guide de l'EFVP](https://www.cai.gouv.qc.ca/uploads/pdfs/CAI_GU_EFVP.pdf).
- **Fournisseur** : un contrat écrit est requis (P-39.1, art. 18.3 ; RGPD, art. 28).
- **Union européenne** : un transfert vers un pays tiers doit respecter le chapitre V (RGPD, art. 44 et suivants).

Choisir la région « Canada » ne suffit pas à conclure : vérifiez où le modèle est exécuté, ce que le fournisseur conserve et qui y a accès.

## Décisions automatisées et révision humaine

- **Québec** : une décision fondée exclusivement sur un traitement automatisé de renseignements personnels oblige à informer la personne, à expliquer la décision sur demande et à lui permettre de présenter ses observations à quelqu'un qui peut la réviser (P-39.1, art. 12.1).
- **Union européenne** : une personne a le droit de ne pas faire l'objet d'une telle décision si elle a des effets juridiques ou l'affecte de manière significative, sauf exceptions (RGPD, art. 22).

Ici, l'agent propose une action sur un serveur, pas une décision sur une personne, et un opérateur doit l'approuver. Deux limites demeurent :

- **Une approbation donnée sans lire n'est pas une vraie révision.** La page montre donc les preuves et l'action exacte avant les boutons.
- **Un autre usage changerait l'analyse**, par exemple noter le travail d'un employé à partir des journaux.

## Avant d'utiliser de vraies données

1. Faire valider l'usage par la personne responsable de la protection des renseignements personnels.
2. Faire l'EFVP.
3. Masquer les renseignements personnels à l'entrée, puis le tester.
4. Garder le modèle local, ou signer l'entente avec le fournisseur.
5. Fixer et automatiser la durée de conservation.
6. Donner un compte à chaque opérateur.
