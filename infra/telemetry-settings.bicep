// La sonde ne connaît pas le SAS. La fonction ne reçoit que des empreintes.
@secure()
param registry object
resource site 'Microsoft.Web/staticSites@2025-05-01' existing = {
  name: 'swa-ocn-vitrine'
}
resource settings 'Microsoft.Web/staticSites/config@2025-05-01' = {
  parent: site
  name: 'appsettings'
  properties: {
    OCN_AGENTS: string(registry.agents)
    OCN_TABLE_SAS: registry.sas
    OCN_BETA_SAS: registry.beta
  }
}
