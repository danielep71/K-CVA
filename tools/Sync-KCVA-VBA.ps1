<#
.SYNOPSIS
    Synchronises the VBA of a K-CVA workbook with the source of a clean
    checkout, and records what changed.

.DESCRIPTION
    Runs on a Windows host with desktop Excel, Git and Python 3.12 or later,
    for the "prototype" configuration of tools\vba-projects.json:

    1. Refuses, with exit code 2 and without changing anything, when Git or
       Python is missing, the checkout has local changes to tracked files,
       the workbook is missing or not an .xlsm, lies inside the checkout but
       outside build\ and test-results\, is read-only, is open in Excel or
       another program (it may hold unsaved changes), or is not a workbook of
       the configuration (tools\vba_sync.py identify: every sheet of the
       template and a VBA project).
    2. Copies the workbook to <stem>.pre-vba-sync.<timestamp>.xlsm beside it.
    3. Opens it in a new Excel instance that runs no macro and no event, and
       refuses when Excel opens it read-only. Exports every component and
       plans the synchronisation with tools\vba_sync.py plan: each module of
       the configuration is imported (missing), replaced (different) or left
       unchanged; ThisWorkbook.cls replaces the code of the workbook's own
       document module, whatever its code name; a component that the
       configuration does not list is kept untouched, and is removed only
       with -RemoveUnlisted (never a document module). A component whose
       type differs from its source is refused.
    4. When nothing differs, closes the workbook without saving: the file is
       not written and its SHA-256 is unchanged.
    5. Otherwise applies the plan, checks that no sheet was added, removed
       or renamed, compiles with Debug > Compile VBAProject, exports again
       and verifies with tools\vba_sync.py verify that every component of the
       configuration equals its source, that kept components are unchanged
       and that nothing else appeared, then saves.

    The record <stem>.vba-sync-<timestamp>.txt, beside the workbook, holds
    the source commit, the workbook's identity (path, code name, SHA-256
    before and after), the components added, changed, removed, kept and
    unchanged, one result per step and the outcome.

    On a failure the workbook is closed without saving. If its SHA-256 then
    differs from the one before the run, it is restored from the copy. The
    copy is kept after a failure and removed otherwise; the exports and the
    plan of a failed run are kept in a folder that the record names.

    Exit code: 0 when the workbook is synchronised or already was; 1 when a
    step failed (the workbook is as before); 2 when refused.

.PARAMETER WorkbookPath
    The workbook to synchronise, for example build\K-CVA_Prototype-<sha7>.xlsm.

.PARAMETER RemoveUnlisted
    Also removes the standard, class and form modules that the configuration
    does not list. Without it they are kept and reported.

.PARAMETER SimulateFailure
    Makes one step fail once its work is done, to show the recovery: open,
    export, plan, apply, compile, verify or save. A failure after save
    restores the workbook from its copy. The step is reached only when the
    plan has changes. The record marks the run as simulated.

.EXAMPLE
    tools\Sync-KCVA-VBA.cmd -WorkbookPath build\K-CVA_Prototype-1a2b3c4.xlsm
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$WorkbookPath,
    [switch]$RemoveUnlisted,
    [ValidateSet('none', 'open', 'export', 'plan', 'apply', 'compile', 'verify', 'save')]
    [string]$SimulateFailure = 'none'
)

$ErrorActionPreference = 'Stop'
$startDirectory = (Get-Location).Path
$repoRoot = Split-Path -Parent $PSScriptRoot
$configurationName = 'prototype'
Import-Module (Join-Path $PSScriptRoot 'KCVA-Vba.psm1') -Force -DisableNameChecking

function Stop-Refused([string]$Message) {
    Write-Host "REFUSED: $Message"
    exit 2
}

# --- Preconditions: refuse before anything is created ---------------------------

foreach ($tool in 'git', 'python') {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { Stop-Refused "$tool was not found on PATH." }
}
$status = @(& git -C $repoRoot status --porcelain --untracked-files=no)
if ($LASTEXITCODE -ne 0) { Stop-Refused "$repoRoot is not a Git checkout." }
if ($status.Count -gt 0) {
    Stop-Refused ("The checkout has local changes; commit, stash or discard them first:`n" + ($status -join "`n"))
}
$commit = (@(& git -C $repoRoot rev-parse HEAD))[0].Trim()

$workbook = [System.IO.Path]::GetFullPath([System.IO.Path]::Combine($startDirectory, $WorkbookPath))
if (-not (Test-Path -LiteralPath $workbook -PathType Leaf)) { Stop-Refused "$workbook does not exist." }
if ([System.IO.Path]::GetExtension($workbook) -ne '.xlsm') { Stop-Refused "$workbook is not an .xlsm workbook." }
if (Test-Inside $workbook $repoRoot) {
    $allowed = (Test-Inside $workbook (Join-Path $repoRoot 'build')) -or (Test-Inside $workbook (Join-Path $repoRoot 'test-results'))
    if (-not $allowed) { Stop-Refused "Inside the checkout, synchronise only workbooks under build\ or test-results\: $workbook" }
}
if ((Get-Item -LiteralPath $workbook).IsReadOnly) { Stop-Refused "$workbook is read-only; clear its read-only attribute first." }
if (Test-FileInUse $workbook) {
    Stop-Refused "$workbook is open in Excel or another program and may hold unsaved changes; save and close it first."
}
$identity = Invoke-VbaSyncTool $repoRoot @('--configuration', $configurationName, 'identify', '--workbook', $workbook)
if ($identity.Code -ne 0) { Stop-Refused ($identity.Lines -join ' ') }

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$folder = Split-Path -Parent $workbook
$stem = [System.IO.Path]::GetFileNameWithoutExtension($workbook)
$backup = Join-Path $folder "$stem.pre-vba-sync.$stamp.xlsm"
$record = Join-Path $folder "$stem.vba-sync-$stamp.txt"
$work = Join-Path ([System.IO.Path]::GetTempPath()) "kcva-vba-sync-$stem-$stamp"
if ((Test-Path -LiteralPath $backup) -or (Test-Path -LiteralPath $record) -or (Test-Path -LiteralPath $work)) {
    Stop-Refused 'A synchronisation of this workbook started this second; run it again.'
}
$exportBefore = Join-Path $work 'before'
$exportAfter = Join-Path $work 'after'
$planFile = Join-Path $work 'plan.json'
New-Item -ItemType Directory -Force -Path $exportBefore, $exportAfter | Out-Null

$before = Get-FileSha256 $workbook
Copy-Item -LiteralPath $workbook -Destination $backup
if ((Get-FileSha256 $backup) -ne $before) { Stop-Refused "The copy $backup differs from the workbook." }

# --- The record ------------------------------------------------------------------

$lines = New-Object System.Collections.Generic.List[string]
$lines.Add('schema=k-cva-vba-sync/1')
$lines.Add("synced_at=$(Get-Date -Format 'yyyy-MM-ddTHH:mm:sszzz')")
$lines.Add("source_commit=$commit")
$lines.Add('source_clean=yes')
$lines.Add("configuration=$configurationName")
$lines.Add("workbook=$workbook")
$lines.Add("workbook_sha256_before=$before")
$lines.Add("remove_unlisted=$(if ($RemoveUnlisted) { 'yes' } else { 'no' })")
$lines.Add("simulated_failure=$SimulateFailure")
foreach ($line in $identity.Lines) { $lines.Add("identity: $line") }

$steps = @('open', 'export', 'plan', 'apply', 'compile', 'verify', 'save')
$results = [ordered]@{}
$current = ''
$failure = ''
$refusal = ''
$noChange = $false
$excel = $null
$book = $null
$components = $null
$vbe = $null
$bars = $null
$control = $null

function Start-Step([string]$Name) {
    $script:current = $Name
    Write-Host "== $Name"
}

function Complete-Step {
    if ($SimulateFailure -eq $script:current) { throw "Simulated failure of step $($script:current) (-SimulateFailure)." }
    $results[$script:current] = 'PASS'
    $script:current = ''
}

function Get-Component([string]$Name) {
    return ,(Invoke-ComMethod $script:components 'Item' @($Name))
}

Write-Host "Source:   $commit"
Write-Host "Workbook: $workbook"
try {
    Start-Step 'open'
    $excel = Start-IsolatedExcel
    # UpdateLinks 0, not read-only
    $book = $excel.Workbooks.Open($workbook, 0, $false)
    if ($book.ReadOnly) {
        $refusal = 'Excel opened the workbook read-only; close every other Excel instance that uses it.'
        throw $refusal
    }
    $components = Get-VbComponents $book
    $sheetsBefore = Get-SheetSnapshot $book
    Complete-Step

    Start-Step 'export'
    [void](Export-VbaProject $book $exportBefore $workbook $before)
    Complete-Step

    Start-Step 'plan'
    $arguments = @('--configuration', $configurationName, 'plan', '--export', $exportBefore, '--out', $planFile)
    if ($RemoveUnlisted) { $arguments += '--remove-unlisted' }
    $planned = Invoke-VbaSyncTool $repoRoot $arguments
    if ($planned.Code -eq 2) { $refusal = ($planned.Lines -join ' ') -replace '^REFUSED: ', ''; throw $refusal }
    if ($planned.Code -ne 0) { throw ('tools\vba_sync.py plan failed: ' + ($planned.Lines -join ' ')) }
    foreach ($line in $planned.Lines) { $lines.Add($line); Write-Host "   $line" }
    $plan = Get-Content -LiteralPath $planFile -Raw | ConvertFrom-Json
    $lines.Add("code_name=$($plan.code_name)")
    Complete-Step

    if ([int]$plan.changes -eq 0) {
        $noChange = $true
        Write-Host 'Nothing differs: the workbook is closed without saving.'
    } else {
        Start-Step 'apply'
        $actions = @($plan.actions)
        # Removals first, so that a replaced module is imported under its own name
        foreach ($action in $actions) {
            if ($action.action -eq 'remove' -or ($action.action -eq 'replace' -and $action.kind -eq 'module')) {
                Write-Host "   remove $($action.name)"
                [void](Invoke-ComMethod $components 'Remove' @((Get-Component ([string]$action.name))))
            }
        }
        foreach ($action in $actions) {
            if ($action.kind -eq 'module' -and $action.action -in @('import', 'replace')) {
                Write-Host "   import $($action.source)"
                $path = [string][System.IO.Path]::GetFullPath((Join-Path $repoRoot ([string]$action.source)))
                $imported = Invoke-ComMethod $components 'Import' @($path)
                $importedName = [string](Get-ComProperty $imported 'Name')
                if ($importedName -ne [string]$action.name) {
                    throw "$($action.source) was imported as $importedName, not $($action.name)."
                }
            } elseif ($action.kind -eq 'document' -and $action.action -eq 'replace') {
                Write-Host "   replace the code of $($action.name) with $($action.source)"
                $module = Get-ComProperty (Get-Component ([string]$action.name)) 'CodeModule'
                $existing = [int](Get-ComProperty $module 'CountOfLines')
                if ($existing -gt 0) { [void](Invoke-ComMethod $module 'DeleteLines' @(1, $existing)) }
                $code = Get-CodeBody ([System.IO.Path]::GetFullPath((Join-Path $repoRoot ([string]$action.source))))
                if ($code) { [void](Invoke-ComMethod $module 'AddFromString' @([string]$code)) }
            }
        }
        $sheetsAfter = Get-SheetSnapshot $book
        if (($sheetsBefore -join "`n") -cne ($sheetsAfter -join "`n")) { throw 'The sheets changed during the synchronisation.' }
        Complete-Step

        Start-Step 'compile'
        $vbe = Get-ComProperty $excel 'VBE'
        try { Set-ComProperty (Get-ComProperty $vbe 'MainWindow') 'Visible' $true } catch { }
        # 578 is Debug > Compile VBAProject; 1 = msoControlButton
        $bars = Get-ComProperty $vbe 'CommandBars'
        $control = Invoke-ComMethod $bars 'FindControl' @(1, 578)
        if ($null -eq $control) { throw 'Debug > Compile VBAProject was not found in the VBA editor.' }
        if ([bool](Get-ComProperty $control 'Enabled')) { [void](Invoke-ComMethod $control 'Execute') }
        # Excel disables the command after a compile without error
        if ([bool](Get-ComProperty $control 'Enabled')) { throw 'Debug > Compile VBAProject reported a compile error.' }
        try { Set-ComProperty (Get-ComProperty $vbe 'MainWindow') 'Visible' $false } catch { }
        Complete-Step

        Start-Step 'verify'
        [void](Export-VbaProject $book $exportAfter $workbook $before)
        $verified = Invoke-VbaSyncTool $repoRoot @('--configuration', $configurationName, 'verify',
                                                   '--before', $exportBefore, '--after', $exportAfter, '--plan', $planFile)
        if ($verified.Code -ne 0) { throw ('The synchronised workbook does not hold what the plan says: ' + ($verified.Lines -join '; ')) }
        Complete-Step

        Start-Step 'save'
        $book.Save()
        Complete-Step
    }
} catch {
    $failure = $_.Exception.Message
    if ($refusal) { Write-Host "REFUSED: $refusal" } else { Write-Host "FAILED at $current`: $failure" }
} finally {
    foreach ($object in $control, $bars, $vbe, $components) { Release-Com $object }
    # Closing without saving discards whatever a failed run changed
    Stop-IsolatedExcel $excel $book
}

# --- Outcome ---------------------------------------------------------------------

$after = Get-FileSha256 $workbook
$state = if ($after -eq $before) { 'unchanged' } else { 'synchronised' }
if ($failure -and $after -ne $before) {
    try {
        Copy-Item -LiteralPath $backup -Destination $workbook -Force
        $after = Get-FileSha256 $workbook
        $state = if ($after -eq $before) { 'restored from the copy' } else { 'NOT restored: its SHA-256 differs from before' }
    } catch {
        $state = "NOT restored: $($_.Exception.Message)"
    }
}
if ($failure -and -not $refusal) {
    $results[$current] = 'FAIL'
    $backupState = "kept: $backup"
    $workState = "kept: $work"
} else {
    Remove-Item -LiteralPath $backup -Force
    $backupState = 'removed'
    Remove-Item -LiteralPath $work -Recurse -Force
    $workState = 'removed'
}
foreach ($step in $steps) {
    $result = if ($results.Contains($step)) { $results[$step] } elseif ($noChange) { 'NOT_NEEDED' } else { 'NOT_RUN' }
    $lines.Add("step=$step; result=$result")
}
if ($failure) {
    $lines.Add("failed_step=$current")
    $lines.Add("failure=$($failure -replace '[\r\n]+', ' ')")
}
$lines.Add("workbook_sha256_after=$after")
$lines.Add("workbook_state=$state")
$lines.Add("backup=$backupState")
$lines.Add("exports=$workState")
$outcome = if ($refusal) { 'REFUSED' } elseif ($failure) { 'FAIL' } elseif ($noChange) { 'NO_CHANGE' } else { 'SYNCHRONISED' }
$lines.Add("outcome=$outcome")
[System.IO.File]::WriteAllLines($record, $lines, (New-Object System.Text.UTF8Encoding($false)))

Write-Host ''
$lines | ForEach-Object { Write-Host $_ }
Write-Host ''
Write-Host "Record: $record"
if ($refusal) { exit 2 }
if ($failure) { exit 1 }
exit 0
