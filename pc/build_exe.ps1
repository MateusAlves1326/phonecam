# Gera ..\dist\PhoneCam.exe (programa com janela, sem precisar de Python no PC de quem usa).
# Uso: na pasta pc, rode  .\build_exe.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
python -m pip install --quiet pyinstaller -r requirements.txt
if ($LASTEXITCODE) { throw "pip falhou" }
python -m PyInstaller --noconfirm --onefile --windowed --name PhoneCam `
    --add-data "$PSScriptRoot\models\humanseg.onnx;models" `
    --collect-all _sounddevice_data `
    --distpath ..\dist --workpath ..\build\pyinstaller --specpath ..\build `
    app.py
if ($LASTEXITCODE) { throw "PyInstaller falhou" }
Write-Host "Pronto: ..\dist\PhoneCam.exe"
