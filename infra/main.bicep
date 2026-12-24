// Azure Container Apps: the API plus an open-weight model server in the same replica.
// Scales to zero when idle. Deploy: see docs/DEPLOIEMENT.md
param location string = resourceGroup().location
param image string
param registryServer string
param registryUsername string
@secure()
param registryPassword string
@secure()
param clientApiKey string
@secure()
param operatorApiKey string
param modelRepo string = 'Qwen/Qwen2.5-1.5B-Instruct-GGUF:Q4_K_M'

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'ops-agent-logs'
  location: location
  properties: { sku: { name: 'PerGB2018' }, retentionInDays: 30, workspaceCapping: { dailyQuotaGb: 1 } }
}

resource env 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'ops-agent-env'
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: { customerId: logs.properties.customerId, sharedKey: logs.listKeys().primarySharedKey }
    }
  }
}

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'ops-agent'
  location: location
  properties: {
    managedEnvironmentId: env.id
    configuration: {
      ingress: { external: true, targetPort: 8000, allowInsecure: false }
      registries: [ { server: registryServer, username: registryUsername, passwordSecretRef: 'registry' } ]
      secrets: [
        { name: 'registry', value: registryPassword }
        { name: 'client-key', value: clientApiKey }
        { name: 'operator-key', value: operatorApiKey }
      ]
    }
    template: {
      scale: { minReplicas: 0, maxReplicas: 1 } // approvals live in memory: one replica, and pending ones are lost at scale to zero
      containers: [
        {
          name: 'api'
          image: image
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: [
            { name: 'LLM_BASE_URL', value: 'http://127.0.0.1:8080/v1' }
            { name: 'CLIENT_API_KEY', secretRef: 'client-key' }
            { name: 'OPERATOR_API_KEY', secretRef: 'operator-key' }
          ]
        }
        {
          name: 'llm'
          image: 'ghcr.io/ggml-org/llama.cpp:server'
          args: [ '-hf', modelRepo, '-c', '8192', '-np', '1', '--jinja', '--host', '127.0.0.1', '--port', '8080' ]
          resources: { cpu: json('1.5'), memory: '3Gi' }
        }
      ]
    }
  }
}

output url string = 'https://${app.properties.configuration.ingress.fqdn}'
