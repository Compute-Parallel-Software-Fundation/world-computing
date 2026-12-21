// Vitrine seule : aucun dépôt lié, aucune base ou API à provisionner.
resource showcase 'Microsoft.Web/staticSites@2025-05-01' = {
  name: 'swa-ocn-vitrine'
  location: 'westeurope'
  sku: {
    name: 'Free'
    tier: 'Free'
  }
  properties: {
    allowConfigFileUpdates: false
  }
}

output hostname string = showcase.properties.defaultHostname
