# Build dist\Organizador.exe on your own PC (the release workflow does the same on GitHub).
#     .\scripts\build_exe.ps1
$ErrorActionPreference = "Stop"
python -m pip install --upgrade pip
python -m pip install . "pyinstaller>=6.10"
pyinstaller packaging/organizador.spec --noconfirm --clean

$check = Start-Process -FilePath "dist\Organizador.exe" -ArgumentList "--self-test" -Wait -PassThru
if ($check.ExitCode -ne 0) {
    Get-Content "$env:TEMP\organizador-selftest.log"
    throw "El autotest del .exe ha fallado"
}
Write-Host "Listo: dist\Organizador.exe ($([math]::Round((Get-Item dist\Organizador.exe).Length / 1MB)) MB)"
