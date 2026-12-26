param([switch]$Wait,[string]$Incoming)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot
$python=Join-Path $root '.venv/Scripts/python.exe'
if (!$Incoming) {
    $Incoming=Join-Path $env:USERPROFILE 'Downloads'
    $folders='HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders'
    $configured=Get-ItemPropertyValue -LiteralPath $folders -Name '{374DE290-123F-4565-9164-39C4925E467B}' -ErrorAction SilentlyContinue
    if ($configured) { $Incoming=[Environment]::ExpandEnvironmentVariables($configured) }
}
$Incoming=(Resolve-Path -LiteralPath $Incoming -ErrorAction Stop).Path
$zip=Join-Path $incoming 'Archie_Curated_adapter.zip'
$gguf=Join-Path $incoming 'adapter-archie-curated.gguf'
while($Wait -and (!(Test-Path -LiteralPath $zip -PathType Leaf) -or !(Test-Path -LiteralPath $gguf -PathType Leaf))){
    Write-Host 'Waiting for both Kaggle outputs in Downloads...'
    Start-Sleep -Seconds 15
}
foreach($file in @($zip,$gguf)){if(!(Test-Path -LiteralPath $file -PathType Leaf)){throw "Waiting for Kaggle output: $file"}}
& $python -B (Join-Path $root 'research/integrate_curated.py') $incoming
if($LASTEXITCODE){throw 'Curated validation failed. Existing models were not modified.'}
