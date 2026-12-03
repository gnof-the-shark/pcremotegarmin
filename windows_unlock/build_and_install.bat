@echo off
setlocal
REM A executer dans "x64 Native Tools Command Prompt for VS 2022" en tant qu'Administrateur

cl /nologo /EHsc /O2 /DUNICODE /D_UNICODE /LD GarminUnlockProvider.cpp ^
   /link /DEF:GarminUnlockProvider.def /OUT:GarminUnlockProvider.dll ^
   shlwapi.lib secur32.lib advapi32.lib ole32.lib

if errorlevel 1 (
    echo ECHEC de compilation. Lancez ce script depuis "x64 Native Tools Command Prompt for VS" en Administrateur.
    exit /b 1
)

copy /Y GarminUnlockProvider.dll C:\Windows\System32\GarminUnlockProvider.dll
regsvr32 /s C:\Windows\System32\GarminUnlockProvider.dll
echo Installation reussie ! GarminUnlockProvider.dll est enregistre.
pause
