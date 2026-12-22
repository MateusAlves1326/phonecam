# Gera ..\dist\PhoneCam.exe (programa com janela, sem precisar de Python no PC de quem usa).
# Uso: na pasta pc, rode  .\build_exe.ps1
# Usa o Python 3.14 (ambiente .venv), porque a webcam virtual (pyvirtualcam) ainda nao existe no 3.15.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    py -3.14 -m venv .venv
    if ($LASTEXITCODE) { throw "Instale o Python 3.14 (winget install Python.Python.3.14)" }
}
& $python -m pip install --quiet pyinstaller -r requirements.txt
if ($LASTEXITCODE) { throw "pip falhou" }
& $python -m PyInstaller --noconfirm --onefile --windowed --name PhoneCam `
    --add-data "$PSScriptRoot\models\humanseg.onnx;models" `
    --add-data "$PSScriptRoot\icon\phonecam.png;icon" `
    --icon "$PSScriptRoot\icon\phonecam.ico" `
    --collect-all _sounddevice_data `
    --distpath ..\dist --workpath ..\build\pyinstaller --specpath ..\build `
    app.py
if ($LASTEXITCODE) { throw "PyInstaller falhou" }
Write-Host "Pronto: ..\dist\PhoneCam.exe"
