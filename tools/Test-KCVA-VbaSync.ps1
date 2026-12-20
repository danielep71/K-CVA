<#
.SYNOPSIS
    Runs the acceptance scenarios of the VBA export and synchronisation
    (#182) in Excel, and writes their evidence.

.DESCRIPTION
    Runs on a Windows host with desktop Excel, Git and Python 3.12 or later,
    from a clean checkout. Every workbook, record and log goes to
    test-results\vba-sync-<sha7>-<timestamp>\ (ignored by Git):

     1. build: tools\Build-CVA.ps1 builds K-CVA.xlsm there.
     2. round-trip: tools\Export-KCVA-VBA.ps1 finds no drift (RESULT=MATCH).
     3. no-op: tools\Sync-KCVA-VBA.ps1 changes nothing (NO_CHANGE) and the
        workbook's SHA-256 is unchanged.
     4. drift: a line added to M_Main and a module M_User added in Excel are
        reported as changed=M_Main and added=M_User.
     5. recovery: a synchronisation failing after its compile step, and one
        failing after its save, leave the workbook as it was (SHA-256), the
        second by restoring it from its copy.
     6. sync: the synchronisation replaces M_Main and keeps M_User; a second
        one changes nothing.
     7. remove-unlisted: -RemoveUnlisted removes M_User and the export then
        matches the commit.
     8. calculations: the synchronised workbook holds, cell for cell
        (formulas and values), the sheets of the workbook as built, whose
        prototype checks Build-CVA.ps1 ran in step 1, and step 7 showed that
        its VBA equals the commit's. The prototype's macros are not run again:
        Excel's macro settings may disable macros in a workbook opened from
        disk, and these scripts change no security setting.
     9. wrong-workbook: a workbook without the template's sheets is refused
        by both scripts, and nothing is written.
    10. open-workbook: a workbook open in another Excel instance is refused.
    11. read-only: a copy with the read-only attribute is exported
        (RESULT=MATCH) and refused by the synchronisation, unchanged.
    12. write-source: a change made in Excel is written back into
        src\workbook\M_Main.bas with -WriteSource; local changes to that file
        are refused. The file is restored from the commit afterwards.

    summary.txt lists one PASS or FAIL per check. Exit code: 0 when every
    check passed, 1 otherwise, 2 when refused before starting.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot
Import-Module (Join-Path $PSScriptRoot 'KCVA-Vba.psm1') -Force -DisableNameChecking

foreach ($tool in 'git', 'python') {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { Write-Host "REFUSED: $tool was not found on PATH."; exit 2 }
}
$status = @(& git status --porcelain --untracked-files=no)
if ($status.Count -gt 0) { Write-Host "REFUSED: the checkout has local changes:`n$($status -join "`n")"; exit 2 }
$commit = (@(& git rev-parse HEAD))[0].Trim()
$folder = Join-Path $repoRoot ("test-results\vba-sync-$($commit.Substring(0, 7))-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Force -Path $folder | Out-Null
$book = Join-Path $folder 'K-CVA.xlsm'
$other = Join-Path $folder 'Other.xlsm'
$builtCopy = Join-Path $folder 'K-CVA-as-built.xlsm'
$userModule = "Public Sub UserMacro()`r`n    Debug.Print ""kept""`r`nEnd Sub"
$driftLine = "' Added in Excel by the #182 acceptance run"
$checks = New-Object System.Collections.Generic.List[string]
$script:run = 0

function Add-Check([string]$Name, [bool]$Passed, [string]$Detail) {
    $result = if ($Passed) { 'PASS' } else { 'FAIL' }
    $checks.Add("check=$Name; result=$result; detail=$Detail")
    Write-Host "[$result] $Name - $Detail"
}

function Invoke-Tool([string]$Script, [string[]]$Arguments) {
    # Runs a script of tools\ in its own PowerShell; returns its exit code and output
    $ErrorActionPreference = 'Continue'
    $script:run++
    $log = Join-Path $folder ('{0:d2}-{1}.log' -f $script:run, [System.IO.Path]::GetFileNameWithoutExtension($Script))
    $output = @(& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot $Script) @Arguments 2>&1 |
                ForEach-Object { [string]$_ })
    $code = $LASTEXITCODE
    [System.IO.File]::WriteAllLines($log, [string[]]($output + "exit_code=$code"), (New-Object System.Text.UTF8Encoding($false)))
    return [pscustomobject]@{ Code = $code; Text = ($output -join "`n"); Log = $log }
}

function Edit-Workbook([string]$Path, [scriptblock]$Change) {
    # Changes the VBA of a workbook in Excel and saves it, as a user would
    $excel = $null
    $workbook = $null
    try {
        $excel = Start-IsolatedExcel
        $workbook = $excel.Workbooks.Open($Path, 0, $false)
        & $Change (Get-VbComponents $workbook)
        $workbook.Save()
    } finally {
        Stop-IsolatedExcel $excel $workbook
    }
}

function Add-DriftLine($Components) {
    $module = Get-ComProperty (Invoke-ComMethod $Components 'Item' @('M_Main')) 'CodeModule'
    $count = [int](Get-ComProperty $module 'CountOfLines')
    [void](Invoke-ComMethod $module 'InsertLines' @(($count + 1), $driftLine))
}

function Test-Has([object]$Run, [string[]]$Texts) {
    foreach ($text in $Texts) { if (-not $Run.Text.Contains($text)) { return $false } }
    return $true
}

try {
    # 1. build
    $built = Invoke-Tool 'Build-CVA.ps1' @('-Destination', $book)
    Add-Check 'build' ($built.Code -eq 0) "Build-CVA.ps1 exit $($built.Code)"
    if ($built.Code -ne 0) { throw 'The build failed; see its log.' }
    Copy-Item -LiteralPath $book -Destination $builtCopy

    # 2. round-trip
    $export = Invoke-Tool 'Export-KCVA-VBA.ps1' @('-WorkbookPath', $book, '-OutDir', (Join-Path $folder 'export-built'))
    Add-Check 'round-trip' ($export.Code -eq 0 -and (Test-Has $export @('RESULT=MATCH', 'binding=VERIFIED', "source_commit=$commit"))) "the built workbook's export matches the commit (exit $($export.Code))"

    # 3. no-op
    $hash = Get-FileSha256 $book
    $sync = Invoke-Tool 'Sync-KCVA-VBA.ps1' @('-WorkbookPath', $book)
    Add-Check 'no-op' ($sync.Code -eq 0 -and (Test-Has $sync @('outcome=NO_CHANGE', 'changes=0')) -and (Get-FileSha256 $book) -eq $hash) "a synchronisation of the built workbook changes nothing (exit $($sync.Code); SHA-256 unchanged)"

    # 4. drift
    Edit-Workbook $book {
        param($components)
        Add-DriftLine $components
        $added = Invoke-ComMethod $components 'Add' @(1)
        Set-ComProperty $added 'Name' 'M_User'
        [void](Invoke-ComMethod (Get-ComProperty $added 'CodeModule') 'AddFromString' @($userModule))
    }
    $export = Invoke-Tool 'Export-KCVA-VBA.ps1' @('-WorkbookPath', $book, '-OutDir', (Join-Path $folder 'export-drift'))
    Add-Check 'drift' ($export.Code -eq 1 -and (Test-Has $export @('added=M_User', 'removed=-', 'changed=M_Main', 'RESULT=DRIFT'))) "the changes made in Excel are reported (exit $($export.Code))"

    # 5. recovery
    $hash = Get-FileSha256 $book
    $sync = Invoke-Tool 'Sync-KCVA-VBA.ps1' @('-WorkbookPath', $book, '-SimulateFailure', 'compile')
    Add-Check 'recovery-before-save' ($sync.Code -eq 1 -and (Test-Has $sync @('failed_step=compile', 'workbook_state=unchanged', 'backup=kept')) -and (Get-FileSha256 $book) -eq $hash) "a failure after compile leaves the workbook as it was (exit $($sync.Code))"
    $sync = Invoke-Tool 'Sync-KCVA-VBA.ps1' @('-WorkbookPath', $book, '-SimulateFailure', 'save')
    Add-Check 'recovery-after-save' ($sync.Code -eq 1 -and (Test-Has $sync @('failed_step=save', 'workbook_state=restored from the copy')) -and (Get-FileSha256 $book) -eq $hash) "a failure after save restores the workbook from its copy (exit $($sync.Code))"

    # 6. sync and idempotence
    $sync = Invoke-Tool 'Sync-KCVA-VBA.ps1' @('-WorkbookPath', $book)
    Add-Check 'sync' ($sync.Code -eq 0 -and (Test-Has $sync @('outcome=SYNCHRONISED', 'changed=M_Main', 'kept=M_User', 'step=verify; result=PASS')) -and (Get-FileSha256 $book) -ne $hash) "M_Main is replaced from the source and M_User is kept (exit $($sync.Code))"
    $hash = Get-FileSha256 $book
    $sync = Invoke-Tool 'Sync-KCVA-VBA.ps1' @('-WorkbookPath', $book)
    Add-Check 'idempotence' ($sync.Code -eq 0 -and (Test-Has $sync @('outcome=NO_CHANGE')) -and (Get-FileSha256 $book) -eq $hash) "a second synchronisation changes nothing (exit $($sync.Code); SHA-256 unchanged)"

    # 7. remove-unlisted
    $sync = Invoke-Tool 'Sync-KCVA-VBA.ps1' @('-WorkbookPath', $book, '-RemoveUnlisted')
    $export = Invoke-Tool 'Export-KCVA-VBA.ps1' @('-WorkbookPath', $book, '-OutDir', (Join-Path $folder 'export-synced'))
    Add-Check 'remove-unlisted' ($sync.Code -eq 0 -and (Test-Has $sync @('removed=M_User')) -and $export.Code -eq 0 -and (Test-Has $export @('RESULT=MATCH'))) "M_User is removed on request and the workbook matches the commit again (exits $($sync.Code), $($export.Code))"

    # 8. calculations
    $excel = $null
    $asBuilt = $null
    $synced = $null
    $detail = ''
    try {
        $excel = Start-IsolatedExcel
        $asBuilt = $excel.Workbooks.Open($builtCopy, 0, $true)
        $synced = $excel.Workbooks.Open($book, 0, $true)
        $differences = New-Object System.Collections.Generic.List[string]
        $names = @(foreach ($sheet in $asBuilt.Worksheets) { [string]$sheet.Name })
        $syncedNames = @(foreach ($sheet in $synced.Worksheets) { [string]$sheet.Name })
        if (($names -join '|') -cne ($syncedNames -join '|')) { $differences.Add("sheets: $($syncedNames -join ', ')") }
        $cells = 0
        foreach ($name in $names) {
            if ($syncedNames -cnotcontains $name) { continue }
            $left = $asBuilt.Worksheets.Item($name).UsedRange
            $right = $synced.Worksheets.Item($name).UsedRange
            if ([string]$left.Address($false, $false) -ne [string]$right.Address($false, $false)) {
                $differences.Add("$name used range $($left.Address($false, $false)), now $($right.Address($false, $false))")
                continue
            }
            foreach ($property in 'Formula', 'Value2') {
                # @() flattens a range's two-dimensional array, and wraps a single cell's value
                $before = @($left.$property)
                $after = @($right.$property)
                for ($index = 0; $index -lt $before.Count; $index++) {
                    if (-not [object]::Equals($before[$index], $after[$index])) {
                        $differences.Add("$name cell $($index + 1) of $($left.Address($false, $false)): $property differs")
                        break
                    }
                }
            }
            $cells += $left.Cells.Count
        }
        $passed = $differences.Count -eq 0
        $detail = if ($passed) { "$cells cells on $($names.Count) sheets equal those of the workbook as built (formulas and values)" } else { $differences -join '; ' }
    } catch {
        $passed = $false
        $detail = $_.Exception.Message
    } finally {
        if ($null -ne $synced) { try { $synced.Close($false) } catch { }; Release-Com $synced }
        Stop-IsolatedExcel $excel $asBuilt
    }
    Add-Check 'calculations' $passed $detail

    # 9. wrong-workbook
    $excel = $null
    $workbook = $null
    try {
        $excel = Start-IsolatedExcel
        $workbook = $excel.Workbooks.Add()
        $added = Invoke-ComMethod (Get-VbComponents $workbook) 'Add' @(1)
        Set-ComProperty $added 'Name' 'M_Other'
        $workbook.SaveAs($other, 52)
    } finally {
        Stop-IsolatedExcel $excel $workbook
    }
    $hash = Get-FileSha256 $other
    $sync = Invoke-Tool 'Sync-KCVA-VBA.ps1' @('-WorkbookPath', $other)
    $export = Invoke-Tool 'Export-KCVA-VBA.ps1' @('-WorkbookPath', $other, '-OutDir', (Join-Path $folder 'export-other'))
    $records = @(Get-ChildItem -LiteralPath $folder -Filter 'Other.*' | Where-Object { $_.Name -ne 'Other.xlsm' })
    Add-Check 'wrong-workbook' ($sync.Code -eq 2 -and $export.Code -eq 2 -and (Test-Has $sync @('lacks the sheets')) -and (Get-FileSha256 $other) -eq $hash -and $records.Count -eq 0) "a workbook without the template's sheets is refused (exits $($sync.Code), $($export.Code)); nothing written"

    # 10. open-workbook
    $excel = $null
    $workbook = $null
    try {
        $excel = Start-IsolatedExcel
        $workbook = $excel.Workbooks.Open($book, 0, $false)
        $sync = Invoke-Tool 'Sync-KCVA-VBA.ps1' @('-WorkbookPath', $book)
    } finally {
        Stop-IsolatedExcel $excel $workbook
    }
    Add-Check 'open-workbook' ($sync.Code -eq 2 -and (Test-Has $sync @('is open in Excel'))) "a workbook open in Excel is refused (exit $($sync.Code))"

    # 11. read-only
    $readOnly = Join-Path $folder 'ReadOnly.xlsm'
    Copy-Item -LiteralPath $book -Destination $readOnly
    (Get-Item -LiteralPath $readOnly).IsReadOnly = $true
    $hash = Get-FileSha256 $readOnly
    $export = Invoke-Tool 'Export-KCVA-VBA.ps1' @('-WorkbookPath', $readOnly, '-OutDir', (Join-Path $folder 'export-read-only'))
    $sync = Invoke-Tool 'Sync-KCVA-VBA.ps1' @('-WorkbookPath', $readOnly)
    $unchanged = (Get-FileSha256 $readOnly) -eq $hash
    (Get-Item -LiteralPath $readOnly).IsReadOnly = $false
    Add-Check 'read-only' ($export.Code -eq 0 -and (Test-Has $export @('RESULT=MATCH')) -and $sync.Code -eq 2 -and (Test-Has $sync @('is read-only')) -and $unchanged) "a read-only workbook is exported and refused by the synchronisation, unchanged (exits $($export.Code), $($sync.Code))"

    # 12. write-source
    $source = 'src/workbook/M_Main.bas'
    Edit-Workbook $book { param($components) Add-DriftLine $components }
    $export = Invoke-Tool 'Export-KCVA-VBA.ps1' @('-WorkbookPath', $book, '-OutDir', (Join-Path $folder 'export-write'), '-WriteSource')
    $diff = (@(& git diff -- $source) -join "`n")
    $changed = @(& git status --porcelain --untracked-files=no)
    $written = $export.Code -eq 0 -and (Test-Has $export @("written=$source", 'RESULT=WRITTEN')) -and
               $diff.Contains("+$driftLine") -and $changed.Count -eq 1
    & git checkout -- $source
    Add-Content -LiteralPath (Join-Path $repoRoot $source) -Value "' local edit"
    $export = Invoke-Tool 'Export-KCVA-VBA.ps1' @('-WorkbookPath', $book, '-OutDir', (Join-Path $folder 'export-local'), '-WriteSource')
    $kept = (Get-Content -LiteralPath (Join-Path $repoRoot $source) -Raw).Contains("' local edit")
    & git checkout -- $source
    Add-Check 'write-source' ($written -and $export.Code -eq 2 -and (Test-Has $export @('local changes')) -and $kept) "the change made in Excel is written to $source; local changes to it are refused (exit $($export.Code))"
} catch {
    Add-Check 'acceptance-run' $false $_.Exception.Message
} finally {
    & git checkout -- src tests
}

$failed = @($checks | Where-Object { $_.Contains('; result=FAIL;') })
$summary = @("schema=k-cva-vba-sync-acceptance/1", "source_commit=$commit", "folder=$folder") + $checks +
           @("outcome=$(if ($failed.Count -eq 0) { 'PASS' } else { 'FAIL' })")
[System.IO.File]::WriteAllLines((Join-Path $folder 'summary.txt'), [string[]]$summary, (New-Object System.Text.UTF8Encoding($false)))
Write-Host ''
$summary | ForEach-Object { Write-Host $_ }
if ($failed.Count -gt 0) { exit 1 }
exit 0
