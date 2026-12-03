@echo off
setlocal
cd /d "%~dp0.."

python -m pip install --upgrade pyinstaller pyautogui pillow pystray tuya-device-sharing-sdk qrcode gassist-text google-auth-oauthlib
python -m PyInstaller --noconfirm --onefile --windowed ^
  --name GarminPCRemote ^
  --paths pc_companion ^
  --add-data "windows_unlock\GarminUnlockProvider.dll;." ^
  --hidden-import PIL.ImageGrab ^
  --hidden-import pyautogui ^
  --hidden-import tkinter ^
  --hidden-import pystray ^
  --hidden-import smart_home ^
  --hidden-import tuya_sharing ^
  --hidden-import qrcode ^
  --hidden-import gassist_text ^
  --hidden-import google_auth_oauthlib ^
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
