# Garmin PC Remote (`pcremotegarmin`)

Contrôlez votre PC Windows, vos **lampes Tuya Smart RGB** et votre **thermopompe Google Home** directement depuis votre montre Garmin Connect IQ !

- Jusqu'à **6 modes personnalisables** (*CODAGE*, *MUSIQUE*, *SPY*, etc.) avec jusqu'à **5 gros boutons par mode** et **30 emplacements de raccourcis PC**.
- **Mode `LAMPE RGB` (Tuya Smart)** : allumer/éteindre, régler la luminosité (`10%–100%`) et choisir parmi **8 couleurs** directement sur la montre.
- **Mode `THERMOPOMPE` (Google Home)** : allumer/éteindre, ajuster la température (`-1°C` / `+1°C`) et changer de mode (`CHAUD` / `FROID` / `AUTO`).
- **Visionneuse d'écran PC** sur la montre (`capture_screen`).
- **Accès à distance entre 2 Wi-Fi différents** en 1 clic depuis l'application Windows.

---

## 1. Installer l'application sur votre montre Garmin

1. Installez **PC Remote** depuis le **Garmin Connect IQ Store** sur votre montre compatible.
2. Assurez-vous que votre montre est connectée à votre téléphone via **Bluetooth** (et que le téléphone et le PC sont sur le **même réseau Wi-Fi / local** pour l'usage local).

---

## 2. Installer l'application compagnon Windows (`.exe`)

Aucune installation de Python n'est requise :

1. Rendez-vous dans l'onglet [**Releases**](https://github.com/gnof-the-shark/pcremotegarmin/releases/latest) et téléchargez **`GarminPCRemote.exe`**.
2. Lancez **`GarminPCRemote.exe`** (si Windows SmartScreen s'affiche, cliquez sur **Informations complémentaires** → **Exécuter quand même**).
3. Cliquez sur **Autoriser Pare-feu** pour ouvrir le port `8765` sur votre réseau local.
4. *(Optionnel)* Cliquez sur **Réduire dans la tray** (ou fermez la fenêtre avec `X`) pour laisser l'application tourner discrètement dans la zone de notification Windows en bas à droite, et cochez **Démarrer avec Windows** pour un lancement automatique.

> Vos paramètres sont sauvegardés automatiquement dans `%APPDATA%\GarminPCRemote\`.

---

## 3. Relier la montre au PC (même Wi-Fi / Bluetooth)

1. Dans **Garmin PC Remote**, cliquez sur **Copier URL locale** (ex. `http://192.168.1.42:8765`).
2. Sur votre téléphone : **Garmin Connect** → votre montre → **Activités et applications** → **PC Remote** → **Paramètres**.
3. Collez l'adresse dans **URL locale (Bluetooth/Maison)** et enregistrez.  
   *(Tout est aussi modifiable sur la montre en maintenant le bouton **Menu**.)*

---

## 4. Accès à distance entre deux Wi-Fi différents (Step-by-Step)

Pour contrôler votre PC quand la montre (ou votre téléphone) est sur un **autre Wi-Fi ou en 4G/5G**, la montre a besoin d'une URL **HTTPS**.

### Option A — En 1 clic dans l'app Windows (Recommandée, zéro compte)
1. Ouvrez **`GarminPCRemote.exe`** sur votre PC.
2. Cliquez sur **Activer accès à distance (2 Wi-Fi)**.
   - Si `cloudflared.exe` n'est pas encore présent, l'application le télécharge automatiquement (~35 Mo) dans `%APPDATA%\GarminPCRemote\`.
   - Si aucun **Code secret** n'est défini, l'application en génère un automatiquement pour protéger votre PC.
3. Une fois le tunnel démarré, une URL HTTPS apparaît (ex. `https://xxxx-yyyy.trycloudflare.com`). Cliquez sur **Copier** à côté de cette URL distante, puis sur **Copier code** pour votre Code secret.
4. Sur votre téléphone, ouvrez **Garmin Connect** → **PC Remote** → **Paramètres** :
   - Collez l'URL HTTPS dans **URL distante (Wi-Fi sans tel)** *(et éventuellement aussi dans **URL locale** si vous utilisez un iPhone qui bloque le HTTP local)*.
   - Collez le **Code secret** dans **Code secret (optionnel)**.
5. Enregistrez ! Désormais :
   - **Téléphone connecté en Bluetooth sur un autre réseau / 4G** : utilisez l'URL HTTPS ou l'URL locale selon votre configuration.
   - **Montre seule sur un autre Wi-Fi (sans téléphone)** : la montre bascule automatiquement sur le **Mode Sync Wi-Fi** vers **URL distante (Wi-Fi sans tel)**.

> **Astuce :** L'URL `trycloudflare.com` change à chaque redémarrage du tunnel. Pour une URL HTTPS qui ne change jamais, utilisez l'Option B ci-dessous.

### Option B — URL HTTPS permanente avec Tailscale Funnel
1. Installez [Tailscale](https://tailscale.com/download) sur votre PC et activez **Funnel** dans votre compte Tailscale.
2. Lancez une seule fois dans un terminal :
   ```bash
   tailscale funnel --bg 8765
   ```
3. Définissez un **Code secret** dans `GarminPCRemote.exe` et cliquez sur **Appliquer**.
4. Copiez votre URL permanente `https://mon-pc.tailxxxx.ts.net` dans **URL distante (Wi-Fi sans tel)** et le **Code secret** dans Connect IQ.

---

## 5. Contrôler vos lampes Tuya Smart RGB (Mode `LAMPE RGB`)

Configuration minimale en **1 scan de QR Code** (aucun compte développeur Tuya requis) :

1. Ouvrez l'application **Smart Life** ou **Tuya Smart** sur votre téléphone :
   - Allez dans **Moi** → icône **Engrenage (Paramètres)** → **Compte et sécurité** → notez votre **Code utilisateur** (User Code).
2. Dans **`GarminPCRemote.exe`**, cliquez sur **Tuya Smart (Lampe RGB)**.
3. Entrez votre **Code utilisateur** et cliquez sur **Générer QR Code**.
4. Dans l'app mobile **Smart Life / Tuya Smart**, touchez l'icône **Scanner** en haut à droite de l'onglet **Moi** (ou **Accueil** `+` → Scanner) et scannez le QR code affiché sur votre PC.
5. C'est prêt ! Sur votre montre, faites défiler jusqu'au mode **`LAMPE RGB`** → **LAUNCH** :
   - Allumer / éteindre (`ON` / `OFF`)
   - Régler la luminosité (`-` / `+` ou toucher la barre `10%–100%`)
   - Changer la couleur (`Blanc`, `Rouge`, `Orange`, `Jaune`, `Vert`, `Cyan`, `Bleu`, `Violet`)
   - Si vous avez plusieurs lampes Tuya, maintenez **Menu** (ou touchez le haut droit de l'écran) pour passer à la lampe suivante.

---

## 6. Contrôler votre thermopompe Google Home (Mode `THERMOPOMPE`)

Dans **`GarminPCRemote.exe`**, cliquez sur **Google Home (Thermopompe)** et choisissez la méthode la plus simple pour vous :

1. **Méthode Tuya Smart (automatique si votre thermopompe / contrôleur IR est aussi dans Tuya/Smart Life)** : aucune configuration supplémentaire après le scan QR Tuya !
2. **Méthode Google Assistant (pour tout appareil présent uniquement dans Google Home)** :
   - Activez l'**API Google Assistant** sur [Google Cloud Console](https://console.cloud.google.com/) et téléchargez un fichier OAuth `credentials.json` (type *Application de bureau*).
   - Dans **Google Home (Thermopompe)**, vérifiez le nom exact de l'appareil (ex. `thermopompe`), cliquez sur **Connecter Google (credentials.json)** et validez la connexion Google dans votre navigateur.
   - Depuis la montre (mode **`THERMOPOMPE`**), contrôlez **ON / OFF**, **Température (`-` / `+` 16–30°C)** et **Mode (`CHAUD` / `FROID` / `AUTO`)**.
3. **Méthode Home Assistant** *(si vous avez déjà Home Assistant)* : renseignez l'URL, un jeton d'accès longue durée et l'entité `climate.xxx`.

---

## 7. Configurer vos 30 raccourcis PC (Web Configurator)

Cliquez sur **Configurer Raccourcis (Web)** (ou ouvrez `http://localhost:8765/`). Chaque emplacement dispose d'un menu **Modèle rapide** prêt à l'emploi :

- **Média & Audio** : `media_play_pause`, `media_stop`, `media_next`, `media_prev`, `volume_up`, `volume_down`, `volume_mute`, `mic_mute` (`Win+Alt+K`)
- **Productivité & Édition** : `copy`, `paste`, `cut`, `undo`, `redo`, `save`, `select_all`, `find`, `emoji_picker` (`Win+.`), `dictation` (`Win+H`)
- **Fenêtres & Navigateur** : `alt_tab`, `close_window` (`Alt+F4`), `minimize_all` (`Win+D`), `task_manager`, `desktop_left`, `desktop_right`, `new_tab`, `close_tab`, `reopen_tab`, `refresh_page`, `fullscreen`, `zoom_in`, `zoom_out`
- **Présentation & Souris** : `slide_next`, `slide_prev`, `page_up`, `page_down`, `mouse_click`, `mouse_right_click`
- **Système & Écran PC** : `capture_screen` (affiche l'écran sur la montre), `screenshot` (`Win+Shift+S`), `brightness_up`, `brightness_down`, `screen_off` (éteint l'écran), `sleep_pc` (veille PC), `lock_screen` (`Win+L`), `fake_lock`, `real_unlock`, `real_lock_toggle`
- **Domotique rapide** : `tuya_toggle`, `tuya_on`, `tuya_off`, `thermo_on`, `thermo_off`, `thermo_up`, `thermo_down`, ou type **Commande Google Assistant** (ex. `"Allume le salon"`).

---

## 8. Déverrouillage réel de Windows (`real_unlock`, optionnel)

1. Dans **Garmin PC Remote**, cliquez sur **Mot de passe Unlock (DPAPI)** et saisissez votre mot de passe Windows (chiffré localement par DPAPI).
2. Cliquez sur **Installer DLL Unlock** (acceptez UAC) pour installer `GarminUnlockProvider.dll` dans `C:\Windows\System32`.
3. Assignez `real_unlock` ou `real_lock_toggle` à un raccourci.  
*(Détails dans [`windows_unlock/README_UNLOCK.md`](windows_unlock/README_UNLOCK.md).)*

---

## 9. Compiler depuis les sources (développeurs)

```bash
pip install -r pc_companion/requirements.txt
python pc_companion/pc_remote_server.py
```
Construire `dist/GarminPCRemote.exe` :
```bat
pc_companion\build_exe.bat
```
Exporter le package Connect IQ `.iq` :
```bash
monkeyc -e -w -f monkey.jungle -o bin/GarminPCRemote.iq -y developer_key
```
