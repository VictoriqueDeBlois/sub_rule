param(
    [ValidateSet('Backend', 'Subscription', 'Key', 'Admin')]
    [string]$Mode = 'Backend',
    [string]$Server,
    [string]$Router,
    [switch]$CheckOnly
)
$ErrorActionPreference = 'Stop'
$settings = Join-Path $PSScriptRoot 'copy.local.json'
if (Test-Path -LiteralPath $settings) {
    $config = Get-Content -LiteralPath $settings -Raw | ConvertFrom-Json
    if (!$Server) { $Server = $config.server }
    if (!$Router) { $Router = $config.router }
}
if (!$Server) { $Server = 'graywolf.top' }
$value = $null
$suffix = ''
if ($Mode -eq 'Subscription') {
    if (!$Router) { throw 'Set -Router or configure router in copy.local.json.' }
    $source = ssh -o BatchMode=yes -- $Router "uci -q get 'openclash.@config_subscribe[0].address'"
    if ($LASTEXITCODE -ne 0 -or $source -isnot [string]) {
        throw 'Cannot read OpenClash subscription 0.'
    }
    if ($source -cmatch '^https://s\.graywolf\.top/[A-Za-z0-9_-]{22}$') {
        $value = $source
    } elseif ($source -cmatch '^https://sub\.graywolf\.top/(?:private/[a-f0-9]{64}/)?sub\?([^\s#]+)$') {
        $suffix = '/sub?' + $Matches[1]
    } else {
        throw 'Expected a Graywolf subscription in OpenClash subscription 0.'
    }
}
if (!$value) {
    $secretFile = if ($Mode -eq 'Admin') { 'short-admin' } else { 'key' }
    $key = ssh -o BatchMode=yes -- $Server "sudo -n cat /etc/private-sub/$secretFile"
    if ($LASTEXITCODE -ne 0 -or $key -isnot [string] -or $key -cnotmatch '^[0-9a-f]{64}$') {
        throw 'Cannot retrieve private subscription key.'
    }
    $value = if ($Mode -in 'Key', 'Admin') { $key } else { "https://sub.graywolf.top/private/$key$suffix" }
}
if ($CheckOnly) {
    Write-Output "$Mode ready. Clipboard unchanged."
} else {
    Set-Clipboard -Value $value
    Write-Output "$Mode copied. Keep the clipboard private."
}
