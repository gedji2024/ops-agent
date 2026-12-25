# Déployer sur Azure

Cette procédure a été suivie le 24 décembre 2026 (heure de Montréal) sur un essai gratuit d'Azure, région Canada Central, puis toutes les ressources ont été supprimées. Mesures : [RESULTATS.md](RESULTATS.md). Il n'y a pas de version en ligne.

## Avant de commencer

1. Créez un essai gratuit et installez l'outil `az`.
2. Vérifiez que l'abonnement est bien l'essai et que sa limite de dépenses est active : `quotaId` doit commencer par `FreeTrial` et `spendingLimit` doit valoir `On`.

```bash
az login
az rest --method get --url "https://management.azure.com/subscriptions/$(az account show --query id -o tsv)?api-version=2022-12-01"
for p in Microsoft.App Microsoft.OperationalInsights Microsoft.ContainerRegistry Microsoft.ManagedIdentity; do az provider register -n $p --wait; done
```

## Construire l'image

Le registre Azure (Basic) consomme un peu du crédit d'essai. L'application y lit l'image avec une identité gérée : aucun mot de passe de registre n'est enregistré.

```bash
REG=opsagent$(openssl rand -hex 4)
az group create -n ops-agent -l canadacentral
az acr create -g ops-agent -n $REG --sku Basic
az acr login -n $REG
docker build -t $REG.azurecr.io/ops-agent:0.2.0 . && docker push $REG.azurecr.io/ops-agent:0.2.0
```

Sans Docker sur votre poste, lancez le flux GitHub `push-acr`. Il lit le secret `ACR_TOKEN`, un jeton valable trois heures :

```bash
az acr login -n $REG --expose-token --query accessToken -o tsv | gh secret set ACR_TOKEN
gh workflow run push-acr -f registry=$REG.azurecr.io -f tag=0.2.0
```

## Déployer

```bash
az deployment group create -g ops-agent -f infra/main.bicep \
  -p image=$REG.azurecr.io/ops-agent:0.2.0 registryName=$REG \
     clientApiKey=$(openssl rand -hex 16) operatorApiKey=$(openssl rand -hex 16)
```

Pour connaître les deux clés ensuite : `az containerapp secret show -g ops-agent -n ops-agent --secret-name client-key` (ou `operator-key`).

Le conteneur du modèle demande 3 processeurs virtuels et 6 Gio. Il faut donc un environnement avec profils de charge : un environnement « Consommation seule » s'arrête à 2 processeurs et 4 Gio par application. Le fichier Bicep s'en occupe.

## Vérifier, puis supprimer

```bash
curl https://ADRESSE/healthz
curl -X POST https://ADRESSE/demo/incidents -H "x-api-key: CLE_CLIENT" \
  -H "content-type: application/json" -d '{"fault":"disk_full","seed":3}'
OPS_URL=https://ADRESSE CLIENT_API_KEY=CLE_CLIENT python -m evals.remote --split test2 --out evals/results/mon_essai.json
az group delete -n ops-agent   # arrête toute dépense
```

- **Démarrage à froid :** après une période sans appel, l'application passe à zéro. Le conteneur du modèle télécharge alors de nouveau ses poids.
- **Délai maximal :** Container Apps coupe une requête après 240 secondes. Pour un modèle plus lent, rendez la route asynchrone.
- **Approbations :** elles sont en mémoire et disparaissent quand l'application passe à zéro.

## Utiliser Azure OpenAI (facultatif, payant à l'usage)

Donnez au conteneur `api` ces variables : `AZURE_OPENAI_ENDPOINT`, `LLM_API_KEY` (dans un secret), `LLM_MODEL` (nom de votre déploiement), `PRICE_IN_PER_M` et `PRICE_OUT_PER_M` (prix affichés par Azure), et retirez `LLM_DISABLE_THINKING`, qui est propre à Qwen.

Ce chemin a été essayé avec un déploiement `gpt-4.1-mini` (Global Standard, ressource au Canada Est) créé dans l'essai gratuit. Les quotas changent selon l'abonnement et la région : `az cognitiveservices usage list -l canadaeast`.

- Choisissez un modèle qui accepte `temperature` et `max_tokens`. Le client envoie ces deux champs, que [la plupart des modèles de raisonnement refusent](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/reasoning).
- Lisez [CONFIDENTIALITE.md](CONFIDENTIALITE.md) : les journaux lus par l'agent partent chez Microsoft, et un déploiement « Global » peut les traiter hors du Canada.

## Google Cloud (facultatif)

La même image tourne sur Cloud Run avec un serveur de modèle joignable par `LLM_BASE_URL`. Cette voie n'a pas été préparée en détail ni essayée.
