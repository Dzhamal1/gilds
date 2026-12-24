# Проверяет функции bootstrap без внешнего скачивания и настоящей установки.
# Поддельный exe никогда не исполняется: для теста извлечения используется mock.
$ErrorActionPreference = 'Stop'
$actualProject = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
. (Join-Path $actualProject 'tools/bootstrap/bootstrap_windows.ps1')

function Require([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw "Проверка не пройдена: $Message" }
}
function Expect-Failure([scriptblock]$Action, [string]$Pattern) {
    try { & $Action | Out-Null }
    catch {
        if ($_.Exception.Message -like $Pattern) { return }
        throw "Неожиданный отказ: $($_.Exception.Message) (ожидалось $Pattern)"
    }
    throw "Ожидаемый отказ не состоялся: $Pattern"
}

Require ($script:ProjectRoot -ceq $actualProject) 'Корень проекта вычислен из каталога bootstrap в tools'
$launch = Resolve-LaunchArguments -Arguments @()
Require (($launch.Wizard -join ' ') -eq '--part13') 'По умолчанию полный стенд 13'
Require $launch.Offline 'Сеть отключена по умолчанию во всех режимах'
$launch = Resolve-LaunchArguments -Arguments @('--part6','--check-only','--offline')
Require (($launch.Wizard -join ' ') -eq '--part6 --check-only') 'Сохранён исторический режим'
Require $launch.Offline 'Флаг offline отделён от wizard'
$launch = Resolve-LaunchArguments -Arguments @('--dev-tools','--offline','--check-only','--bootstrap-only')
Require ($launch.DevTools -and $launch.Offline -and $launch.Only) 'Developer-параметры отделены от wizard'
Require (($launch.Wizard -join ' ') -eq '--part13 --check-only') 'Developer mode сохраняет параметры wizard' 
$launch = Resolve-LaunchArguments -Arguments @('--prepare-only','--bootstrap-only')
Require (($launch.Wizard -join ' ') -eq '--part13 --prepare-only') 'Переданы аргументы подготовки'
Require $launch.Only 'Подготовка только runtime'
Require (((Resolve-LaunchArguments -Arguments @('--part1','--no-browser')).Wizard -join ' ') -eq '--no-browser') 'Историческая часть 1'
Require (((Resolve-LaunchArguments -Arguments @('--menu')).Wizard -join ' ') -eq '--menu') 'Историческое меню'
Require (((Resolve-LaunchArguments -Arguments @('--reset-password','pilot-uit')).Wizard -join ' ') -eq '--part13 --reset-password pilot-uit') 'Пароль не теряется'
Expect-Failure { Resolve-LaunchArguments -Arguments @('--part2','--part13') } '*только один режим*'

foreach ($arch in @('amd64', 'win32', 'arm64')) {
    $pin = Get-RuntimePin $actualProject $arch
    Require ($pin.Version -eq '3.14.11' -and $pin.Sha256.Length -eq 64) "Пин $arch"
    $nodePin = Get-NodePin $actualProject $arch
    Require ($nodePin.Version -eq '22.24.0' -and $nodePin.Sha256.Length -eq 64 -and $nodePin.Filename -eq 'node.exe') "Пин Node $arch"
}

$temp = Join-Path ([IO.Path]::GetTempPath()) ('gilds проверка ' + [guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($temp)
try {
    $project = Join-Path $temp 'проект с пробелами'
    [void][IO.Directory]::CreateDirectory((Join-Path $project 'source'))
    $files = [ordered]@{}
    foreach ($name in @('wizard.py','install.py','source/pilot.py','source/layout.py','tests/run.py','tools/verify_install.py','tools/bootstrap/bootstrap_dependencies.json','tools/bootstrap/bootstrap_windows.ps1','START_WINDOWS.cmd','source/тестовый файл.txt')) {
        $file = Resolve-RelativeFile $project $name
        [void][IO.Directory]::CreateDirectory((Split-Path -Parent $file))
        [IO.File]::WriteAllText($file, 'учебный файл ' + $name)
        $files[$name] = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
    }
    $manifestPath = Join-Path $project 'manifest.json'
    $document = @{ version = 'fixture'; files = $files }
    $document | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $manifestPath -Encoding UTF8
    Assert-ProjectManifest $project
    $changed = Join-Path $project 'source/тестовый файл.txt'
    [IO.File]::WriteAllText($changed, 'изменён')
    Expect-Failure { Assert-ProjectManifest $project } '*Нарушена целостность*'
    [IO.File]::WriteAllText($changed, 'учебный файл source/тестовый файл.txt')
    $files['../escape'] = ('a' * 64)
    $document | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $manifestPath -Encoding UTF8
    Expect-Failure { Assert-ProjectManifest $project } '*Недопустимый путь*'
    $files.Remove('../escape')
    $document | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $manifestPath -Encoding UTF8

    # Подтверждение, что отказ манифеста наступает раньше выбора Python.
    $script:probeCalls = 0
    function Find-InstalledPython { $script:probeCalls++; return 'unused mock' }
    [IO.File]::WriteAllText($changed, 'повреждён')
    Expect-Failure { Invoke-GuildBootstrap -Root $project -Arguments @('--bootstrap-only') } '*Нарушена целостность*'
    Require ($script:probeCalls -eq 0) 'Не запускать Python до проверки поставки'
    [IO.File]::WriteAllText($changed, 'учебный файл source/тестовый файл.txt')
    if ($env:GUILD_BOOTSTRAP_TEST_PYTHON) {
        # Реальный Python процесса теста: проверяем диагностический протокол и
        # передачу аргументов/кода возврата через bootstrap, никаких установок.
        Require ([bool](Get-PythonVersion $env:GUILD_BOOTSTRAP_TEST_PYTHON)) 'Реальная проба Python стандартной библиотеки'
        $fixtureScript = Join-Path $project 'wizard.py'
        $fixtureCode = @'
import json, os, sys
from pathlib import Path
Path(__file__).with_name('received.json').write_text(json.dumps(sys.argv[1:]))
Path(__file__).with_name('received_path.txt').write_text(os.environ['PATH'])
Path(__file__).with_name('received_require_node.txt').write_text(os.environ.get('GUILD_REQUIRE_NODE', ''))
print('NATIVE_WIZARD_OUTPUT')
sys.exit(7)
'@
        [IO.File]::WriteAllText($fixtureScript, $fixtureCode)
        $files['wizard.py'] = (Get-FileHash -LiteralPath $fixtureScript -Algorithm SHA256).Hash
        $document | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $manifestPath -Encoding UTF8
        function Find-InstalledPython { return $env:GUILD_BOOTSTRAP_TEST_PYTHON }
        $previousRequiredNode = $env:GUILD_REQUIRE_NODE
        $env:GUILD_REQUIRE_NODE = 'fixture-parent'
        Invoke-GuildBootstrap -Root $project -Arguments @('--offline','--part6','--check-only')
        Require ($script:BootstrapExitCode -eq 7) 'Код выхода native процесса передан без подмены'
        $received = Get-Content -LiteralPath (Join-Path $project 'received.json') -Raw | ConvertFrom-Json
        Require (($received -join ' ') -eq '--part6 --check-only') 'Native процесс получил ожидаемые аргументы'
        Require (([IO.File]::ReadAllText((Join-Path $project 'received_require_node.txt'))) -eq '') 'Обычный запуск не требует необязательный Node'
        Require ($env:GUILD_REQUIRE_NODE -ceq 'fixture-parent') 'Требование Node родителя восстановлено'
        if ($env:GUILD_BOOTSTRAP_TEST_NODE) {
            Require ([bool](Get-NodeVersion $env:GUILD_BOOTSTRAP_TEST_NODE)) 'Реальная проба Node.js'
            function Find-InstalledNode { return $env:GUILD_BOOTSTRAP_TEST_NODE }
            $pathBefore = $env:PATH
            Invoke-GuildBootstrap -Root $project -Arguments @('--offline','--dev-tools','--check-only')
            Require ($script:BootstrapExitCode -eq 7) 'Developer-проверка сохранила код выхода'
            $childPath = Get-Content -LiteralPath (Join-Path $project 'received_path.txt') -Raw
            $prefix = (Split-Path -Parent $env:GUILD_BOOTSTRAP_TEST_NODE) + [IO.Path]::PathSeparator
            Require ($childPath.StartsWith($prefix)) 'Node доступен дочернему процессу'
            Require ($env:PATH -ceq $pathBefore) 'PATH родителя восстановлен'
            Require (([IO.File]::ReadAllText((Join-Path $project 'received_require_node.txt'))) -eq '1') 'Developer-проверка требует Node в дочернем процессе'
            Require ($env:GUILD_REQUIRE_NODE -ceq 'fixture-parent') 'Требование Node родителя восстановлено после developer-проверки'
            Invoke-GuildBootstrap -Root $project -Arguments @('--offline','--dev-tools','--bootstrap-only')
            Require ($script:BootstrapExitCode -eq 0 -and $env:PATH -ceq $pathBefore -and $env:GUILD_REQUIRE_NODE -ceq 'fixture-parent') 'Только подготовка Node не запускает wizard и восстанавливает PATH и требование Node'
        }
        if ($null -eq $previousRequiredNode) { Remove-Item -LiteralPath Env:GUILD_REQUIRE_NODE -ErrorAction SilentlyContinue }
        else { $env:GUILD_REQUIRE_NODE = $previousRequiredNode }

    }

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zipSource = Join-Path $temp 'zip source'
    [void][IO.Directory]::CreateDirectory((Join-Path $zipSource 'Lib'))
    [IO.File]::WriteAllText((Join-Path $zipSource 'python.exe'), 'FAKE-NOT-EXECUTABLE')
    [IO.File]::WriteAllText((Join-Path $zipSource 'Lib/данные.txt'), 'ABC')
    $download = Join-Path $temp 'fixture.zip'
    [IO.Compression.ZipFile]::CreateFromDirectory($zipSource, $download)
    $sha = (Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash
    Require (Test-ArchiveHash $download $sha) 'Верный SHA'
    Require (-not (Test-ArchiveHash $download ('0' * 64))) 'Отказ другого SHA'
    Assert-RuntimeMatchesArchive $zipSource $download
    $runtimeFile = Join-Path $zipSource 'Lib/данные.txt'
    [IO.File]::WriteAllText($runtimeFile, 'DEF')
    Expect-Failure { Assert-RuntimeMatchesArchive $zipSource $download } '*файл изменён*'
    [IO.File]::WriteAllText($runtimeFile, 'ABC')
    $extra = Join-Path $zipSource 'unknown.txt'
    [IO.File]::WriteAllText($extra, 'X')
    Expect-Failure { Assert-RuntimeMatchesArchive $zipSource $download } '*лишние файлы*'
    Remove-Item -LiteralPath $extra

    $cacheProject = Join-Path $temp 'офлайн проект'
    $downloads = Join-Path $cacheProject '.guild-runtime/downloads'
    [void][IO.Directory]::CreateDirectory($downloads)
    $pin = [pscustomobject]@{Version='fixture'; Architecture='amd64'; Filename='fixture.zip'; Url='https://www.python.org/never-download.zip'; Sha256=$sha}
    Expect-Failure { Get-VerifiedArchive $pin $downloads $true } '*скачивание запрещено*'
    # Даже старый вызов без offline не имеет права выходить в сеть.
    function Invoke-WebRequest { throw 'UNEXPECTED NETWORK ACCESS' }
    Expect-Failure { Get-VerifiedArchive $pin $downloads $false } '*скачивание запрещено*'
    Expect-Failure { Get-VerifiedArchive $pin $downloads $false 'Node.js' } '*nodejs.org*'
    $cachedArchive = Join-Path $downloads $pin.Filename
    [IO.File]::WriteAllText($cachedArchive, 'bad archive')
    Expect-Failure { Get-VerifiedArchive $pin $downloads $true } '*SHA-256 архива в кэше не совпадает*'
    Require ((Get-Content -LiteralPath $cachedArchive -Raw) -eq 'bad archive') 'Не удаляем повреждённый архив пользователя'
    [IO.File]::Copy($download, $cachedArchive, $true)
    Require ((Get-VerifiedArchive $pin $downloads $true) -eq $cachedArchive) 'Повтор использует проверенный кэш'
    # Моделируется только успешная диагностика fake runtime, не системный Python.
    function Get-PythonVersion([string]$Path) { if ([IO.File]::Exists($Path)) { return 'fixture' } return $null }
    $exe = Ensure-PrivatePython $cacheProject $pin $true
    Require ([IO.File]::Exists($exe)) 'Извлечение завершено'
    Require ((Ensure-PrivatePython $cacheProject $pin $true) -eq $exe) 'Повтор не перезаписывает готовую среду'
    [IO.File]::WriteAllText($exe, 'BROKEN')
    Expect-Failure { Ensure-PrivatePython $cacheProject $pin $true } '*кэш Python повреждён*'
    Require ((Get-Content -LiteralPath $exe -Raw) -eq 'BROKEN') 'Изменённый runtime сохранён для диагностики, не выполнен'

    $nodeDir = Join-Path $cacheProject '.guild-runtime/node-fixture-amd64'
    [void][IO.Directory]::CreateDirectory($nodeDir)
    $nodeExe = Join-Path $nodeDir 'node.exe'
    [IO.File]::WriteAllText($nodeExe, 'FAKE-NODE-NOT-EXECUTABLE')
    $nodeSha = (Get-FileHash -LiteralPath $nodeExe -Algorithm SHA256).Hash
    $nodePin = [pscustomobject]@{Version='fixture'; Architecture='amd64'; Filename='node.exe'; Url='https://nodejs.org/never-download.exe'; Sha256=$nodeSha}
    $script:nodeProbeCalls = 0
    function Get-NodeVersion([string]$Path) { $script:nodeProbeCalls++; if ([IO.File]::Exists($Path)) { return 'fixture' } return $null }
    Require ((Ensure-PrivateNode $cacheProject $nodePin $true) -eq $nodeExe) 'Офлайн-кэш Node принят после SHA'
    Require ((Ensure-PrivateNode $cacheProject $nodePin $true) -eq $nodeExe) 'Повтор Node без скачивания'
    Require ($script:nodeProbeCalls -eq 2) 'Обе проверки выполнили только mock-пробу'
    [IO.File]::WriteAllText($nodeExe, 'BROKEN-NODE')
    Expect-Failure { Ensure-PrivateNode $cacheProject $nodePin $true } '*SHA-256 архива в кэше не совпадает*'
    Require ($script:nodeProbeCalls -eq 2) 'Node с неверным SHA не запускается'
    Require ((Get-Content -LiteralPath $nodeExe -Raw) -eq 'BROKEN-NODE') 'Повреждённый бинарник не перезаписан'

    Write-Output 'GUILD_BOOTSTRAP_SELFTEST_OK'
} finally { Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue }
