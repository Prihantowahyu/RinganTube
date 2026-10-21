@echo off
REM Membuat RinganTube.exe (satu file, tanpa jendela konsol)
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --onefile --windowed --name RinganTube app.py
echo.
echo Selesai. Hasil: dist\RinganTube.exe
pause
