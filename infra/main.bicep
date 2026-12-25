// Azure Container Apps: the API plus an open-weight model server in the same replica.
// Scales to zero when idle. Deploy: see docs/DEPLOIEMENT.md
param location string = resourceGroup().location
param image string
param registryName string // an Azure Container Registry in the same resource group
@secure()
param clientApiKey string
@secure()
param operatorApiKey string
param modelRepo string = 'Qwen/Qwen3-4B-GGUF:Q4_K_M'

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'ops-agent-logs'
  location: location
  properties: { sku: { name: 'PerGB2018' }, retentionInDays: 30, workspaceCapping: { dailyQuotaGb: 1 } }
}

resource env 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'ops-agent-env'
  location: location
  properties: {
    workloadProfiles: [ { name: 'Consumption', workloadProfileType: 'Consumption' } ] // allows 4 vCPU and 8 GiB per replica
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: { customerId: logs.properties.customerId, sharedKey: logs.listKeys().primarySharedKey }
    }
  }
}

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = { name: registryName }

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'ops-agent-id'
  location: location
}

// AcrPull: the app may read images, nothing else. No registry password is stored.
resource pull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(registry.id, identity.id, 'acrpull')
  scope: registry
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '7f951dda-4ed3-4680-a7ca-43fe172d538d')
  }
}

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'ops-agent'
  location: location
  dependsOn: [ pull ]
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${identity.id}': {} } }
  properties: {
    managedEnvironmentId: env.id
    workloadProfileName: 'Consumption'
    configuration: {
      ingress: { external: true, targetPort: 8000, allowInsecure: false }
      registries: [ { server: registry.properties.loginServer, identity: identity.id } ]
      secrets: [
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
            { name: 'LLM_MODEL', value: 'qwen3-4b' }
            { name: 'LLM_DISABLE_THINKING', value: '1' }
            { name: 'LLM_TIMEOUT_S', value: '220' }
            { name: 'CLIENT_API_KEY', secretRef: 'client-key' }
            { name: 'OPERATOR_API_KEY', secretRef: 'operator-key' }
          ]
        }
        {
          name: 'llm'
          image: 'ghcr.io/ggml-org/llama.cpp:server'
          args: [ '-hf', modelRepo, '-c', '8192', '-np', '1', '--jinja', '--cache-ram', '0', '--host', '127.0.0.1', '--port', '8080' ]
          resources: { cpu: json('3'), memory: '6Gi' }
        }
      ]
    }
  }
}

output url string = 'https://${app.properties.configuration.ingress.fqdn}'
