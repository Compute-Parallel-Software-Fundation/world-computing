resource tables 'Microsoft.Storage/storageAccounts/tableServices@2025-06-01' existing = {
  name: 'stocnmetricschn001/default'
}
resource beta 'Microsoft.Storage/storageAccounts/tableServices/tables@2025-06-01' = {
  parent: tables
  name: 'ocnbeta'
  properties: {}
}
