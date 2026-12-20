<#
.SYNOPSIS
    Generates winget 1.6 multi-file manifests for a published PocketMic Windows installer.

.EXAMPLE
    .\pc\installer\generate_winget.ps1 -Version 1.1.0 -InstallerPath .\release\PocketMicReceiver-v1.1.0-windows-setup.exe
#>
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^\d+\.\d+\.\d+$')]
    [string]$Version,

    [Parameter(Mandatory = $true)]
    [string]$InstallerPath,

    [string]$OutDir = ""
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path $InstallerPath)) {
    throw "Installer file not found: $InstallerPath"
}

$sha256 = (Get-FileHash -Path $InstallerPath -Algorithm SHA256).Hash.ToUpperInvariant()
$tag = "v$Version"
$url = "https://github.com/CosmicElectron/PocketMic/releases/download/$tag/PocketMicReceiver-$tag-windows-setup.exe"
$pkgId = "CosmicElectron.PocketMic"

if (-not $OutDir) {
    $OutDir = Join-Path $PSScriptRoot "winget\manifests\c\CosmicElectron\PocketMic\$Version"
}
New-Item -ItemType Directory -Force $OutDir | Out-Null
$utf8 = New-Object System.Text.UTF8Encoding($false)

$versionYaml = @"
# yaml-language-server: `$schema=https://aka.ms/winget-manifest.version.1.6.0.schema.json

PackageIdentifier: $pkgId
PackageVersion: $Version
DefaultLocale: en-US
ManifestType: version
ManifestVersion: 1.6.0
"@

$installerYaml = @"
# yaml-language-server: `$schema=https://aka.ms/winget-manifest.installer.1.6.0.schema.json

PackageIdentifier: $pkgId
PackageVersion: $Version
InstallerType: inno
Scope: user
UpgradeBehavior: install
Installers:
  - Architecture: x64
    InstallerUrl: $url
    InstallerSha256: $sha256
ManifestType: installer
ManifestVersion: 1.6.0
"@

$localeYaml = @"
# yaml-language-server: `$schema=https://aka.ms/winget-manifest.defaultLocale.1.6.0.schema.json

PackageIdentifier: $pkgId
PackageVersion: $Version
PackageLocale: en-US
Publisher: CosmicElectron
PublisherUrl: https://github.com/CosmicElectron
PublisherSupportUrl: https://github.com/CosmicElectron/PocketMic/discussions
PackageName: PocketMic Receiver
PackageUrl: https://github.com/CosmicElectron/PocketMic
License: MIT
LicenseUrl: https://github.com/CosmicElectron/PocketMic/blob/main/LICENSE
ShortDescription: Use your Android phone as a wireless or USB microphone for your PC.
Description: >-
  PocketMic Receiver streams audio from your Android phone's microphone over Wi-Fi or USB into a
  virtual audio cable (such as VB-Audio Virtual Cable), with automatic discovery, adaptive jitter
  buffering, clock-drift tracking, and optional WebRTC noise suppression.
Tags:
  - microphone
  - audio
  - android
  - wifi
  - usb
  - virtual-microphone
ReleaseNotesUrl: https://github.com/CosmicElectron/PocketMic/releases/tag/$tag
ManifestType: defaultLocale
ManifestVersion: 1.6.0
"@

[IO.File]::WriteAllText((Join-Path $OutDir "$pkgId.yaml"), $versionYaml, $utf8)
[IO.File]::WriteAllText((Join-Path $OutDir "$pkgId.installer.yaml"), $installerYaml, $utf8)
[IO.File]::WriteAllText((Join-Path $OutDir "$pkgId.locale.en-US.yaml"), $localeYaml, $utf8)

Write-Host "Generated winget manifests in $OutDir" -ForegroundColor Green
Write-Host "Installer SHA-256: $sha256"
