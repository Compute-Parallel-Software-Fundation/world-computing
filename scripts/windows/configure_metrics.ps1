param([switch]$Apply, [switch]$BetaOnly)
$ErrorActionPreference = 'Stop'
$root = Split-Path (Split-Path $PSScriptRoot)
$dir = Join-Path $env:LOCALAPPDATA 'OCN\cloud-monitor'
$file = Join-Path $dir 'registry.json'
if (!(Test-Path $file)) {
    $hash = & "$root\.venv\Scripts\python.exe" "$PSScriptRoot\cloud_agent.py" invite
    if ($hash -notmatch '^[a-f0-9]{64}$') { throw 'Sonde non initialisée' }
    @{agents=@(@{digest=$hash;owner=[guid]::NewGuid().ToString('N')})} |
        ConvertTo-Json -Depth 4 | Set-Content $file -Encoding ascii
}
$registry = Get-Content $file -Raw | ConvertFrom-Json
if ($registry.agents.Count -gt 100) { throw '100 sondes maximum' }
foreach ($agent in $registry.agents) {
    if ($agent.digest -cnotmatch '^[a-f0-9]{64}$' -or $agent.owner -cnotmatch '^[a-f0-9]{32}$' -or
        ($agent.country -and $agent.country -cnotmatch '^[A-Z]{2}$')) { throw 'Invitation invalide' }
}
$settings = az staticwebapp appsettings list --subscription subcr-sbx -g rg-ai-sbx-chn-001 -n swa-ocn-vitrine -o json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$settings) { throw 'Paramètres Azure indisponibles' }
if ($settings.properties.psobject.Properties.Name | Where-Object {$_ -and $_ -notin 'OCN_AGENTS','OCN_TABLE_SAS','OCN_BETA_SAS'}) {
    throw 'Autres paramètres présents : fusion manuelle requise.'
}
$expiry = [datetime]::UtcNow.AddDays(90).ToString('yyyy-MM-ddTHH:mmZ')
if ($BetaOnly) {
    $sas = $settings.properties.OCN_TABLE_SAS
    if (!$sas -or !$settings.properties.OCN_AGENTS) { throw 'Registre Azure absent' }
    $registry.agents = @(ConvertFrom-Json -InputObject $settings.properties.OCN_AGENTS)
} else {
    $sas = az storage table generate-sas --account-name stocnmetricschn001 -n readings --permissions rau --https-only --expiry $expiry --subscription subcr-sbx --only-show-errors -o tsv
    if ($LASTEXITCODE -ne 0 -or !$sas) { throw 'SAS indisponible' }
}
$beta = az storage table generate-sas --account-name stocnmetricschn001 -n ocnbeta --permissions rau --https-only --expiry $expiry --subscription subcr-sbx --only-show-errors -o tsv
if ($LASTEXITCODE -ne 0 -or !$beta) { throw 'SAS de diagnostic indisponible' }
$temp = Join-Path $dir ([guid]::NewGuid().ToString('N')+'.json')
try {
@{agents=$registry.agents;sas=$sas;beta=$beta} | ConvertTo-Json -Depth 5 | Set-Content $temp -Encoding ascii
$common = @('--subscription','subcr-sbx','-g','rg-ai-sbx-chn-001','--template-file',"$root\infra\telemetry-settings.bicep",'--parameters',"registry=@$temp",'--only-show-errors')
az deployment group what-if @common --result-format ResourceIdOnly --exclude-change-types Ignore
if ($LASTEXITCODE -ne 0) { throw 'Validation Azure refusée' }
if ($Apply) {
    az deployment group create @common -n ocn-metrics-settings --query properties.provisioningState -o tsv
    if ($LASTEXITCODE -ne 0) { throw 'Configuration Azure refusée' }
    Write-Output "Renouveler avant $expiry"
}
} finally {
    Remove-Item -LiteralPath $temp -Force
}
