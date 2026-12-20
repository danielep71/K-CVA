<#
.SYNOPSIS
    Exports the VBA of a K-CVA workbook and reports how it differs from the
    checked-out commit; on request, writes the changed components back into
    the source tree.

.DESCRIPTION
    Runs on a Windows host with desktop Excel, Git and Python 3.12 or later:

    1. Refuses, with exit code 2, when the workbook is missing, is not an
       .xlsm, is open in Excel (its unsaved changes would not be exported;
       a read-only file is accepted, since nothing is written to it),
       is not a workbook of the "prototype" configuration of
       tools\vba-projects.json (tools\vba_sync.py identify: every sheet of the
       template and a VBA project), or when the output folder exists and is
       not empty.
    2. Opens the workbook read-only in a new Excel instance that runs no
       macro and no event, exports every component (standard, class and
       document modules, forms) and writes export-manifest.json, then closes
       it. The workbook's SHA-256 must be the same before and after.
    3. Runs tools\vba_sync.py drift: the source commit and whether the
       checkout is clean, the workbook's identity (name, SHA-256, code name)
       bound to the export, then the components added in the workbook,
       removed from it and changed, and RESULT=MATCH, DRIFT or WRITTEN. The
       report is saved as drift.txt in the output folder.

    With -WriteSource, each changed component of the configuration is
    written into the working tree, in CRLF and ASCII; a document module keeps
    its source header. It refuses, writing nothing, when one of those files
    has local changes. Components that differ only in letter case, components
    that the configuration does not list and components missing from the
    workbook are reported, never written or deleted.

    Exit code: 0 for MATCH or WRITTEN; 1 for DRIFT, or when the export
    failed; 2 when refused.

.PARAMETER WorkbookPath
    The workbook to export, for example build\K-CVA_Prototype-<sha7>.xlsm.

.PARAMETER OutDir
    The export folder, new or empty. Default:
    test-results\vba-export-<workbook stem>-<timestamp>\ (ignored by Git).

.PARAMETER WriteSource
    Writes the changed components of the configuration into the working tree.

.EXAMPLE
    tools\Export-KCVA-VBA.cmd -WorkbookPath build\K-CVA_Prototype-1a2b3c4.xlsm
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$WorkbookPath,
    [string]$OutDir = '',
    [switch]$WriteSource
)

$ErrorActionPreference = 'Stop'
$startDirectory = (Get-Location).Path
$repoRoot = Split-Path -Parent $PSScriptRoot
Import-Module (Join-Path $PSScriptRoot 'KCVA-Vba.psm1') -Force -DisableNameChecking

function Stop-Refused([string]$Message) {
    Write-Host "REFUSED: $Message"
    exit 2
}

foreach ($tool in 'git', 'python') {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { Stop-Refused "$tool was not found on PATH." }
}
$workbook = [System.IO.Path]::GetFullPath([System.IO.Path]::Combine($startDirectory, $WorkbookPath))
if (-not (Test-Path -LiteralPath $workbook -PathType Leaf)) { Stop-Refused "$workbook does not exist." }
if ([System.IO.Path]::GetExtension($workbook) -ne '.xlsm') { Stop-Refused "$workbook is not an .xlsm workbook." }
if (Test-FileInUse $workbook ([System.IO.FileAccess]::Read)) {
    Stop-Refused "$workbook is open in Excel or another program; save and close it first, since unsaved changes would not be exported."
}
$identity = Invoke-VbaSyncTool $repoRoot @('identify', '--workbook', $workbook)
if ($identity.Code -ne 0) { Stop-Refused ($identity.Lines -join ' ') }

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
if (-not $OutDir) {
    $OutDir = Join-Path $repoRoot ("test-results\vba-export-" + [System.IO.Path]::GetFileNameWithoutExtension($workbook) + "-$stamp")
}
$folder = [System.IO.Path]::GetFullPath([System.IO.Path]::Combine($startDirectory, $OutDir))
if ((Test-Path -LiteralPath $folder) -and @(Get-ChildItem -LiteralPath $folder -Force).Count -gt 0) {
    Stop-Refused "$folder exists and is not empty."
}
New-Item -ItemType Directory -Force -Path $folder | Out-Null

Write-Host "Workbook: $workbook"
Write-Host "Export:   $folder"
$before = Get-FileSha256 $workbook
$excel = $null
$book = $null
$failure = ''
try {
    $excel = Start-IsolatedExcel
    # UpdateLinks 0, ReadOnly: the workbook is never changed
    $book = $excel.Workbooks.Open($workbook, 0, $true)
    $count = Export-VbaProject $book $folder $workbook $before
    Write-Host "Exported $count components."
} catch {
    $failure = $_.Exception.Message
} finally {
    Stop-IsolatedExcel $excel $book
}
if ($failure) {
    Write-Host "FAILED: $failure"
    exit 1
}
if ((Get-FileSha256 $workbook) -ne $before) {
    Write-Host 'FAILED: the workbook changed while it was exported; export it again.'
    exit 1
}

$arguments = @('drift', '--export', $folder, '--workbook', $workbook)
if ($WriteSource) { $arguments += '--write-source' }
$drift = Invoke-VbaSyncTool $repoRoot $arguments
[System.IO.File]::WriteAllLines((Join-Path $folder 'drift.txt'), [string[]]$drift.Lines,
                                (New-Object System.Text.UTF8Encoding($false)))
Write-Host ''
$drift.Lines | ForEach-Object { Write-Host $_ }
Write-Host ''
Write-Host "Report: $(Join-Path $folder 'drift.txt')"
exit $drift.Code
