# Vrai déverrouillage Windows avec la montre Garmin

Ce module ajoute un **Windows Credential Provider (`GarminUnlockProvider.dll`)** qui permet à `GarminPCRemote` de déverrouiller réellement votre session Windows (`Win + L`).

## Méthode rapide (avec `GarminPCRemote.exe`)

1. Lancez **`GarminPCRemote.exe`** (disponible dans les *Releases* GitHub).
2. Cliquez sur **Mot de passe Unlock (DPAPI)** pour enregistrer votre mot de passe Windows (chiffré localement avec votre clé DPAPI, jamais stocké en clair).
3. Cliquez sur **Installer DLL Unlock** et acceptez la demande Administrateur (UAC) pour copier et enregistrer `GarminUnlockProvider.dll` dans `C:\Windows\System32`.
4. Dans le configurateur Web (`http://localhost:8765/`), choisissez **Raccourci clavier** et mettez `real_unlock` ou `real_lock_toggle`.

---

## Méthode développeur (compiler depuis les sources C++)

### 1. Prérequis

- **Visual Studio 2022** ou **Build Tools for Visual Studio** (composant *Développement Desktop en C++*).

### 2. Compiler et installer le Credential Provider

1. Ouvrez **x64 Native Tools Command Prompt for VS 2022** **en tant qu'Administrateur**.
2. Allez dans le dossier `windows_unlock` et lancez :
   ```bat
   build_and_install.bat
   ```
   Cela compile `GarminUnlockProvider.dll`, le copie dans `C:\Windows\System32\` et l'enregistre avec `regsvr32`.

*(Pour désinstaller plus tard : `regsvr32 /u C:\Windows\System32\GarminUnlockProvider.dll`)*

### 3. Enregistrer votre mot de passe Windows (DPAPI)

```bat
python pc_companion/pc_remote_server.py --setup-unlock
```
