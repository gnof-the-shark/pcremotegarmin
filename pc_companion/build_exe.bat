@echo off
setlocal
cd /d "%~dp0.."

python -m pip install --upgrade pyinstaller pyautogui pillow
python -m PyInstaller --noconfirm --onefile --windowed ^
  --name GarminPCRemote ^
  --add-data "windows_unlock\GarminUnlockProvider.dll;." ^
  --hidden-import PIL.ImageGrab ^
  --hidden-import pyautogui ^
  --hidden-import tkinter ^
  --exclude-module cv2 ^
  --exclude-module numpy ^
  --exclude-module scipy ^
  --exclude-module torch ^
  --exclude-module torchvision ^
  --exclude-module matplotlib ^
  --exclude-module pygame ^
  --exclude-module pandas ^
  --exclude-module IPython ^
  --exclude-module Xlib ^
  --exclude-module rubicon ^
  pc_companion\pc_remote_server.py

if errorlevel 1 (
  echo ECHEC compilation PyInstaller.
  exit /b 1
)

echo Build OK : dist\GarminPCRemote.exe
