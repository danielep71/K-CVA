<#
.SYNOPSIS
    Builds the K-CVA prototype workbook from the source of a clean checkout
    and records what was built.

.DESCRIPTION
    Runs on a Windows host with desktop Excel and Git, and follows the
    "prototype" configuration of tools\vba-projects.json:

    1. Refuses to start, with exit code 2, when Git is missing, the checkout
       has local changes to tracked files, the destination or its record
       already exists, or the destination is inside the checkout but outside
       build\ and test-results\ (both ignored by Git).
    2. Starts Excel through COM, opens the template read-only and saves it at
       the destination as an .xlsm workbook. The template is not changed.
    3. Imports the listed standard modules, then replaces the code of
       ThisWorkbook with the body of src\workbook\ThisWorkbook.cls; it is
       never imported as a separate class.
    4. Compiles with Debug > Compile VBAProject.
    5. Runs M_Main.InstallButtons and checks each listed button: it exists,
       its OnAction calls the listed macro of this workbook, and that macro
       exists in the project.
    6. Runs the prototype checks: TEST_Prototype.RunPrototypeTests
       (TestCatalogue rows 7 to 28 must read PASS), the calculation-date check
       added by #277 (Params!E7 set to 2024-12-31 must be refused with error
       vbObjectError + 2049, and 2025-01-01 and 2027-06-30 must calculate the
       sample portfolio; the date is then restored) and the sample portfolio
       (Results!E10). They are smoke checks of the prototype, recorded apart
       from the build steps; they are not numerical validation or
       certification.
    7. Saves the workbook.

    Every step is recorded in <destination stem>.build.txt beside the
    workbook: the source commit, the Git blob id and SHA-256 of the template
    and of every imported file, Excel's build and bitness, Windows, and one
    result per step. tools\check_build_evidence.py checks that record against
    the commit. When a step fails, the workbook is closed without saving and
    deleted, Excel is closed, the record names the step, and the exit code is
    1.

    Importing needs "Trust access to the VBA project object model" (Excel,
    Trust Center, Macro Settings). This script never changes it or any other
    security setting: when access is off, the import step fails and says so.

    Exit code: 0 when every step passed; 1 when a step failed (the record
    names it); 2 when the build was refused before anything was created.

.PARAMETER Destination
    The workbook to create, ending in .xlsm. Default:
    build\K-CVA_Prototype-<sha7>.xlsm in the checkout. An existing file is
    never replaced.

.PARAMETER SimulateFailure
    Makes one step fail as it starts, to show the failure path and the
    cleanup: start-excel, open-template, save-as, import, thisworkbook,
    compile, buttons, prototype-assertions, date-window, demo or save. The record marks
    the run as simulated.

.EXAMPLE
    tools\Build-CVA.cmd

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\Build-CVA.ps1 -Destination C:\Work\K-CVA.xlsm
#>
[CmdletBinding()]
param(
    [string]$Destination = '',
    [ValidateSet('none', 'start-excel', 'open-template', 'save-as', 'import', 'thisworkbook',
                 'compile', 'buttons', 'prototype-assertions', 'date-window', 'demo', 'save')]
    [string]$SimulateFailure = 'none'
)

$ErrorActionPreference = 'Stop'
$startDirectory = (Get-Location).Path
$repoRoot = Split-Path -Parent $PSScriptRoot
$configurationName = 'prototype'
$manifestPath = 'tools/vba-projects.json'
# Kept from the prototype: the sample portfolio's BA-CVA and the TestCatalogue rows
$demoExpected = 553046.9653865349
$demoTolerance = 0.000001
$catalogueRows = 7..28
# The calculation dates M_Main.CheckParameters must refuse or accept (#277):
# the registered CRR applies from 2025-01-01 with no end date registered.
$dateCases = @(
    @{ Date = [datetime]::new(2024, 12, 31); Accepted = $false },
    @{ Date = [datetime]::new(2025, 1, 1); Accepted = $true },
    @{ Date = [datetime]::new(2027, 6, 30); Accepted = $true }
)
$dateRefusal = -2147219455  # vbObjectError + 2049

function Get-RegistryValue {
    param([string]$Path, [string]$Name)
    $item = Get-ItemProperty -Path $Path -Name $Name -ErrorAction SilentlyContinue
    if ($null -eq $item) { return $null }
    return $item.$Name
}

function Release-Com {
    param($Object)
    if ($null -ne $Object) {
        try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($Object) } catch { }
    }
}

# The VBA editor's objects give Windows PowerShell no type information, so
# these helpers reach them through IDispatch by name. The leading comma keeps
# a returned collection as one object instead of unrolling it.
function ConvertTo-ComArguments {
    # InvokeMember passes arguments as they are: a value that PowerShell has
    # wrapped (the output of a cmdlet such as Join-Path, for example) reaches
    # COM as a wrapper and is refused with DISP_E_TYPEMISMATCH. Unwrap each one.
    param([object[]]$Arguments)
    $plain = New-Object 'object[]' $Arguments.Count
    for ($index = 0; $index -lt $Arguments.Count; $index++) {
        $value = $Arguments[$index]
        if ($null -ne $value) { $value = $value.PSObject.BaseObject }
        $plain[$index] = $value
    }
    return ,$plain
}

function Get-ComProperty {
    param($Object, [string]$Name, [object[]]$Arguments = @())
    return ,([System.__ComObject].InvokeMember($Name, [System.Reflection.BindingFlags]::GetProperty,
                                               $null, $Object, (ConvertTo-ComArguments $Arguments)))
}

function Set-ComProperty {
    param($Object, [string]$Name, $Value)
    [void][System.__ComObject].InvokeMember($Name, [System.Reflection.BindingFlags]::SetProperty,
                                            $null, $Object, (ConvertTo-ComArguments @($Value)))
}

function Invoke-ComMethod {
    param($Object, [string]$Name, [object[]]$Arguments = @())
    return ,([System.__ComObject].InvokeMember($Name, [System.Reflection.BindingFlags]::InvokeMethod,
                                               $null, $Object, (ConvertTo-ComArguments $Arguments)))
}

function Get-SourcePath {
    # The full Windows path of a repository file listed with forward slashes
    param([string]$Path)
    return [string][System.IO.Path]::GetFullPath((Join-Path $repoRoot $Path))
}

function Get-WindowsName {
    # The same facts winver shows: edition, version and OS build
    $key = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    $product = Get-RegistryValue $key 'ProductName'
    $display = Get-RegistryValue $key 'DisplayVersion'
    $build = Get-RegistryValue $key 'CurrentBuild'
    $revision = Get-RegistryValue $key 'UBR'
    # Windows 11 keeps "Windows 10" in ProductName; the build tells them apart
    if ($build -and [int]$build -ge 22000 -and $product -like 'Windows 10*') {
        $product = $product -replace '^Windows 10', 'Windows 11'
    }
    return "$product, version $display, OS build $build.$revision"
}

function Invoke-Git {
    $output = @(& git -C $repoRoot @args)
    if ($LASTEXITCODE -ne 0) { throw "git $($args -join ' ') failed" }
    return ,$output
}

function Test-Inside {
    param([string]$Path, [string]$Folder)
    $prefix = $Folder.TrimEnd('\', '/') + [System.IO.Path]::DirectorySeparatorChar
    return $Path.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)
}

function Get-CodeBody {
    # The code of a document module's source: everything after the VERSION
    # block and the Attribute lines that the VBE writes when it exports
    param([string]$Path)
    $lines = @(Get-Content -LiteralPath $Path)
    $index = 0
    while ($index -lt $lines.Count -and
           ($lines[$index] -match '^(VERSION |BEGIN$|END$|\s+MultiUse\b|Attribute )')) { $index++ }
    if ($index -ge $lines.Count) { throw "$Path holds no code after its header" }
    return ($lines[$index..($lines.Count - 1)] -join "`r`n")
}

function Split-OnAction {
    # 'Book name.xlsm'!Macro, Book.xlsm!Macro or Macro: the workbook and the macro
    param([string]$OnAction)
    $match = [regex]::Match($OnAction, "^(?:'((?:[^']|'')+)'|([^'!]+))!(.+)$")
    if ($match.Success) {
        $book = if ($match.Groups[1].Success) { $match.Groups[1].Value.Replace("''", "'") } else { $match.Groups[2].Value }
        return @($book, $match.Groups[3].Value)
    }
    return @('', $OnAction)
}

function Find-Procedure {
    # True when a standard module of the project defines the procedure
    param($Components, [string]$Name)
    $count = [int](Get-ComProperty $Components 'Count')
    for ($index = 1; $index -le $count; $index++) {
        $component = Invoke-ComMethod $Components 'Item' @($index)
        if ([int](Get-ComProperty $component 'Type') -ne 1) { continue }
        $module = Get-ComProperty $component 'CodeModule'
        try {
            # 0 = vbext_pk_Proc; raises when the module has no such procedure
            [void](Get-ComProperty $module 'ProcStartLine' @($Name, 0))
            return $true
        } catch { }
    }
    return $false
}

# --- Preconditions: refuse before anything is created --------------------------

function Stop-Refused([string]$Message) {
    Write-Host "REFUSED: $Message"
    exit 2
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Stop-Refused 'git was not found on PATH.' }
$status = @(& git -C $repoRoot status --porcelain --untracked-files=no)
if ($LASTEXITCODE -ne 0) { Stop-Refused "$repoRoot is not a Git checkout." }
if ($status.Count -gt 0) {
    Stop-Refused ("The checkout has local changes; commit, stash or discard them first:`n" + ($status -join "`n"))
}
$commit = (Invoke-Git rev-parse HEAD)[0].Trim()
$short = $commit.Substring(0, 7)

$manifestFile = Join-Path $repoRoot $manifestPath
$manifest = Get-Content -LiteralPath $manifestFile -Raw | ConvertFrom-Json
$configuration = $manifest.configurations.$configurationName
if ($null -eq $configuration) { Stop-Refused "$manifestPath has no '$configurationName' configuration." }
$modules = @($configuration.modules)
$documents = @($configuration.document_modules)
$buttons = $configuration.buttons
foreach ($path in @($configuration.template) + $modules + $documents) {
    if (-not (Test-Path -LiteralPath (Join-Path $repoRoot $path) -PathType Leaf)) {
        Stop-Refused "$path, listed in $manifestPath, does not exist."
    }
}
if ($documents.Count -ne 1 -or [System.IO.Path]::GetFileName($documents[0]) -ne 'ThisWorkbook.cls') {
    Stop-Refused "The '$configurationName' configuration must list exactly one document module, ThisWorkbook.cls."
}

if (-not $Destination) { $Destination = Join-Path $repoRoot "build\K-CVA_Prototype-$short.xlsm" }
$target = [System.IO.Path]::GetFullPath([System.IO.Path]::Combine($startDirectory, $Destination))
$record = [System.IO.Path]::ChangeExtension($target, '.build.txt')
if ([System.IO.Path]::GetExtension($target) -ne '.xlsm') { Stop-Refused "The destination must end in .xlsm: $target" }
if (Test-Path -LiteralPath $target) { Stop-Refused "$target already exists; it is never replaced. Move it or choose another destination." }
if (Test-Path -LiteralPath $record) { Stop-Refused "$record already exists; it is never replaced." }
if (Test-Inside $target $repoRoot) {
    $allowed = (Test-Inside $target (Join-Path $repoRoot 'build')) -or (Test-Inside $target (Join-Path $repoRoot 'test-results'))
    if (-not $allowed) { Stop-Refused "Inside the checkout, build only under build\ or test-results\, which Git ignores: $target" }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
} elseif (-not (Test-Path -LiteralPath (Split-Path -Parent $target) -PathType Container)) {
    Stop-Refused "The destination folder does not exist: $(Split-Path -Parent $target)"
}

# --- The record ------------------------------------------------------------------

$lines = New-Object System.Collections.Generic.List[string]
$lines.Add('schema=k-cva-build/2')
$lines.Add("built_at=$(Get-Date -Format 'yyyy-MM-ddTHH:mm:sszzz')")
$lines.Add("source_commit=$commit")
$lines.Add('source_clean=yes')
$lines.Add("configuration=$configurationName")
$lines.Add("destination=$target")
$lines.Add("simulated_failure=$SimulateFailure")
# One entry per recorded file: its kind and its path. A list, not a nested
# array expression, so that a single pair is never unrolled into two strings
$files = New-Object System.Collections.Generic.List[object]
$files.Add(@('manifest', $manifestPath))
$files.Add(@('template', [string]$configuration.template))
foreach ($path in $modules) { $files.Add(@('module', [string]$path)) }
foreach ($path in $documents) { $files.Add(@('document', [string]$path)) }
foreach ($entry in $files) {
    $full = Join-Path $repoRoot $entry[1]
    # hash-object applies .gitattributes, so a CRLF checkout gives the commit's blob id
    $blob = (Invoke-Git hash-object $entry[1])[0].Trim()
    $sha256 = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLowerInvariant()
    $lines.Add("file=$($entry[1]); kind=$($entry[0]); blob=$blob; sha256=$sha256")
}

$results = [ordered]@{}
$current = ''
$failure = ''
$created = $false
$excel = $null
$book = $null
$project = $null
$components = $null
$vbe = $null
$bars = $null
$control = $null
$excelBuild = ''
$excelBitness = ''
$excelSystem = ''
$assertionDetail = ''
$dateDetail = ''
$demoDetail = ''
$buttonDetail = ''

function Start-Step([string]$Name) {
    $script:current = $Name
    Write-Host "== $Name"
    if ($SimulateFailure -eq $Name) { throw "Simulated failure of step $Name (-SimulateFailure)." }
}

function Complete-Step {
    $results[$script:current] = 'PASS'
    $script:current = ''
}

Write-Host "Source:      $commit"
Write-Host "Destination: $target"
try {
    Start-Step 'start-excel'
    try {
        $excel = New-Object -ComObject Excel.Application
    } catch {
        throw "Desktop Excel is not installed or not registered for automation: $($_.Exception.Message)"
    }
    $excel.Visible = $true
    $excel.DisplayAlerts = $false
    $excelBuild = Get-RegistryValue 'HKLM:\SOFTWARE\Microsoft\Office\ClickToRun\Configuration' 'VersionToReport'
    if (-not $excelBuild) { $excelBuild = "$($excel.Version).$($excel.Build)" }
    $excelBitness = Get-RegistryValue 'HKLM:\SOFTWARE\Microsoft\Office\ClickToRun\Configuration' 'Platform'
    if (-not $excelBitness) { $excelBitness = 'unknown' }
    $excelSystem = [string]$excel.OperatingSystem
    Complete-Step

    Start-Step 'open-template'
    # UpdateLinks 0, ReadOnly: the template itself is never changed
    $book = $excel.Workbooks.Open((Get-SourcePath ([string]$configuration.template)), 0, $true)
    Complete-Step

    Start-Step 'save-as'
    # 52 = xlOpenXMLWorkbookMacroEnabled
    $book.SaveAs($target, 52)
    $created = $true
    Complete-Step

    Start-Step 'import'
    try {
        $project = $book.VBProject
        $components = Get-ComProperty $project 'VBComponents'
        [void](Get-ComProperty $components 'Count')
    } catch {
        throw ('Excel blocks access to the VBA project. Turn on "Trust access to the VBA project object model" ' +
               '(Excel, Options, Trust Center, Macro Settings), then build again; this script changes no security setting.')
    }
    foreach ($path in $modules) {
        Write-Host "   $path"
        [void](Invoke-ComMethod $components 'Import' @((Get-SourcePath $path)))
    }
    Complete-Step

    Start-Step 'thisworkbook'
    $codeName = [string]$book.CodeName
    if (-not $codeName) { $codeName = 'ThisWorkbook' }
    $documentModule = Get-ComProperty (Invoke-ComMethod $components 'Item' @($codeName)) 'CodeModule'
    # The VBE may already have written Option Explicit there: replace, never append
    $existing = [int](Get-ComProperty $documentModule 'CountOfLines')
    if ($existing -gt 0) { [void](Invoke-ComMethod $documentModule 'DeleteLines' @(1, $existing)) }
    [void](Invoke-ComMethod $documentModule 'AddFromString' @([string](Get-CodeBody (Get-SourcePath $documents[0]))))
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

    $macroPrefix = "'" + $book.Name.Replace("'", "''") + "'!"

    Start-Step 'buttons'
    [void]$excel.Run($macroPrefix + 'M_Main.InstallButtons')
    $sheet = $book.Worksheets.Item([string]$buttons.sheet)
    $macros = @($buttons.macros)
    $shapes = @(foreach ($shape in $sheet.Shapes) { if ($shape.Name.StartsWith([string]$buttons.name_prefix)) { $shape } })
    if ($shapes.Count -ne $macros.Count) {
        throw "$($buttons.sheet) has $($shapes.Count) buttons named $($buttons.name_prefix)*, not $($macros.Count)."
    }
    for ($index = 0; $index -lt $macros.Count; $index++) {
        $name = "$($buttons.name_prefix)$index"
        $shape = $sheet.Shapes.Item($name)
        $parts = Split-OnAction ([string]$shape.OnAction)
        if ($parts[1] -ne $macros[$index] -or ($parts[0] -and $parts[0] -ne $book.Name)) {
            throw "$name calls '$($shape.OnAction)', not $($macros[$index]) of $($book.Name)."
        }
        if (-not (Find-Procedure $components $macros[$index])) {
            throw "$name calls $($macros[$index]), which no standard module of the project defines."
        }
    }
    $buttonDetail = "$($macros.Count) buttons on $($buttons.sheet) call " + ($macros -join ', ')
    Complete-Step

    Start-Step 'prototype-assertions'
    [void]$excel.Run($macroPrefix + 'TEST_Prototype.RunPrototypeTests')
    $catalogue = $book.Worksheets.Item('TestCatalogue')
    $failed = @($catalogueRows | Where-Object { [string]$catalogue.Cells.Item($_, 7).Value2 -ne 'PASS' })
    $assertionDetail = "$($catalogueRows.Count - $failed.Count)/$($catalogueRows.Count) TestCatalogue rows PASS"
    if ($failed.Count -gt 0) { throw "TestCatalogue rows not PASS: $($failed -join ', ')." }
    Complete-Step

    Start-Step 'date-window'
    $params = $book.Worksheets.Item('Params')
    $originalDate = $params.Range('E7').Value2
    $dateInvariant = [System.Globalization.CultureInfo]::InvariantCulture
    $dateResults = @()
    try {
        foreach ($case in $dateCases) {
            $label = $case.Date.ToString('yyyy-MM-dd', $dateInvariant)
            $params.Range('E7').Value2 = $case.Date.ToOADate()
            $status = [string]$excel.Run($macroPrefix + 'M_Main.RunCVA_Silent')
            if ($case.Accepted) {
                if ($status -ne 'OK') { throw "Calculation date $label was refused: $status" }
                $capital = [double]$book.Worksheets.Item('Results').Range('E10').Value2
                if ([math]::Abs($capital - $demoExpected) -gt $demoTolerance) { throw "Calculation date $label gives $capital." }
                $dateResults += "$label calculated"
            } else {
                $code = $book.Worksheets.Item('Checks').Range('D7').Value2
                if ($status -eq 'OK' -or [double]$code -ne $dateRefusal) { throw "Calculation date $label was not refused with error $dateRefusal`: $status" }
                $dateResults += "$label refused with error $dateRefusal"
            }
        }
    } finally {
        $params.Range('E7').Value2 = $originalDate
    }
    $dateDetail = "$($dateResults.Count)/$($dateCases.Count) calculation dates as expected: " + ($dateResults -join ', ')
    Complete-Step

    Start-Step 'demo'
    $runStatus = [string]$excel.Run($macroPrefix + 'M_Main.RunCVA_Silent')
    if ($runStatus -ne 'OK') { throw "M_Main.RunCVA_Silent returned: $runStatus" }
    $actual = [double]$book.Worksheets.Item('Results').Range('E10').Value2
    $invariant = [System.Globalization.CultureInfo]::InvariantCulture
    $demoDetail = "Results!E10=$($actual.ToString('R', $invariant)); expected $($demoExpected.ToString('R', $invariant)) within $($demoTolerance.ToString('R', $invariant))"
    if ([math]::Abs($actual - $demoExpected) -gt $demoTolerance) { throw "The sample portfolio gives $actual." }
    Complete-Step

    Start-Step 'save'
    $book.Save()
    Complete-Step
} catch {
    $failure = $_.Exception.Message
    Write-Host "FAILED at $current`: $failure"
} finally {
    foreach ($object in $control, $bars, $vbe, $components, $project) { Release-Com $object }
    if ($null -ne $book) { try { $book.Close($false) } catch { }; Release-Com $book }
    if ($null -ne $excel) { try { $excel.Quit() } catch { }; Release-Com $excel }
    [System.GC]::Collect()
    [System.GC]::WaitForPendingFinalizers()
}

# --- Outcome ---------------------------------------------------------------------

$buildSteps = @('start-excel', 'open-template', 'save-as', 'import', 'thisworkbook', 'compile', 'buttons', 'save')
$prototypeSteps = @('prototype-assertions', 'date-window', 'demo')
$workbookState = 'kept'
if ($failure) {
    $results[$current] = 'FAIL'
    if ($created -and (Test-Path -LiteralPath $target)) {
        try { Remove-Item -LiteralPath $target -Force; $workbookState = 'removed' } catch { $workbookState = "not removed: $($_.Exception.Message)" }
    } else {
        $workbookState = 'not created'
    }
}
$lines.Add("excel_build=$excelBuild")
$lines.Add("excel_bitness=$excelBitness")
$lines.Add("excel_os=$excelSystem")
$lines.Add("windows=$(Get-WindowsName)")
foreach ($step in $buildSteps + $prototypeSteps) {
    $result = if ($results.Contains($step)) { $results[$step] } else { 'NOT_RUN' }
    $detail = switch ($step) {
        'buttons' { $buttonDetail }
        'prototype-assertions' { $assertionDetail }
        'date-window' { $dateDetail }
        'demo' { $demoDetail }
        default { '' }
    }
    $group = if ($prototypeSteps -contains $step) { 'prototype-check' } else { 'build' }
    $text = "step=$step; group=$group; result=$result"
    if ($detail) { $text += "; detail=$detail" }
    $lines.Add($text)
}
$buildResult = if (@($buildSteps | Where-Object { $results[$_] -ne 'PASS' }).Count -eq 0) { 'PASS' } else { 'FAIL' }
$prototypeResult = if (@($prototypeSteps | Where-Object { $results[$_] -ne 'PASS' }).Count -eq 0) { 'PASS' } else { 'FAIL' }
$lines.Add("build=$buildResult")
$lines.Add("prototype_checks=$prototypeResult; note=smoke checks kept from the prototype, not numerical validation or certification")
if ($failure) {
    $lines.Add("failed_step=$current")
    $lines.Add("failure=$($failure -replace '[\r\n]+', ' ')")
}
$lines.Add("workbook=$workbookState")
$outcome = if ($failure) { 'FAIL' } else { 'PASS' }
$lines.Add("outcome=$outcome")
[System.IO.File]::WriteAllLines($record, $lines, (New-Object System.Text.UTF8Encoding($false)))

Write-Host ''
$lines | ForEach-Object { Write-Host $_ }
Write-Host ''
Write-Host "Record: $record"
if ($failure) { exit 1 }
Write-Host "Built:  $target"
Write-Host "Check:  python tools\check_build_evidence.py `"$record`""
exit 0
