<#
.SYNOPSIS
    Compares CORE_BACVA.Calculate at two commits in Excel: results, errors,
    timing, and the text comparison of identifiers (#223).

.DESCRIPTION
    Runs on a Windows host with desktop Excel and Git:

    1. Reads src\core\CORE_BACVA.bas at -Before and at -After, and
       tests\modules\TEST_BACVALookups.bas at -After: the same test module
       runs against both cores. Nothing is checked out; the working tree is
       not used.
    2. Writes them, with CRLF line ends, under
       test-results\bacva-lookups-<before7>-<after7>\ (ignored by Git).
    3. Starts Excel through COM and, for each side, adds a blank workbook,
       imports the two modules and runs
       TEST_BACVALookups.SaveLookupEvidence: the results of every case and
       the timing of the large case, Repetitions times.
    4. Runs TEST_BACVALookups.SaveTextCompareEvidence in the After workbook.
    5. Closes Excel without saving anything.
    6. Compares the two results files byte for byte and writes summary.txt:
       the verdict, the first differing line if any, the timing of both
       sides, the text-comparison differences, the Windows locale and the
       Excel build.

    Exit code: 0 when the results are identical and the text comparisons
    agree; 1 when the results differ; 2 when the results are identical but
    the text comparisons disagree on a pair; 3 when the run did not finish.

    Importing through COM needs "Trust access to the VBA project object
    model". As tools\Record-KCVA-ExcelRun.ps1 does, the script turns it on
    for the current user for this run only and restores the previous value
    at the end; it stops if a policy turns it off or Excel is already
    running. The macro security level is never changed.

.PARAMETER Before
    The commit whose core is the reference, for #223 the release tip before
    the change.

.PARAMETER After
    The commit with the changed core and TEST_BACVALookups. Default: HEAD.

.PARAMETER Repetitions
    Timed runs of the large case on each side. Default: 3.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\Compare-KCVA-BACVALookups.ps1 -Before 2cee222
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Before,
    [string]$After = 'HEAD',
    [ValidateRange(1, 100)][int]$Repetitions = 3
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

$userSecurity = 'HKCU:\Software\Microsoft\Office\16.0\Excel\Security'
$policySecurity = 'HKCU:\Software\Policies\Microsoft\Office\16.0\Excel\Security'
$corePath = 'src/core/CORE_BACVA.bas'
$testPath = 'tests/modules/TEST_BACVALookups.bas'

function Get-RegistryValue([string]$Path, [string]$Name) {
    $item = Get-ItemProperty -Path $Path -Name $Name -ErrorAction SilentlyContinue
    if ($null -eq $item) { return $null }
    return $item.$Name
}

function Release-Com($Object) {
    if ($null -ne $Object) {
        try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($Object) } catch { }
    }
}

function Resolve-Commit([string]$Revision) {
    $sha = (& git rev-parse --verify --quiet "$Revision^{commit}")
    if ($LASTEXITCODE -ne 0 -or -not $sha) { throw "Not a commit: $Revision" }
    return $sha.Trim()
}

function Save-Source([string]$Commit, [string]$Path, [string]$Target) {
    # git show prints the normalized LF text; VBA imports CRLF files
    $lines = @(& git show "${Commit}:$Path")
    if ($LASTEXITCODE -ne 0) { throw "$Path does not exist at $Commit" }
    $text = ($lines -join "`r`n") + "`r`n"
    [System.IO.File]::WriteAllText($Target, $text, [System.Text.Encoding]::ASCII)
}

function Get-Seconds([string]$Path) {
    $values = @(Get-Content -Path $Path | Where-Object { $_ -match '^run=\d+; seconds=(.+)$' } | ForEach-Object {
        [double]::Parse(($_ -replace '^run=\d+; seconds=', ''), [System.Globalization.CultureInfo]::InvariantCulture)
    })
    return ,$values
}

function Format-Seconds([double[]]$Values) {
    if ($Values.Count -eq 0) { return 'none' }
    $sorted = @($Values | Sort-Object)
    $median = $sorted[[int][math]::Floor(($sorted.Count - 1) / 2)]
    $invariant = [System.Globalization.CultureInfo]::InvariantCulture
    return ('min={0}; median={1}; runs={2}' -f $sorted[0].ToString('0.000', $invariant),
        $median.ToString('0.000', $invariant), (($Values | ForEach-Object { $_.ToString('0.000', $invariant) }) -join ','))
}

# --- Preconditions ------------------------------------------------------------

if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'git was not found on PATH' }
$beforeSha = Resolve-Commit $Before
$afterSha = Resolve-Commit $After
if (Get-Process -Name EXCEL -ErrorAction SilentlyContinue) {
    throw 'Excel is running. Save your work, close every Excel window, then run again.'
}
$policyAccess = Get-RegistryValue $policySecurity 'AccessVBOM'
if ($null -ne $policyAccess -and [int]$policyAccess -ne 1) {
    throw 'A policy turns off "Trust access to the VBA project object model"; this script cannot run here.'
}

$results = Join-Path $repoRoot 'test-results'
$bundle = Join-Path $results ("bacva-lookups-{0}-{1}" -f $beforeSha.Substring(0, 7), $afterSha.Substring(0, 7))
if (Test-Path $bundle) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    Rename-Item -Path $bundle -NewName ((Split-Path -Leaf $bundle) + "-before-$stamp")
}
$sides = [ordered]@{ before = $beforeSha; after = $afterSha }
foreach ($side in $sides.Keys) {
    $folder = Join-Path $bundle "src-$side"
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    Save-Source $sides[$side] $corePath (Join-Path $folder 'CORE_BACVA.bas')
    Save-Source $afterSha $testPath (Join-Path $folder 'TEST_BACVALookups.bas')
}

Write-Host "Before:  $beforeSha"
Write-Host "After:   $afterSha"
Write-Host "Folder:  $bundle"

# --- VBA project access, for this run only -------------------------------------

$previousAccess = Get-RegistryValue $userSecurity 'AccessVBOM'
$accessChanged = $false
if ($null -eq $policyAccess -and ($null -eq $previousAccess -or [int]$previousAccess -ne 1)) {
    if (-not (Test-Path $userSecurity)) { New-Item -Path $userSecurity -Force | Out-Null }
    New-ItemProperty -Path $userSecurity -Name 'AccessVBOM' -Value 1 -PropertyType DWord -Force | Out-Null
    $accessChanged = $true
    Write-Host 'VBA project access: turned on for this run; it is restored at the end.'
}

$failure = $null
$excelBuild = ''
$excel = $null
$workbooks = @()
try {
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $true
    $excel.DisplayAlerts = $false
    $excelBuild = Get-RegistryValue 'HKLM:\SOFTWARE\Microsoft\Office\ClickToRun\Configuration' 'VersionToReport'
    if (-not $excelBuild) { $excelBuild = "$($excel.Version).$($excel.Build)" }

    foreach ($side in $sides.Keys) {
        Write-Host "== $side"
        $workbook = $excel.Workbooks.Add()
        $workbooks += $workbook
        $components = $workbook.VBProject.VBComponents
        foreach ($name in 'CORE_BACVA.bas', 'TEST_BACVALookups.bas') {
            [void]$components.Import((Join-Path (Join-Path $bundle "src-$side") $name))
        }
        Release-Com $components
        Write-Host "   running $Repetitions timed run(s); the reference core can take minutes"
        [void]$excel.Run("'$($workbook.Name)'!TEST_BACVALookups.SaveLookupEvidence", $bundle, $side, $Repetitions)
        if ($side -eq 'after') {
            [void]$excel.Run("'$($workbook.Name)'!TEST_BACVALookups.SaveTextCompareEvidence", $bundle)
        }
    }
} catch {
    $failure = $_.Exception.Message
    Write-Host "STOPPED: $failure"
} finally {
    foreach ($workbook in $workbooks) {
        try { $workbook.Close($false) } catch { }
        Release-Com $workbook
    }
    if ($null -ne $excel) { try { $excel.Quit() } catch { }; Release-Com $excel }
    [System.GC]::Collect()
    [System.GC]::WaitForPendingFinalizers()
    if ($accessChanged) {
        if ($null -eq $previousAccess) {
            Remove-ItemProperty -Path $userSecurity -Name 'AccessVBOM' -ErrorAction SilentlyContinue
        } else {
            Set-ItemProperty -Path $userSecurity -Name 'AccessVBOM' -Value $previousAccess
        }
        Write-Host 'VBA project access: restored.'
    }
}

# --- Compare ------------------------------------------------------------------

$beforeResults = Join-Path $bundle 'bacva-before-results.txt'
$afterResults = Join-Path $bundle 'bacva-after-results.txt'
$textCompare = Join-Path $bundle 'bacva-textcompare.txt'
$summary = @(
    "before=$beforeSha",
    "after=$afterSha",
    "repetitions=$Repetitions",
    "excel_build=$excelBuild",
    "windows_user_culture=$([System.Globalization.CultureInfo]::CurrentCulture.Name)"
)
try { $summary += "windows_system_locale=$((Get-WinSystemLocale).Name)" } catch { }
$exitCode = 3
if ($failure) {
    $summary += "stopped=$failure"
} elseif (-not ((Test-Path $beforeResults) -and (Test-Path $afterResults) -and (Test-Path $textCompare))) {
    $summary += 'stopped=an evidence file is missing'
} else {
    $beforeHash = (Get-FileHash -Path $beforeResults -Algorithm SHA256).Hash
    $afterHash = (Get-FileHash -Path $afterResults -Algorithm SHA256).Hash
    $afterLines = [System.IO.File]::ReadAllLines($afterResults)
    $summary += "cases=$(@($afterLines | Where-Object { $_ -like 'CASE *' }).Count)"
    $summary += "results_sha256_before=$beforeHash"
    $summary += "results_sha256_after=$afterHash"
    if ($beforeHash -eq $afterHash) {
        $summary += 'results=IDENTICAL'
        $exitCode = 0
    } else {
        $summary += 'results=DIFFERENT'
        $exitCode = 1
        $beforeLines = [System.IO.File]::ReadAllLines($beforeResults)
        $limit = [math]::Min($beforeLines.Count, $afterLines.Count)
        $line = 0
        while ($line -lt $limit -and $beforeLines[$line] -ceq $afterLines[$line]) { $line++ }
        $case = ''
        for ($index = [math]::Min($line, $limit - 1); $index -ge 0; $index--) {
            if ($afterLines[$index] -like 'CASE *') { $case = $afterLines[$index]; break }
        }
        $summary += "first_difference_line=$($line + 1)"
        $summary += "first_difference_case=$case"
        $summary += "first_difference_before=$(if ($line -lt $beforeLines.Count) { $beforeLines[$line] } else { '<end of file>' })"
        $summary += "first_difference_after=$(if ($line -lt $afterLines.Count) { $afterLines[$line] } else { '<end of file>' })"
    }
    $summary += "timing_before=$(Format-Seconds (Get-Seconds (Join-Path $bundle 'bacva-before-timing.txt')))"
    $summary += "timing_after=$(Format-Seconds (Get-Seconds (Join-Path $bundle 'bacva-after-timing.txt')))"
    $compareLines = @(Get-Content -Path $textCompare)
    $differences = ($compareLines | Where-Object { $_ -like 'differences=*' }) -replace '^differences=', ''
    $summary += "textcompare_differences=$differences"
    $summary += @($compareLines | Where-Object { $_ -like 'DIFFER;*' } | ForEach-Object { "textcompare_$_" })
    if ($exitCode -eq 0 -and $differences -ne '0') { $exitCode = 2 }
}
$summary += "exit_code=$exitCode"
$summaryPath = Join-Path $bundle 'summary.txt'
$summary | Out-File -FilePath $summaryPath -Encoding ascii
Write-Host ''
$summary | ForEach-Object { Write-Host $_ }
Write-Host ''
Write-Host "Summary: $summaryPath"
exit $exitCode
