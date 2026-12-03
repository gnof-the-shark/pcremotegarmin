# Garmin PC Remote (`pcremotegarmin`)

Contrôlez votre PC Windows directement depuis votre montre Garmin Connect IQ !  
L'application propose jusqu'à **6 modes personnalisables** (ex. *CODAGE*, *MUSIQUE*, *SPY*), avec jusqu'à **5 gros boutons par mode**, **30 emplacements de raccourcis PC**, une **visionneuse d'écran PC** sur la montre, le **support Wi-Fi sans téléphone** et le **déverrouillage Windows**.

---

## 1. Installer l'application sur votre montre Garmin

1. Installez **PC Remote** depuis le **Garmin Connect IQ Store** sur votre montre compatible.
2. Assurez-vous que votre montre est connectée à votre téléphone via **Bluetooth** (et que le téléphone et le PC sont sur le **même réseau Wi-Fi / local**).

---

## 2. Installer l'application compagnon Windows (`.exe`)

Aucune installation de Python n'est nécessaire :

1. Rendez-vous dans l'onglet [**Releases**](https://github.com/gnof-the-shark/pcremotegarmin/releases/latest) et téléchargez **`GarminPCRemote.exe`**.
2. Lancez **`GarminPCRemote.exe`** (si Windows SmartScreen s'affiche, cliquez sur **Informations complémentaires** → **Exécuter quand même**).
3. Dans la fenêtre **Garmin PC Remote**, cliquez sur **Autoriser Pare-feu Windows** afin d'autoriser les connexions entrantes sur le port `8765` sur votre réseau local.
4. *(Optionnel)* Cochez **Lancer automatiquement au démarrage de Windows** pour que le compagnon tourne toujours en arrière-plan.

> **Où sont enregistrés vos réglages ?**  
> Lors de l'utilisation du `.exe`, votre configuration est sauvegardée automatiquement dans `%APPDATA%\GarminPCRemote\shortcuts_config.json`.

---

## 3. Relier la montre au PC

1. Dans la fenêtre **Garmin PC Remote** sur votre PC, cliquez sur **Copier l'URL** (elle ressemble à `http://192.168.1.42:8765`).
2. Sur votre téléphone, ouvrez l'application **Garmin Connect** → votre montre → **Activités et applications** → **PC Remote** → **Paramètres**.
3. Collez l'adresse dans **URL locale (Bluetooth/Maison)** et enregistrez.  
   *(Vous pouvez aussi modifier l'URL, les modes et les boutons directement sur la montre en maintenant le bouton **Menu**.)*

> **Note iOS / HTTPS :** Sur iPhone, certaines versions d'iOS bloquent les requêtes HTTP locales non chiffrées (`Err -1001 / HTTPS requis`). Dans ce cas, utilisez un tunnel HTTPS (ex. Tailscale Funnel ou Cloudflare Tunnel) dans **URL distante** ou testez avec un jeton secret.

---

## 4. Configurer vos 30 raccourcis PC

1. Dans **Garmin PC Remote**, cliquez sur **Configurer les 30 raccourcis (Web)** (ou ouvrez `http://localhost:8765/` dans votre navigateur).
2. Pour chaque emplacement (**Raccourci 1** à **Raccourci 30**), choisissez :
   - **Raccourci clavier** : `enter`, `ctrl+v`, `alt+space`, `win+shift+s`, `media_play_pause`, `volume_up`, `volume_down`, `volume_mute`...
   - **Ouvrir une app / URL** : `spotify`, `chrome`, `cmd.exe`, `https://youtube.com`, ou le chemin d'un programme.
   - **Taper du texte précis** : phrase, snippet ou texte avec accents.
   - **Exécuter une commande** : commande terminal ou script.
3. Cliquez sur **Tester** pour vérifier l'action immédiatement, puis sur **Enregistrer tout**.
4. Dans les réglages Connect IQ de la montre, associez chaque bouton au numéro **Raccourci 1..30** correspondant.

### Actions spéciales intégrées (type *Raccourci clavier*)

| Valeur | Effet sur le PC |
|---|---|
| `capture_screen` | Prend une capture d'écran et l'affiche sur la montre (tapez pour zoomer, glissez pour naviguer, bouton Start/Enter pour rafraîchir) |
| `lock_screen` | Verrouille la session Windows (`Win + L`) |
| `fake_lock` | Affiche un faux écran verrouillé plein écran (`Ctrl+Alt+U` ou ré-appuyer pour fermer) |
| `real_unlock` | Déverrouille une session Windows verrouillée *(voir section Déverrouillage Windows)* |
| `real_lock_toggle` | Verrouille si déverrouillé, ou déverrouille si verrouillé |
| `media_play_pause`, `volume_up`, `volume_down`, `volume_mute`, `media_next`, `media_prev` | Contrôles multimédia natifs |

---

## 5. Mode Wi-Fi sans téléphone (à distance)

Si le téléphone n'est pas connecté en Bluetooth, la montre bascule automatiquement en mode **Sync Wi-Fi** (`SyncDelegate`) :

1. Dans **Garmin PC Remote**, définissez un **Code secret** (ex. un mot de passe fort) et cliquez sur **Appliquer**, puis relancez l'application.
2. Exposez le port `8765` en **HTTPS** avec [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/) ou [Tailscale Funnel](https://tailscale.com/kb/1223/funnel) :
   ```bash
   cloudflared tunnel --url http://localhost:8765
   ```
3. Dans les réglages Connect IQ, renseignez l'URL HTTPS obtenue dans **URL distante (Wi-Fi sans tel)** et le même **Code secret**.

---

## 6. Déverrouillage réel de Windows (`real_unlock`, optionnel)

Un **Windows Credential Provider** (`windows_unlock/GarminUnlockProvider.dll`) est inclus pour déverrouiller réellement votre PC depuis la montre :

1. Dans **Garmin PC Remote**, cliquez sur **Mot de passe Unlock (DPAPI)** et saisissez votre nom d'utilisateur + mot de passe Windows (chiffrés localement par Windows DPAPI, jamais stockés en clair).
2. Cliquez sur **Installer DLL Unlock** (acceptez l'élévation Administrateur UAC) pour copier et enregistrer `GarminUnlockProvider.dll` dans `C:\Windows\System32`.
3. Configurez un raccourci avec le type **Raccourci clavier** et la valeur `real_unlock` ou `real_lock_toggle`.

*(Pour désinstaller la DLL : `regsvr32 /u C:\Windows\System32\GarminUnlockProvider.dll` en Administrateur. Détails techniques dans [`windows_unlock/README_UNLOCK.md`](windows_unlock/README_UNLOCK.md).)*

---

## 7. Compiler depuis les sources (développeurs)

### Compagnon Python & `.exe`
```bash
pip install -r pc_companion/requirements.txt
python pc_companion/pc_remote_server.py
```
Pour générer `dist/GarminPCRemote.exe` :
```bat
pc_companion\build_exe.bat
```

### Application Garmin Connect IQ (`.prg` / `.iq`)
```bash
monkeyc -d fenix7 -f monkey.jungle -o bin/GarminPCRemote.prg -y developer_key
monkeyc -e -w -f monkey.jungle -o bin/GarminPCRemote.iq -y developer_key
```
