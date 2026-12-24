# Déployer sur Azure

Rien n'a encore été déployé. L'image Docker est construite et démarrée à chaque envoi sur GitHub, et le fichier Bicep compile. Le déploiement lui-même n'a pas été essayé. Vérifiez chaque étape.

## Avant de commencer

1. Créez un compte Azure gratuit et installez l'outil `az`.
2. Créez une alerte de budget (par exemple 5 $) dans « Cost Management ».
3. Poussez le code sur GitHub, puis construisez l'image et envoyez-la dans le registre de GitHub (gratuit pour une image publique) :

```bash
docker build -t ghcr.io/VOTRE_COMPTE/ops-agent:0.1.0 .
docker push ghcr.io/VOTRE_COMPTE/ops-agent:0.1.0
```

## Déployer

```bash
az login
az group create -n ops-agent -l canadacentral
az deployment group create -g ops-agent -f infra/main.bicep \
  -p image=ghcr.io/VOTRE_COMPTE/ops-agent:0.1.0 registryServer=ghcr.io \
     registryUsername=VOTRE_COMPTE registryPassword=JETON_GITHUB_LECTURE \
     clientApiKey=$(openssl rand -hex 16) operatorApiKey=$(openssl rand -hex 16)
```

Le fichier Bicep utilise par défaut un modèle plus petit (Qwen2.5-1.5B) pour tenir dans la limite gratuite plus longtemps. Il n'a pas été évalué : ne lui attribuez pas les résultats du README.

Notez les deux clés : elles ne sont pas réaffichées. Le premier appel est lent, car le conteneur du modèle télécharge ses poids à chaque démarrage à froid.

## Vérifier, puis supprimer

```bash
curl https://ADRESSE/healthz
curl -X POST https://ADRESSE/demo/incidents -H "x-api-key: CLE_CLIENT" \
  -H "content-type: application/json" -d '{"fault":"disk_full","seed":3}'
az group delete -n ops-agent   # arrête toute dépense
```

Un diagnostic peut dépasser le délai maximal d'une requête HTTP sur Container Apps, surtout avec un modèle sur processeur. Si cela arrive, rendez la route asynchrone.

## Utiliser Azure OpenAI (facultatif, payant à l'usage)

Remplacez le conteneur du modèle par ces variables : `AZURE_OPENAI_ENDPOINT`, `LLM_API_KEY`, `LLM_MODEL` (nom de votre déploiement), `PRICE_IN_PER_M` et `PRICE_OUT_PER_M` (prix affichés par Azure). Les abonnements d'essai ont souvent un quota nul pour ces modèles.

**Ce chemin est testé contre un faux serveur local, pas contre Azure** (`tests/test_azure_mock.py`). Le faux serveur suit le [format documenté par Microsoft](https://learn.microsoft.com/en-us/azure/foundry/reference/rest/chat-create-chat-completion) : adresse `/openai/v1/chat/completions`, en-tête `api-key`, champs `model` et `messages`. Avant un vrai essai :

- Ne définissez pas `LLM_DISABLE_THINKING` : cette option est propre à Qwen.
- Choisissez un modèle qui accepte `temperature` et `max_tokens`. Le client envoie ces deux champs, que [la plupart des modèles de raisonnement refusent](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/reasoning).
- Lisez [CONFIDENTIALITE.md](CONFIDENTIALITE.md) : les journaux lus par l'agent partiraient chez Microsoft.

## Google Cloud (facultatif)

La même image tourne sur Cloud Run avec un serveur de modèle joignable par `LLM_BASE_URL`. Cette voie n'a pas été préparée en détail ni essayée.
