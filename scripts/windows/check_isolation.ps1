param([string]$Profile = (Join-Path $PSScriptRoot 'diagnostic.wsb'))
$ErrorActionPreference = 'Stop'
$document = New-Object System.Xml.XmlDocument
$document.XmlResolver = $null
$reader = [System.Xml.XmlReader]::Create((Resolve-Path -LiteralPath $Profile).Path)
try { $document.Load($reader) } finally { $reader.Dispose() }
$root = $document.DocumentElement
if ($root.Name -cne 'Configuration' -or $root.HasAttributes) { throw 'Profil Sandbox invalide' }
$required = @{
    VGpu = 'Disable'; Networking = 'Disable'; AudioInput = 'Disable'
    VideoInput = 'Disable'; ProtectedClient = 'Enable'; PrinterRedirection = 'Disable'
    ClipboardRedirection = 'Disable'; MemoryInMB = '4096'
}
if ($root.ChildNodes.Count -ne $required.Count) { throw 'Profil incomplet ou options non autorisées' }
foreach ($key in $required.Keys) {
    $nodes = $root.SelectNodes($key)
    if ($nodes.Count -ne 1 -or $nodes[0].HasAttributes -or $nodes[0].InnerXml -cne $required[$key]) {
        throw "Paramètre de confinement incorrect : $key"
    }
}
[pscustomobject]@{
    ProfilHorsLigneValide = $true
    SandboxDisponible = Test-Path "$env:WINDIR\System32\WindowsSandbox.exe"
    IsolationExecutee = $false
    CalculPublicAutorise = $false
}
