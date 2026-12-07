param(
    [Parameter(Mandatory)]
    [string]$RimeSource
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$work = [IO.Directory]::CreateTempSubdirectory('chezmoi-rime-smoke-').FullName
$engine = Join-Path $work 'weasel'
$data = Join-Path $work 'rime'
$installer = Join-Path $work 'weasel.exe'
$header = Join-Path $work 'rime_api.h'

try {
    Invoke-WebRequest 'https://github.com/rime/weasel/releases/download/0.17.4/weasel-0.17.4.0-installer.exe' -OutFile $installer
    if ((Get-FileHash -LiteralPath $installer).Hash -ne 'CF509534A8F5F8AF9C98ED7CBB8F135439F145A8CBE7E50EDE42BB5B5AB45C29') {
        throw 'Weasel installer checksum mismatch.'
    }
    Invoke-WebRequest 'https://raw.githubusercontent.com/rime/librime/1c23358157934bd6e6d6981f0c0164f05393b497/src/rime_api.h' -OutFile $header
    if ((Get-FileHash -LiteralPath $header).Hash -ne '6EB5629162C44761E7B878F1B122F464DE5C8685BD3CD5AC1E8519BADC6D6424') {
        throw 'librime header checksum mismatch.'
    }
    $sevenZip = (Get-Command 7z.exe -ErrorAction SilentlyContinue).Source
    if (-not $sevenZip) { $sevenZip = Join-Path $env:ProgramFiles '7-Zip/7z.exe' }
    & $sevenZip x -aou "-o$engine" $installer 'rime.dll' 'data\*'
    if ($LASTEXITCODE) { throw 'Weasel engine extraction failed.' }
    $dll = Get-ChildItem -LiteralPath $engine -Filter 'rime*.dll' | Where-Object {
        $bytes = [IO.File]::ReadAllBytes($_.FullName)
        $pe = [BitConverter]::ToInt32($bytes, 0x3c)
        [BitConverter]::ToUInt16($bytes, $pe + 4) -eq 0x8664
    } | Select-Object -First 1
    if (-not $dll) { throw 'Weasel package did not supply an x64 librime DLL.' }

    Copy-Item -LiteralPath $RimeSource -Destination $data -Recurse
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
    $visualStudio = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if (-not $visualStudio) { throw 'Visual Studio C++ tools are missing.' }
    Import-Module (Join-Path $visualStudio 'Common7/Tools/Microsoft.VisualStudio.DevShell.dll')
    Enter-VsDevShell -VsInstallPath $visualStudio -SkipAutomaticLocation -DevCmdArguments '-arch=x64'
    $exe = Join-Path $work 'rime-smoke.exe'
    $obj = Join-Path $work 'rime-smoke.obj'
    & cl.exe /nologo /EHsc /std:c++17 /utf-8 "/I$work" "/Fe$exe" "/Fo$obj" (Join-Path $PSScriptRoot 'rime-smoke.cc')
    if ($LASTEXITCODE) { throw 'Rime test program did not compile.' }

    $log = Join-Path $work 'rime.log'
    & $exe $dll.FullName (Join-Path $engine 'data') $data 2> $log
    if ($LASTEXITCODE -or -not (Select-String -LiteralPath $log -Pattern 'loading gram db: .*qwen14b-zh-hans\.gram')) {
        Get-Content -LiteralPath $log -Tail 35
        throw 'Rime engine validation failed or the Qwen grammar was not loaded.'
    }
    Write-Output 'Rime compiled with the Qwen grammar model.'
} finally {
    if ([IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($work)) -eq
        [IO.Path]::TrimEndingDirectorySeparator([IO.Path]::GetFullPath([IO.Path]::GetTempPath()))) {
        Remove-Item -LiteralPath $work -Recurse -Force
    }
}
