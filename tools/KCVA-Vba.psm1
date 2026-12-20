<#
.SYNOPSIS
    Helpers shared by tools\Export-KCVA-VBA.ps1, tools\Sync-KCVA-VBA.ps1 and
    tools\Test-KCVA-VbaSync.ps1: COM access to the VBA editor's objects, file
    hashes, the in-use test, the export of a VBA project with its
    export-manifest.json, and calls to tools\vba_sync.py.

.DESCRIPTION
    The export format is k-cva-vba-export-1, read by tools\vba_sync.py: one
    file per component (.bas for a standard module, .cls for a class or
    document module, .frm and .frx for a form), as the VBA editor exports
    it, and export-manifest.json with the workbook's name, path, SHA-256,
    size and code name and, per component, its name, type, file and SHA-256.
    Adapted from K-SACCR (tools/Export-SACCR-VBA.ps1); see NOTICE.md.
#>

Set-StrictMode -Version 2.0

$script:ExportFormat = 'k-cva-vba-export-1'
# vbext_ComponentType: standard module, class module, form, document module
$script:ExportSuffix = @{ 1 = '.bas'; 2 = '.cls'; 3 = '.frm'; 100 = '.cls' }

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

function Get-FileSha256 {
    param([string]$Path)
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Test-FileInUse {
    # True when another program holds the file open, as Excel does with a
    # workbook it has open (and whose unsaved changes the file does not hold).
    # $Access is the access the caller needs: Read lets a read-only file pass
    param([string]$Path, [System.IO.FileAccess]$Access = [System.IO.FileAccess]::ReadWrite)
    try {
        $stream = [System.IO.File]::Open($Path, [System.IO.FileMode]::Open,
                                         $Access, [System.IO.FileShare]::None)
        $stream.Close()
        return $false
    } catch {
        return $true
    }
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
    if ($index -ge $lines.Count) { return '' }
    return ($lines[$index..($lines.Count - 1)] -join "`r`n")
}

function Start-IsolatedExcel {
    # A new Excel instance that runs no macro and no event of the workbooks it opens
    try {
        $excel = New-Object -ComObject Excel.Application
    } catch {
        throw "Desktop Excel is not installed or not registered for automation: $($_.Exception.Message)"
    }
    $excel.Visible = $true
    $excel.DisplayAlerts = $false
    $excel.EnableEvents = $false
    $excel.AskToUpdateLinks = $false
    # 3 = msoAutomationSecurityForceDisable: macros stay off in the workbooks this instance opens
    $excel.AutomationSecurity = 3
    return $excel
}

function Stop-IsolatedExcel {
    param($Excel, $Book)
    if ($null -ne $Book) { try { $Book.Close($false) } catch { }; Release-Com $Book }
    if ($null -ne $Excel) { try { $Excel.Quit() } catch { }; Release-Com $Excel }
    [System.GC]::Collect()
    [System.GC]::WaitForPendingFinalizers()
}

function Get-VbComponents {
    param($Book)
    try {
        $project = $Book.VBProject
        $components = Get-ComProperty $project 'VBComponents'
        [void](Get-ComProperty $components 'Count')
        return ,$components
    } catch {
        throw ('Excel blocks access to the VBA project. Turn on "Trust access to the VBA project object model" ' +
               '(Excel, Options, Trust Center, Macro Settings); these scripts change no security setting.')
    }
}

function Get-WorkbookCodeName {
    # The code name of the workbook's own document module (ThisWorkbook in an
    # English Excel, QuestaCartella_di_lavoro in an Italian one, for example)
    param($Book, $Components)
    $codeName = [string]$Book.CodeName
    if ($codeName) { return $codeName }
    $sheets = @(foreach ($sheet in $Book.Sheets) { [string]$sheet.CodeName })
    $count = [int](Get-ComProperty $Components 'Count')
    for ($index = 1; $index -le $count; $index++) {
        $component = Invoke-ComMethod $Components 'Item' @($index)
        $name = [string](Get-ComProperty $component 'Name')
        if ([int](Get-ComProperty $component 'Type') -eq 100 -and $sheets -notcontains $name) { return $name }
    }
    throw "The workbook's own document module was not found."
}

function Get-SheetSnapshot {
    param($Book)
    return @(foreach ($sheet in $Book.Sheets) { "$($sheet.Name)|$($sheet.CodeName)" })
}

function Export-VbaProject {
    # Exports every component of the open workbook into Folder, which must
    # exist and be empty, and writes export-manifest.json
    param($Book, [string]$Folder, [string]$WorkbookPath, [string]$WorkbookSha256)
    if (@(Get-ChildItem -LiteralPath $Folder -Force).Count -gt 0) { throw "$Folder is not empty." }
    $components = Get-VbComponents $Book
    $codeName = Get-WorkbookCodeName $Book $components
    $entries = New-Object System.Collections.Generic.List[object]
    $count = [int](Get-ComProperty $components 'Count')
    for ($index = 1; $index -le $count; $index++) {
        $component = Invoke-ComMethod $components 'Item' @($index)
        $name = [string](Get-ComProperty $component 'Name')
        $type = [int](Get-ComProperty $component 'Type')
        if (-not $script:ExportSuffix.ContainsKey($type)) { throw "$name has component type $type, which is not exported." }
        $file = $name + $script:ExportSuffix[$type]
        $path = [string](Join-Path $Folder $file)
        [void](Invoke-ComMethod $component 'Export' @($path))
        $entry = [ordered]@{ name = $name; type = $type; file = $file; sha256 = (Get-FileSha256 $path) }
        $resources = Join-Path $Folder ($name + '.frx')
        if ($type -eq 3 -and (Test-Path -LiteralPath $resources)) {
            $entry.resources = $name + '.frx'
            $entry.resources_sha256 = Get-FileSha256 $resources
        }
        $entries.Add($entry)
        Release-Com $component
    }
    $file = Get-Item -LiteralPath $WorkbookPath
    $record = [ordered]@{
        format = $script:ExportFormat
        exported_at = (Get-Date -Format 'yyyy-MM-ddTHH:mm:sszzz')
        workbook = [ordered]@{
            name = $file.Name; path = $file.FullName; sha256 = $WorkbookSha256; bytes = $file.Length
            code_name = $codeName
        }
        components = $entries.ToArray()
    }
    $json = ConvertTo-Json -InputObject $record -Depth 5
    [System.IO.File]::WriteAllText((Join-Path $Folder 'export-manifest.json'), $json,
                                   (New-Object System.Text.UTF8Encoding($false)))
    return $entries.Count
}

function Invoke-VbaSyncTool {
    # Runs tools\vba_sync.py; returns its exit code and its output lines
    param([string]$RepoRoot, [string[]]$Arguments)
    $ErrorActionPreference = 'Continue'
    $tool = Join-Path $RepoRoot 'tools\vba_sync.py'
    $lines = @(& python $tool --root $RepoRoot @Arguments 2>&1 | ForEach-Object { [string]$_ })
    return [pscustomobject]@{ Code = $LASTEXITCODE; Lines = $lines }
}

Export-ModuleMember -Function Release-Com, ConvertTo-ComArguments, Get-ComProperty, Set-ComProperty,
    Invoke-ComMethod, Get-FileSha256, Test-FileInUse, Test-Inside, Get-CodeBody, Start-IsolatedExcel,
    Stop-IsolatedExcel, Get-VbComponents, Get-WorkbookCodeName, Get-SheetSnapshot, Export-VbaProject,
    Invoke-VbaSyncTool
