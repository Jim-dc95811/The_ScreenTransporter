# Standalone Windows engineering build. No prior build artifact required.
$ErrorActionPreference = 'Stop'
$src = $PSScriptRoot
$root = Split-Path $src -Parent
$package = Join-Path $env:RUNNER_TEMP 'The Screen Transporter'
$system = Join-Path $package 'system'
$native = Join-Path $env:RUNNER_TEMP 'screen-transporter-native'
if (Test-Path $package) { throw 'Build destination must be fresh.' }
New-Item -ItemType Directory -Path $system -Force | Out-Null
cmake -S "$src/native" -B $native -G 'Visual Studio 17 2022' -A x64
if ($LASTEXITCODE) { throw 'Native helper configure failed' }
cmake --build $native --config Release --parallel 2
if ($LASTEXITCODE) { throw 'Native helper compilation failed' }
Copy-Item "$src/Start The Screen Transporter.bat" $package
foreach ($file in @('appliance.py','engine.py','lan.py','region_source.py','region_ui.py','region_audio.py','firewall_preflight.py','internet_security.py','webm_mse.py','README.md')) {
  Copy-Item "$src/$file" $system
}
Copy-Item "$root/LICENSE" "$system/LICENSE"
Copy-Item "$src/receiver" "$system/receiver" -Recurse
[IO.File]::WriteAllBytes("$system/receiver/filing-lady.webp",[Convert]::FromBase64String((Get-Content "$system/receiver/filing-lady.webp.b64" -Raw)))
Remove-Item "$system/receiver/filing-lady.webp.b64"
$pythonRoot = (python -c "import sys; print(sys.base_prefix)").Trim()
robocopy $pythonRoot "$system/python" /E /XD __pycache__ /XF '*.pyc' /NFL /NDL /NJH /NJS /NP
if ($LASTEXITCODE -ge 8) { throw 'Python staging failed' }
python -m pip install --disable-pip-version-check --target "$system/python/Lib/site-packages" Pillow==12.0.0 cryptography==50.0.0
if ($LASTEXITCODE) { throw 'Python dependency installation failed' }
$python = Join-Path $system 'python/python.exe'
& $python -c "import tkinter, PIL, cryptography; print(PIL.__version__, cryptography.__version__)"
if ($LASTEXITCODE) { throw 'Bundled Python unavailable' }
$ffRoot = Join-Path $env:ChocolateyInstall 'lib/ffmpeg/tools'
$ff = Get-ChildItem $ffRoot -Filter ffmpeg.exe -Recurse | Where-Object { $_.Length -gt 1000000 } | Select-Object -First 1
$fp = Get-ChildItem $ffRoot -Filter ffprobe.exe -Recurse | Where-Object { $_.Length -gt 1000000 } | Select-Object -First 1
if (!$ff -or !$fp) { throw 'Actual FFmpeg binaries missing' }
New-Item -ItemType Directory "$system/tools" -Force | Out-Null
Copy-Item $ff.FullName,$fp.FullName "$system/tools"
Get-ChildItem $ffRoot -Recurse -File | Where-Object { $_.Name -match '^(LICENSE|COPYING|README)' } | ForEach-Object { Copy-Item $_.FullName "$system/tools" -Force }
Copy-Item "$native/Release/region_audio.exe" "$system/tools/region_audio.exe"
$helperHash = (Get-FileHash "$system/tools/region_audio.exe" -Algorithm SHA256).Hash
& "$system/tools/ffmpeg.exe" -version
if ($LASTEXITCODE) {throw 'Bundled FFmpeg unavailable'}
$tests=@('test_engine.py','test_region.py','test_region_audio.py','test_firewall_preflight.py','single_window_smoke.py','firewall_windows_smoke.py','region_ui_smoke.py','region_smoke.py','region_audio_smoke.py')
foreach ($test in $tests) {Copy-Item "$src/$test" $system}
foreach ($test in $tests[0..7]) {
  & $python "$system/$test"
  if ($LASTEXITCODE) { throw "Windows validation failed: $test" }
}
try {
  Copy-Item "$native/Release/region_audio_fixture.exe" "$system/tools/region_audio.exe" -Force
  & $python "$system/region_audio_smoke.py" fixture
  if ($LASTEXITCODE) { throw 'Synthetic audio integration failed' }
} finally {
  Copy-Item "$native/Release/region_audio.exe" "$system/tools/region_audio.exe" -Force
}
if ((Get-FileHash "$system/tools/region_audio.exe" -Algorithm SHA256).Hash -ne $helperHash) { throw 'CI-only helper must not ship' }
$realLines = & $python "$system/region_audio_smoke.py" real
$code = $LASTEXITCODE
$realLines | Write-Host
if ($code) { throw 'Native endpoint validation failed' }
$realResult = $realLines | Where-Object { $_ -match '^REGION_NATIVE_LOOPBACK_(PASS|UNAVAILABLE)' } | Select-Object -First 1
if (!$realResult) { throw 'Missing endpoint validation result' }
foreach ($test in $tests) { Remove-Item "$system/$test" }
Remove-Item "$system/integration-smoke" -Recurse -Force
"WINDOWS_GATE=PASS: portable units, actual Windows region, single-window lifecycle, live shared-clock resync, read-only firewall, controlled audio fixtures. $realResult" | Set-Content "$system/WINDOWS_GATE.txt"
# A build inventory is useful for archive verification; no public binary release is made here.
Get-ChildItem $package -Recurse -File | Sort-Object FullName | ForEach-Object {
    $rel = $_.FullName.Substring($package.Length+1).Replace('\','/')
    "$((Get-FileHash -Algorithm SHA256 $_.FullName).Hash.ToLower())  $rel"
} | Set-Content "$system/SHA256SUMS.txt" -Encoding utf8
Write-Host "Standalone broadcaster Windows validation succeeded."

