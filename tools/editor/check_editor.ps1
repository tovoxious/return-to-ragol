<#
Open and save an ItemPMT.prs with the ItemPMT Editor's own code, without a window (docs/item-pmt-editor.md).

  powershell -NoProfile -ExecutionPolicy Bypass -File tools/editor/check_editor.ps1 -Exe "<editor exe>" -Pmt <ItemPMT.prs> -Out <ItemPMT.prs>

It does what File > Open and File > Save do (MainVM.FOpen and MainVM.FSave): F.LoadData decompresses the file, a new ItemPMT reads
it with Set, Get(0) writes it back and F.SaveData compresses it to -Out. The editor's three libraries (mvvm, prs, Xceed) are embedded
LibZ containers (resources named asmz://<id>/<size>/z, raw deflate); they are unpacked in memory and handed to the runtime when it
asks for them. The editor never runs its window here: MainVM is created without its constructor and given a PSOData.

Prints one line: MaxTool=<n> MaxDesc=<n> Stars=<n> Names=<n>
  MaxTool, MaxDesc  as CalculateMaxValues works them out (the star table covers MaxTool to MaxDesc)
  Stars             the number of star entries Get writes
  Names             the built-in item names (PSOData.LoadUnitxt on a folder without item_names.txt)
#>
param(
    [Parameter(Mandatory = $true)][string]$Exe,
    [Parameter(Mandatory = $true)][string]$Pmt,
    [Parameter(Mandatory = $true)][string]$Out
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationFramework, WindowsBase

$asm = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Resolve-Path $Exe)))
$script:libs = @{}
foreach ($name in $asm.GetManifestResourceNames() | Where-Object { $_ -like 'asmz://*' }) {
    $raw = New-Object IO.MemoryStream
    $asm.GetManifestResourceStream($name).CopyTo($raw)
    $inflate = [IO.Compression.DeflateStream]::new([IO.MemoryStream]::new($raw.ToArray()), [IO.Compression.CompressionMode]::Decompress)
    $bytes = New-Object IO.MemoryStream
    $inflate.CopyTo($bytes)
    $lib = [Reflection.Assembly]::Load($bytes.ToArray())
    $script:libs[$lib.GetName().Name] = $lib
}
[AppDomain]::CurrentDomain.add_AssemblyResolve({
        param($sender, $e)
        return $script:libs[(New-Object Reflection.AssemblyName($e.Name)).Name]
    })

$all = [Reflection.BindingFlags]'Public,NonPublic,Instance,Static'
$mainVmType = $asm.GetType('ItemPMT_Editor.ViewModel.MainVM', $true)
$pmtType = $asm.GetType('ItemPMT_Editor.ViewModel.ItemPMT', $true)
$psoType = $asm.GetType('ItemPMT_Editor.Common.PSOData', $true)
$fType = $asm.GetType('ItemPMT_Editor.Common.F', $true)

$vm = [Runtime.Serialization.FormatterServices]::GetUninitializedObject($mainVmType)
$pso = [Activator]::CreateInstance($psoType, $true)
$mainVmType.GetField('psod', $all).SetValue($vm, $pso)

$pmtPath = [string](Resolve-Path $Pmt).ProviderPath
$data = $fType.GetMethod('LoadData', $all).Invoke($null, [object[]]@($pmtPath, $true))
$pmtObj = [Activator]::CreateInstance($pmtType, $all, $null, [object[]]@($vm), $null)
if (-not $pmtType.GetMethod('Set', $all).Invoke($pmtObj, @(, [byte[]]$data))) { throw "ItemPMT.Set refused $Pmt" }

$empty = [IO.Path]::Combine([IO.Path]::GetTempPath(), "check_editor_" + [Guid]::NewGuid().ToString())
New-Item -ItemType Directory $empty | Out-Null
try {
    $psoType.GetMethod('LoadUnitxt', $all).Invoke($pso, [object[]]@($empty, $false)) | Out-Null
} finally {
    Remove-Item $empty -Recurse -Force
}
$names = $psoType.GetField('Unitxt', $all).GetValue($pso).Count

$stars = $pmtType.GetMethod('GetStars', $all).Invoke($pmtObj, @()).Length
$saved = $pmtType.GetMethod('Get', $all).Invoke($pmtObj, [object[]]@([uint32]0))
$outPath = [IO.Path]::GetFullPath($Out)
if (-not $fType.GetMethod('SaveData', $all).Invoke($null, [object[]]@($outPath, [byte[]]$saved, $true))) { throw "F.SaveData failed for $outPath" }
$maxTool = $pmtType.GetProperty('MaxTool', $all).GetValue($pmtObj)
$maxDesc = $pmtType.GetProperty('MaxDesc', $all).GetValue($pmtObj)
Write-Output ("MaxTool={0} MaxDesc={1} Stars={2} Names={3}" -f $maxTool, $maxDesc, $stars, $names)
