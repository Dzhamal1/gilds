# Windows PowerShell 5.1+; выполняется из доверенного учебного комплекта.
# Ничего не устанавливает для других приложений, не меняет реестр/PATH.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
# Расположение bootstrap отдельно от корня комплекта; запуск не зависит от cwd.
$script:ProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))

function Assert-PlainItem([string]$Path, [switch]$Directory) {
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw "Символическая ссылка или точка перенаправления недопустима: $Path"
    }
    if ([bool]$item.PSIsContainer -ne [bool]$Directory) {
        throw "Неожиданный тип элемента: $Path"
    }
}

function Resolve-RelativeFile([string]$Root, [string]$Name) {
    # Запрещены выход за корень, альтернативные потоки NTFS и неоднозначные имена.
    $name = $Name.Replace('\', '/')
    if (-not $name -or $name.StartsWith('/') -or $name.Contains(':')) { throw "Недопустимый путь: $Name" }
    $path = $Root
    foreach ($segment in $name.Split('/')) {
        if (-not $segment -or $segment -in @('.', '..') -or $segment.EndsWith('.') -or $segment.EndsWith(' ')) {
            throw "Недопустимый путь: $Name"
        }
        $path = Join-Path $path $segment
    }
    return [IO.Path]::GetFullPath($path)
}

function Assert-ProjectManifest([string]$Root) {
    Assert-PlainItem $Root -Directory
    $manifestPath = Join-Path $Root 'manifest.json'
    Assert-PlainItem $manifestPath
    $manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $properties = @($manifest.files.PSObject.Properties)
    if (-not $properties.Count) { throw 'Пустой манифест поставки.' }
    $names = @($properties | ForEach-Object { $_.Name })
    $profileProperty = $manifest.PSObject.Properties['profile']
    $profile = if ($null -eq $profileProperty) { 'developer' } else { $profileProperty.Value }
    if ($profile -cnotin @('developer','worker')) { throw 'Неизвестный профиль комплекта.' }
    $requiredFiles = @('wizard.py', 'source/layout.py', 'tools/bootstrap/bootstrap_dependencies.json', 'tools/bootstrap/bootstrap_windows.ps1', 'START_WINDOWS.cmd')
    if ($profile -ceq 'worker') {
        $requiredFiles += @('README.md', 'tools/worker_verify.py', 'source/config/roles.json', 'source/config/schema.json', 'source/frontend/assets.json', 'source/core/app.py', 'source/core/portal.py', 'source/core/suite.py', 'source/modules/launchers/part13_launch.py', 'data/reference13/snapshot_manifest.json')
        foreach ($developerPath in @('tests','documents','.git','install.py','start.sh','source/pilot.py','source/frontend/legacy','tools/verify_install.py','tools/build_local_release.py','tools/build_worker_package.py','tools/extended_check.py','tools/part15_acceptance.py','tools/maintenance')) {
            if (Test-Path -LiteralPath (Resolve-RelativeFile $Root $developerPath)) { throw 'Распакуйте пакет worker отдельно от комплекта разработчика.' }
        }
        foreach ($name in $names) {
            if ($name -match '^source/frontend/legacy/') { throw 'Исторический интерфейс не входит в worker.' }
            if ($requiredFiles -cnotcontains $name -and $name -cnotmatch '^source/(core|modules|config|frontend)/.+\.(py|json|js|css|html|txt|woff2)$' -and $name -cnotmatch '^data/reference13/.+\.(json|pdf)$') { throw 'Некорректный состав пакета worker.' }
        }
    } else {
        $requiredFiles += @('install.py', 'source/pilot.py', 'tests/run.py', 'tools/verify_install.py')
    }
    foreach ($required in $requiredFiles) {
        if ($names -cnotcontains $required) { throw "В манифесте отсутствует обязательный файл: $required" }
    }
    $directories = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($file in $properties) {
        if ([string]$file.Value -notmatch '^[0-9a-fA-F]{64}$') { throw "Некорректный SHA-256: $($file.Name)" }
        $path = Resolve-RelativeFile $Root $file.Name
        $parent = Split-Path -Parent $path
        # Не следуем через подменённый каталог, даже если его файл имеет нужный хэш.
        while ($parent -ne $Root) {
            if ($directories.Add($parent)) { Assert-PlainItem $parent -Directory }
            $next = Split-Path -Parent $parent
            if ($next -eq $parent -or -not $next) { throw "Путь вне комплекта: $($file.Name)" }
            $parent = $next
        }
        Assert-PlainItem $path
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ine [string]$file.Value) {
            throw "Нарушена целостность: $($file.Name)"
        }
    }
    Write-Host "Целостность поставки перед запуском: $($properties.Count) файлов OK (профиль $profile)."
    return $profile
}

function Resolve-LaunchArguments([string[]]$Arguments = @(), [string]$Profile = 'developer') {
    $wizard = [Collections.Generic.List[string]]::new()
    $offline = $false
    $only = $false
    $devTools = $false
    $legacy = $false
    $modes = 0
    foreach ($arg in $Arguments) {
        switch -Exact ($arg) {
            '--offline' { $offline = $true }
            '--bootstrap-only' { $only = $true }
            '--dev-tools' { $devTools = $true }
            '--part1' { $legacy = $true; $modes++ }
            default {
                if ($arg -match '^--part(?:[2-9]|1[0-3])$') { $modes++ }
                $wizard.Add($arg)
            }
        }
    }
    if ($modes -gt 1) { throw 'Выберите только один режим (--part1 … --part13).' }
    if ($Profile -ceq 'worker' -and ($devTools -or $legacy -or $wizard.Contains('--menu') -or ($modes -gt 0 -and -not $wizard.Contains('--part13')))) {
        throw 'Комплект worker предназначен для --part13; режимы разработчика и --dev-tools недоступны.'
    }
    if (-not $legacy -and $modes -eq 0 -and -not $wizard.Contains('--menu') -and -not $wizard.Contains('--help') -and -not $wizard.Contains('-h')) {
        $wizard.Insert(0, '--part13')
    }
    return [pscustomobject]@{ Wizard = $wizard.ToArray(); Offline = $offline; Only = $only; DevTools = $devTools }
}

function Get-NativeArchitecture {
    # Учитываем архитектуру Windows, даже если PowerShell запущен через эмуляцию.
    $arch = $null
    try { $arch = [string][Runtime.InteropServices.RuntimeInformation]::OSArchitecture } catch { }
    if (-not $arch) { $arch = $env:PROCESSOR_ARCHITEW6432 }
    if (-not $arch) { $arch = $env:PROCESSOR_ARCHITECTURE }
    switch ($arch.ToUpperInvariant()) {
        { $_ -in @('X64', 'AMD64') } { return 'amd64' }
        { $_ -in @('X86', 'I386') } { return 'win32' }
        'ARM64' { return 'arm64' }
        default { throw "Неподдерживаемая архитектура Windows: $arch" }
    }
}

function Get-RuntimePin([string]$Root, [string]$Architecture) {
    $lock = Get-Content -LiteralPath (Resolve-RelativeFile $Root 'tools/bootstrap/bootstrap_dependencies.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $version = [string]$lock.python.version
    if ($Architecture -notin @('amd64', 'win32', 'arm64') -or $version -notmatch '^3\.\d+\.\d+$') { throw 'Неизвестная версия или архитектура Python.' }
    $package = $lock.python.packages.PSObject.Properties[$Architecture].Value
    $filename = "python-$version-$Architecture.zip"
    $url = "https://www.python.org/ftp/python/$version/$filename"
    if ($package.filename -cne $filename -or $package.url -cne $url -or $package.sha256 -notmatch '^[0-9a-fA-F]{64}$') {
        throw 'Некорректно закреплённый официальный пакет Python.'
    }
    return [pscustomobject]@{ Version = $version; Architecture = $Architecture; Filename = $filename; Url = $url; Sha256 = ([string]$package.sha256).ToLowerInvariant() }
}

function Get-NodePin([string]$Root, [string]$Architecture) {
    $lock = Get-Content -LiteralPath (Resolve-RelativeFile $Root 'tools/bootstrap/bootstrap_dependencies.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $version = [string]$lock.node.version
    $target = @{amd64='x64'; win32='x86'; arm64='arm64'}[$Architecture]
    if (-not $target -or $version -notmatch '^\d+\.\d+\.\d+$') { throw 'Неизвестная версия или архитектура Node.js.' }
    $package = $lock.node.packages.PSObject.Properties[$Architecture].Value
    $url = "https://nodejs.org/dist/v$version/win-$target/node.exe"
    if ($package.filename -cne 'node.exe' -or $package.url -cne $url -or $package.sha256 -notmatch '^[0-9a-fA-F]{64}$') {
        throw 'Некорректно закреплённый официальный пакет Node.js.'
    }
    return [pscustomobject]@{Version=$version; Architecture=$Architecture; Filename='node.exe'; Url=$url; Sha256=([string]$package.sha256).ToLowerInvariant()}
}

function Test-PythonAliasPath([string]$Path) {
    if (-not $env:LOCALAPPDATA) { return $false }
    $full = [IO.Path]::GetFullPath($Path)
    foreach ($directory in @('Microsoft/WindowsApps', 'Python/bin')) {
        $prefix = [IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA $directory)) + [IO.Path]::DirectorySeparatorChar
        if ($full.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { return $true }
    }
    return $false
}

function Get-InstalledPythonCandidates {
    # Не запускаем py/python из WindowsApps или shim менеджера: они могут установить
    # интерпретатор сами. Ищем действительные python.exe, включая PEP 514 и менеджер.
    if ($env:VIRTUAL_ENV) { Join-Path $env:VIRTUAL_ENV 'Scripts/python.exe' }
    foreach ($cmd in @(Get-Command python.exe -CommandType Application -All -ErrorAction SilentlyContinue)) {
        if ($cmd.Source -and -not (Test-PythonAliasPath $cmd.Source)) { $cmd.Source }
    }
    if ($env:LOCALAPPDATA) {
        foreach ($location in @(
            @{ Directory = (Join-Path $env:LOCALAPPDATA 'Python'); Pattern = 'pythoncore-*' },
            @{ Directory = (Join-Path $env:LOCALAPPDATA 'Programs/Python'); Pattern = 'Python*' }
        )) {
            foreach ($folder in @(Get-ChildItem -LiteralPath $location.Directory -Directory -Filter $location.Pattern -ErrorAction SilentlyContinue)) {
                Join-Path $folder.FullName 'python.exe'
            }
        }
    }
    foreach ($root in @('HKCU:\SOFTWARE\Python', 'HKLM:\SOFTWARE\Python', 'HKLM:\SOFTWARE\WOW6432Node\Python')) {
        foreach ($company in @(Get-ChildItem -LiteralPath $root -ErrorAction SilentlyContinue)) {
            foreach ($tag in @(Get-ChildItem -LiteralPath $company.PSPath -ErrorAction SilentlyContinue)) {
                $key = Get-Item -LiteralPath (Join-Path $tag.PSPath 'InstallPath') -ErrorAction SilentlyContinue
                if (-not $key) { continue }
                $exe = $key.GetValue('ExecutablePath')
                if ($exe) { [Environment]::ExpandEnvironmentVariables(([string]$exe).Trim('"')) }
                elseif ($key.GetValue('')) { Join-Path ([Environment]::ExpandEnvironmentVariables([string]$key.GetValue(''))) 'python.exe' }
            }
        }
    }
}

function Invoke-ExecutableProbe([string]$Path, [string]$Arguments, [string]$Pattern) {
    $process = $null
    try {
        if (-not [IO.Path]::IsPathRooted($Path) -or -not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
        if (Test-PythonAliasPath $Path) { return $null }
        Assert-PlainItem $Path
        if ((Get-Item -LiteralPath $Path -Force).Length -eq 0) { return $null }
        $info = [Diagnostics.ProcessStartInfo]::new()
        $info.FileName = $Path
        $info.Arguments = $Arguments
        $info.UseShellExecute = $false
        $info.CreateNoWindow = $true
        $info.RedirectStandardOutput = $true
        $info.RedirectStandardError = $true
        $process = [Diagnostics.Process]::Start($info)
        $out = $process.StandardOutput.ReadToEndAsync()
        $err = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit(15000)) { $process.Kill(); $process.WaitForExit(2000) | Out-Null; return $null }
        if ($process.ExitCode -eq 0 -and $out.Result.Trim() -match $Pattern) { return $Matches[1] }
        return $null
    } catch { return $null }
    finally { if ($null -ne $process) { $process.Dispose() } }
}

function Get-PythonVersion([string]$Path) {
    # Проверяем не только версию: нужна стандартная библиотека, SQLite JSON и TLS.
    # -I ограждает пробу от PYTHONPATH, -B не изменяет существующую установку.
    $probe = "import sys,sqlite3,ssl,hashlib,hmac,zipfile,zlib,unittest,subprocess,threading,webbrowser,csv,decimal,urllib.request; assert sys.version_info[0] == 3 and sys.version_info[:2] >= (3,10); assert sqlite3.connect(':memory:').execute('SELECT count(*) FROM json_each(?)', ('[1]',)).fetchone() == (1,); assert hashlib.sha256(b'guild').digest(); print('GUILD-PYTHON-OK '+'.'.join(map(str,sys.version_info[:3])))"
    $detected = Invoke-ExecutableProbe $Path ('-B -I -c "' + $probe + '"') '^GUILD-PYTHON-OK (3\.\d+\.\d+)$'
    if ($detected -and [version]$detected -ge [version]'3.10') { return $detected }
    return $null
}

function Get-NodeVersion([string]$Path) {
    $detected = Invoke-ExecutableProbe $Path '--version' '^v(\d+\.\d+\.\d+)$'
    if ($detected -and [version]$detected -ge [version]'18.0.0') { return $detected }
    return $null
}

function Find-InstalledNode {
    foreach ($cmd in @(Get-Command node.exe -CommandType Application -All -ErrorAction SilentlyContinue)) {
        if ($cmd.Source -and (Get-NodeVersion $cmd.Source)) { return $cmd.Source }
    }
    return $null
}

function Find-InstalledPython {
    foreach ($path in @(Get-InstalledPythonCandidates | Where-Object { $_ } | Select-Object -Unique)) {
        if (Get-PythonVersion $path) { return $path }
    }
    return $null
}

function Test-ArchiveHash([string]$Path, [string]$Expected) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    Assert-PlainItem $Path
    return ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ieq $Expected)
}

function Get-VerifiedArchive($Pin, [string]$Downloads, [bool]$Offline, [string]$Label = 'Python') {
    $archive = Join-Path $Downloads $Pin.Filename
    if (Test-Path -LiteralPath $archive) {
        if (Test-ArchiveHash $archive $Pin.Sha256) { return $archive }
        throw "SHA-256 архива в кэше не совпадает. Переместите повреждённый файл и повторите: $archive"
    }
    if ($Offline) { throw "Скачивание запрещено (--offline). Скопируйте официальный файл в $archive : $($Pin.Url)" }
    Write-Host "Загружается $Label $($Pin.Version) ($($Pin.Architecture)) из закреплённого официального источника."
    $temporary = Join-Path $Downloads ('download-' + [guid]::NewGuid().ToString('N') + '.partial')
    try {
        # Системный прокси поддерживается Windows PowerShell; HTTPS_PROXY можно
        # задать без пароля. Не отключаем проверку TLS и не следуем перенаправлению.
        $options = @{ Uri = $Pin.Url; OutFile = $temporary; UseBasicParsing = $true; TimeoutSec = 300; MaximumRedirection = 0; ErrorAction = 'Stop' }
        if ($env:HTTPS_PROXY) {
            try { $proxy = [uri]$env:HTTPS_PROXY } catch { throw 'HTTPS_PROXY задан неверно.' }
            if (-not $proxy.IsAbsoluteUri -or $proxy.Scheme -notin @('http','https') -or $proxy.UserInfo) { throw 'Настройте HTTPS_PROXY без логина/пароля или используйте системный прокси.' }
            $options.Proxy = $proxy
        }
        $oldTls = [Net.ServicePointManager]::SecurityProtocol
        try {
            [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
            Invoke-WebRequest @options | Out-Null
        } catch { throw "Не удалось скачать $Label. Проверьте интернет, прокси и официальный сайт; можно положить файл вручную: $archive" }
        finally { [Net.ServicePointManager]::SecurityProtocol = $oldTls }
        if (-not (Test-ArchiveHash $temporary $Pin.Sha256)) { throw 'SHA-256 скачанного файла не совпадает. Установка остановлена; не обходите проверку.' }
        [IO.File]::Move($temporary, $archive)
        return $archive
    } finally {
        if (Test-Path -LiteralPath $temporary -PathType Leaf) { Remove-Item -LiteralPath $temporary -Force -ErrorAction SilentlyContinue }
    }
}

function Get-PlainFiles([string]$Root) {
    Assert-PlainItem $Root -Directory
    $stack = [Collections.Generic.Stack[string]]::new()
    $stack.Push($Root)
    while ($stack.Count) {
        $folder = $stack.Pop()
        foreach ($directory in [IO.Directory]::EnumerateDirectories($folder)) {
            if ([IO.File]::GetAttributes($directory) -band [IO.FileAttributes]::ReparsePoint) { throw "Точка перенаправления в среде Python: $directory" }
            $stack.Push($directory)
        }
        foreach ($file in [IO.Directory]::EnumerateFiles($folder)) {
            if ([IO.File]::GetAttributes($file) -band [IO.FileAttributes]::ReparsePoint) { throw "Ссылка в среде Python: $file" }
            [IO.Path]::GetFullPath($file)
        }
    }
}

function Assert-RuntimeMatchesArchive([string]$Runtime, [string]$Archive) {
    # ZIP уже сверён с опубликованным SHA-256. Сверяем и распакованные файлы,
    # чтобы повреждённый или подменённый локальный runtime не был запущен.
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $actual = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($name in @(Get-PlainFiles $Runtime)) { [void]$actual.Add($name) }
    $zip = [IO.Compression.ZipFile]::OpenRead($Archive)
    $hash = [Security.Cryptography.SHA256]::Create()
    try {
        foreach ($entry in $zip.Entries) {
            if (-not $entry.Name) { continue }
            $path = Resolve-RelativeFile $Runtime $entry.FullName
            if (-not $actual.Remove($path) -or ([IO.FileInfo]::new($path)).Length -ne $entry.Length) {
                throw "Извлечённый файл отсутствует или изменён: $($entry.FullName)"
            }
            $expected = $entry.Open()
            try { $expectedDigest = [BitConverter]::ToString($hash.ComputeHash($expected)) } finally { $expected.Dispose() }
            $file = [IO.File]::OpenRead($path)
            try { $digest = [BitConverter]::ToString($hash.ComputeHash($file)) } finally { $file.Dispose() }
            if ($digest -cne $expectedDigest) { throw "Извлечённый файл изменён: $($entry.FullName)" }
        }
        if ($actual.Count) { throw 'В локальной среде Python найдены лишние файлы.' }
    } finally { $hash.Dispose(); $zip.Dispose() }
}

function Open-InstallCacheLock([string]$Cache) {
    [void][IO.Directory]::CreateDirectory($Cache)
    Assert-PlainItem $Cache -Directory
    $lockPath = Join-Path $Cache 'install.lock'
    if (Test-Path -LiteralPath $lockPath) { Assert-PlainItem $lockPath }
    # Открытый файловый дескриптор, а не само наличие файла, защищает установку;
    # после Ctrl+C или аварийного завершения можно безопасно повторить запуск.
    try { return [IO.File]::Open($lockPath, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None) }
    catch { throw 'Другой запуск уже устанавливает компоненты, либо кэш закрыт для записи. Повторите после завершения.' }
}

function Ensure-PrivatePython([string]$Root, $Pin, [bool]$Offline) {
    $cache = Join-Path $Root '.guild-runtime'
    $mutex = Open-InstallCacheLock $cache
    try {
        $downloads = Join-Path $cache 'downloads'
        [void][IO.Directory]::CreateDirectory($downloads)
        Assert-PlainItem $downloads -Directory
        $archive = Get-VerifiedArchive $Pin $downloads $Offline
        $runtime = Join-Path $cache "python-$($Pin.Version)-$($Pin.Architecture)"
        $exe = Join-Path $runtime 'python.exe'
        if (Test-Path -LiteralPath $runtime) {
            Assert-PlainItem $runtime -Directory
            # При повреждении не перезаписываем неизвестные файлы. Сохраните старый
            # каталог под другим именем, тогда следующий запуск извлечёт чистый ZIP.
            try { Assert-RuntimeMatchesArchive $runtime $archive }
            catch { throw "Кэш Python повреждён или изменён. Переместите каталог $runtime и повторите запуск. Учебная база не затронута." }
            if ((Get-PythonVersion $exe) -ne $Pin.Version) { throw "Локальный Python не прошёл диагностику: $runtime" }
            return $exe
        }
        $stage = Join-Path $cache ('extract-' + [guid]::NewGuid().ToString('N'))
        try {
            Write-Host 'Распаковка и сверка локальной среды Python (без системной регистрации)...'
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            [IO.Compression.ZipFile]::ExtractToDirectory($archive, $stage)
            Assert-RuntimeMatchesArchive $stage $archive
            if ((Get-PythonVersion (Join-Path $stage 'python.exe')) -ne $Pin.Version) {
                throw 'Скачанный Python не запускается или не содержит нужной стандартной библиотеки. Проверьте архитектуру Windows и системные компоненты.'
            }
            [IO.Directory]::Move($stage, $runtime)
            return $exe
        } finally {
            # Удаляем исключительно созданный нами временный каталог, не базу/кэш версии.
            if (Test-Path -LiteralPath $stage -PathType Container) { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }
        }
    } finally { $mutex.Dispose() }
}

function Ensure-PrivateNode([string]$Root, $Pin, [bool]$Offline) {
    # Официальный standalone node.exe достаточен для DOM-тестов: npm, пакетный
    # менеджер и сторонние модули для синтетического браузера не нужны.
    $cache = Join-Path $Root '.guild-runtime'
    $mutex = Open-InstallCacheLock $cache
    try {
        $runtime = Join-Path $cache "node-$($Pin.Version)-$($Pin.Architecture)"
        [void][IO.Directory]::CreateDirectory($runtime)
        Assert-PlainItem $runtime -Directory
        $exe = Get-VerifiedArchive $Pin $runtime $Offline 'Node.js'
        if ((Get-NodeVersion $exe) -ne $Pin.Version) { throw "Проверенный Node.js не прошёл диагностику: $runtime" }
        return $exe
    } finally { $mutex.Dispose() }
}

function Invoke-GuildBootstrap([string]$Root, [string[]]$Arguments = @()) {
    $root = [IO.Path]::GetFullPath($Root)
    $profile = Assert-ProjectManifest $root
    $launch = Resolve-LaunchArguments $Arguments $profile
    # Установка и запуск не используют случайные внешние Python-пакеты из окружения.
    foreach ($name in @('PYTHONHOME','PYTHONPATH','PYTHONSTARTUP','PYTHONUSERBASE','PYTHONOPTIMIZE','PYTHONSAFEPATH','NODE_OPTIONS','NODE_PATH','NODE_V8_COVERAGE')) {
        Remove-Item -LiteralPath "Env:$name" -ErrorAction SilentlyContinue
    }
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    $env:PYTHONNOUSERSITE = '1'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $env:PYTHONUNBUFFERED = '1'
    $env:PYTHON_COLORS = '0'
    $python = Find-InstalledPython
    if (-not $python) {
        $pin = Get-RuntimePin $root (Get-NativeArchitecture)
        $python = Ensure-PrivatePython $root $pin $launch.Offline
    }
    $version = Get-PythonVersion $python
    if (-not $version) { throw 'Подходящий Python не прошёл повторную диагностику.' }
    Write-Host "Python $version : $python"
    Write-Host 'Обязательная стандартная библиотека проверена; внешние пакеты проекту не требуются.'
    # PATH меняется только в процессе bootstrap и его дочернем мастере,
    # затем восстанавливается. Обычный запуск никогда не скачивает Node.js.
    $oldPath = $env:PATH
    $oldRequireNode = $env:GUILD_REQUIRE_NODE
    try {
        if ($launch.DevTools) {
            $node = Find-InstalledNode
            if (-not $node) { $node = Ensure-PrivateNode $root (Get-NodePin $root (Get-NativeArchitecture)) $launch.Offline }
            $env:PATH = (Split-Path -Parent $node) + [IO.Path]::PathSeparator + $oldPath
            $env:GUILD_REQUIRE_NODE = '1'
            Write-Host "Node.js: $node (только для проверки DOM)"
        } else {
            Remove-Item -LiteralPath Env:GUILD_REQUIRE_NODE -ErrorAction SilentlyContinue
            if ($profile -ceq 'developer' -and -not (Find-InstalledNode)) {
                Write-Host 'Node.js 18+ не найден или не запускается: дополнительные DOM-тесты будут пропущены; для их выполнения добавьте --dev-tools --check-only.'
            }
        }
        if ($launch.Only) { $script:BootstrapExitCode = 0; return }
        $wizardArguments = $launch.Wizard
        Push-Location -LiteralPath $root
        try { & $python '-B' (Join-Path $root 'wizard.py') @wizardArguments; $script:BootstrapExitCode = $LASTEXITCODE }
        finally { Pop-Location }
    } finally {
        $env:PATH = $oldPath
        if ($null -eq $oldRequireNode) { Remove-Item -LiteralPath Env:GUILD_REQUIRE_NODE -ErrorAction SilentlyContinue }
        else { $env:GUILD_REQUIRE_NODE = $oldRequireNode }
    }

}

# Dot-source используется только автономным тестом функций: никаких загрузок.
if ($MyInvocation.InvocationName -ne '.') {
    try { Invoke-GuildBootstrap -Root $script:ProjectRoot -Arguments $args; exit $script:BootstrapExitCode }
    catch { Write-Host "Остановлено: $($_.Exception.Message)" -ForegroundColor Red; exit 1 }
}
