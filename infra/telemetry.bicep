// Compte réservé au dernier état des sondes, sans accès anonyme.
resource storage 'Microsoft.Storage/storageAccounts@2025-06-01' = {
  name: 'stocnmetricschn001'
  location: 'switzerlandnorth'
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: {
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
    allowCrossTenantReplication: false
  }
}

resource tables 'Microsoft.Storage/storageAccounts/tableServices@2025-06-01' existing = {
  parent: storage
  name: 'default'
}

resource readings 'Microsoft.Storage/storageAccounts/tableServices/tables@2025-06-01' = {
  parent: tables
  name: 'readings'
  properties: {}
  dependsOn: [storage]
}
