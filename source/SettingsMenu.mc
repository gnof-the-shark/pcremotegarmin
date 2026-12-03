import Toybox.Application;
import Toybox.Lang;
import Toybox.WatchUi;

module SettingsMenu {

    function openMainSettings() as Void {
        var menu = new WatchUi.Menu2({ :title => "Reglages" });
        menu.addItem(new WatchUi.MenuItem("URL locale", readStr("serverUrl", ""), :serverUrl, null));
        menu.addItem(new WatchUi.MenuItem("URL Wi-Fi", readStr("wifiUrl", ""), :wifiUrl, null));
        menu.addItem(new WatchUi.MenuItem("Code secret", readStr("authToken", ""), :authToken, null));

        for (var m = 1; m <= 6; m++) {
            var mStr = m.toString();
            var mName = readStr("mode" + mStr + "Name", "Mode " + mStr);
            var enabled = readBool("mode" + mStr + "Enabled", m <= 3);
            var sub = enabled ? "Actif" : "Inactif";
            menu.addItem(new WatchUi.MenuItem("Mode " + mStr + ": " + mName, sub, m, null));
        }

        menu.addItem(new WatchUi.ToggleMenuItem("Mode Lampe RGB", "Tuya Smart", :tuyaModeEnabled, readBool("tuyaModeEnabled", true), null));
        menu.addItem(new WatchUi.ToggleMenuItem("Mode Thermopompe", "Google Home", :thermoModeEnabled, readBool("thermoModeEnabled", true), null));

        WatchUi.pushView(menu, new MainSettingsDelegate(), WatchUi.SLIDE_LEFT);
    }

    function openModeSettings(modeNum as Number) as Void {
        var mStr = modeNum.toString();
        var mName = readStr("mode" + mStr + "Name", "Mode " + mStr);
        var menu = new WatchUi.Menu2({ :title => "Mode " + mStr });

        var enabled = readBool("mode" + mStr + "Enabled", modeNum <= 3);
        menu.addItem(new WatchUi.ToggleMenuItem("Activer Mode", null, :toggleMode, enabled, null));
        menu.addItem(new WatchUi.MenuItem("Nom", mName, :modeName, null));

        var colIdx = readNum("mode" + mStr + "Color", 0);
        menu.addItem(new WatchUi.MenuItem("Couleur", colorLabel(colIdx), :modeColor, null));

        for (var b = 1; b <= 5; b++) {
            var bStr = b.toString();
            var bLbl = readStr("m" + mStr + "b" + bStr + "Label", "Btn " + bStr);
            var bEn = readBool("m" + mStr + "b" + bStr + "Enabled", true);
            menu.addItem(new WatchUi.MenuItem("Bouton " + bStr + ": " + bLbl, bEn ? "Actif" : "Inactif", b, null));
        }

        WatchUi.pushView(menu, new ModeSettingsDelegate(modeNum), WatchUi.SLIDE_LEFT);
    }

    function openButtonSettings(modeNum as Number, btnNum as Number) as Void {
        var prefix = "m" + modeNum.toString() + "b" + btnNum.toString();
        var menu = new WatchUi.Menu2({ :title => "M" + modeNum.toString() + " Bouton " + btnNum.toString() });

        var enabled = readBool(prefix + "Enabled", true);
        menu.addItem(new WatchUi.ToggleMenuItem("Activer Bouton", null, :toggleBtn, enabled, null));
        menu.addItem(new WatchUi.MenuItem("Mot (Label)", readStr(prefix + "Label", "Btn"), :btnLabel, null));

        var ico = readNum(prefix + "Icon", 9);
        menu.addItem(new WatchUi.MenuItem("Dessin", iconLabel(ico), :btnIcon, null));

        var slot = readNum(prefix + "Slot", 1);
        menu.addItem(new WatchUi.MenuItem("Raccourci PC", "Raccourci " + slot.toString(), :btnSlot, null));

        WatchUi.pushView(menu, new ButtonSettingsDelegate(modeNum, btnNum), WatchUi.SLIDE_LEFT);
    }

    function openListPicker(title as String, propKey as String, labels as Array<String>, startVal as Number, parentItem as WatchUi.MenuItem?) as Void {
        var menu = new WatchUi.Menu2({ :title => title });
        for (var i = 0; i < labels.size(); i++) {
            menu.addItem(new WatchUi.MenuItem(labels[i], null, startVal + i, null));
        }
        WatchUi.pushView(menu, new ListPickerDelegate(propKey, parentItem), WatchUi.SLIDE_LEFT);
    }

    function openTextEdit(propKey as String, initialText as String, parentItem as WatchUi.MenuItem?) as Void {
        if (WatchUi has :TextPicker) {
            WatchUi.pushView(new WatchUi.TextPicker(initialText), new PropTextDelegate(propKey, parentItem), WatchUi.SLIDE_LEFT);
        }
    }

    function readStr(key as String, fallback as String) as String {
        try {
            var val = Application.Properties.getValue(key);
            if (val != null && val instanceof String) {
                return val as String;
            }
        } catch (ex) {
        }
        return fallback;
    }

    function readNum(key as String, fallback as Number) as Number {
        try {
            var val = Application.Properties.getValue(key);
            if (val != null) {
                if (val instanceof Number) {
                    return val as Number;
                }
                if (val instanceof String) {
                    var parsed = (val as String).toNumber();
                    if (parsed != null) {
                        return parsed;
                    }
                }
            }
        } catch (ex) {
        }
        return fallback;
    }

    function readBool(key as String, fallback as Boolean) as Boolean {
        try {
            var val = Application.Properties.getValue(key);
            if (val != null && val instanceof Boolean) {
                return val as Boolean;
            }
        } catch (ex) {
        }
        return fallback;
    }

    function colorLabels() as Array<String> {
        return ["Bleu", "Turquoise", "Vert", "Orange", "Rouge", "Violet"];
    }

    function colorLabel(idx as Number) as String {
        var arr = colorLabels();
        return (idx >= 0 && idx < arr.size()) ? arr[idx] : arr[0];
    }

    function iconLabels() as Array<String> {
        return [
            "Play / Pause", "Volume +", "Volume -", "Muet",
            "Suivant / Entree", "Precedent", "Verrouiller", "Capture / PIN",
            "Micro", "Eclair / Macro", "Fenetre / App", "Veille / Power"
        ];
    }

    function iconLabel(idx as Number) as String {
        var arr = iconLabels();
        return (idx >= 0 && idx < arr.size()) ? arr[idx] : arr[9];
    }
}

class MainSettingsDelegate extends WatchUi.Menu2InputDelegate {
    function initialize() {
        Menu2InputDelegate.initialize();
    }

    function onSelect(item as WatchUi.MenuItem) as Void {
        var id = item.getId();
        if (id == :serverUrl) {
            SettingsMenu.openTextEdit("serverUrl", SettingsMenu.readStr("serverUrl", ""), item);
        } else if (id == :wifiUrl) {
            SettingsMenu.openTextEdit("wifiUrl", SettingsMenu.readStr("wifiUrl", ""), item);
        } else if (id == :authToken) {
            SettingsMenu.openTextEdit("authToken", SettingsMenu.readStr("authToken", ""), item);
        } else if (id == :tuyaModeEnabled && item instanceof WatchUi.ToggleMenuItem) {
            Application.Properties.setValue("tuyaModeEnabled", (item as WatchUi.ToggleMenuItem).isEnabled());
        } else if (id == :thermoModeEnabled && item instanceof WatchUi.ToggleMenuItem) {
            Application.Properties.setValue("thermoModeEnabled", (item as WatchUi.ToggleMenuItem).isEnabled());
        } else if (id instanceof Number) {
            SettingsMenu.openModeSettings(id as Number);
        }
    }

    function onBack() as Void {
        WatchUi.popView(WatchUi.SLIDE_RIGHT);
    }
}

class ModeSettingsDelegate extends WatchUi.Menu2InputDelegate {
    private var _modeNum as Number;

    function initialize(modeNum as Number) {
        Menu2InputDelegate.initialize();
        _modeNum = modeNum;
    }

    function onSelect(item as WatchUi.MenuItem) as Void {
        var mStr = _modeNum.toString();
        var id = item.getId();
        if (id == :toggleMode && item instanceof WatchUi.ToggleMenuItem) {
            Application.Properties.setValue("mode" + mStr + "Enabled", (item as WatchUi.ToggleMenuItem).isEnabled());
        } else if (id == :modeName) {
            SettingsMenu.openTextEdit("mode" + mStr + "Name", SettingsMenu.readStr("mode" + mStr + "Name", "Mode " + mStr), item);
        } else if (id == :modeColor) {
            SettingsMenu.openListPicker("Couleur", "mode" + mStr + "Color", SettingsMenu.colorLabels(), 0, item);
        } else if (id instanceof Number) {
            SettingsMenu.openButtonSettings(_modeNum, id as Number);
        }
    }

    function onBack() as Void {
        WatchUi.popView(WatchUi.SLIDE_RIGHT);
    }
}

class ButtonSettingsDelegate extends WatchUi.Menu2InputDelegate {
    private var _modeNum as Number;
    private var _btnNum as Number;

    function initialize(modeNum as Number, btnNum as Number) {
        Menu2InputDelegate.initialize();
        _modeNum = modeNum;
        _btnNum = btnNum;
    }

    function onSelect(item as WatchUi.MenuItem) as Void {
        var prefix = "m" + _modeNum.toString() + "b" + _btnNum.toString();
        var id = item.getId();
        if (id == :toggleBtn && item instanceof WatchUi.ToggleMenuItem) {
            Application.Properties.setValue(prefix + "Enabled", (item as WatchUi.ToggleMenuItem).isEnabled());
        } else if (id == :btnLabel) {
            SettingsMenu.openTextEdit(prefix + "Label", SettingsMenu.readStr(prefix + "Label", "Btn"), item);
        } else if (id == :btnIcon) {
            SettingsMenu.openListPicker("Dessin", prefix + "Icon", SettingsMenu.iconLabels(), 0, item);
        } else if (id == :btnSlot) {
            var slots = [] as Array<String>;
            for (var s = 1; s <= 30; s++) {
                slots.add("Raccourci " + s.toString());
            }
            SettingsMenu.openListPicker("Raccourci PC", prefix + "Slot", slots, 1, item);
        }
    }

    function onBack() as Void {
        WatchUi.popView(WatchUi.SLIDE_RIGHT);
    }
}

class ListPickerDelegate extends WatchUi.Menu2InputDelegate {
    private var _propKey as String;
    private var _parentItem as WatchUi.MenuItem?;

    function initialize(propKey as String, parentItem as WatchUi.MenuItem?) {
        Menu2InputDelegate.initialize();
        _propKey = propKey;
        _parentItem = parentItem;
    }

    function onSelect(item as WatchUi.MenuItem) as Void {
        var id = item.getId();
        if (id instanceof Number) {
            Application.Properties.setValue(_propKey, id as Number);
            if (_parentItem != null) {
                (_parentItem as WatchUi.MenuItem).setSubLabel(item.getLabel());
            }
        }
        WatchUi.popView(WatchUi.SLIDE_RIGHT);
    }

    function onBack() as Void {
        WatchUi.popView(WatchUi.SLIDE_RIGHT);
    }
}

class PropTextDelegate extends WatchUi.TextPickerDelegate {
    private var _propKey as String;
    private var _parentItem as WatchUi.MenuItem?;

    function initialize(propKey as String, parentItem as WatchUi.MenuItem?) {
        TextPickerDelegate.initialize();
        _propKey = propKey;
        _parentItem = parentItem;
    }

    function onTextEntered(text as String, changed as Boolean) as Boolean {
        if (changed) {
            Application.Properties.setValue(_propKey, text);
            if (_parentItem != null) {
                (_parentItem as WatchUi.MenuItem).setSubLabel(text);
            }
        }
        return true;
    }

    function onCancel() as Boolean {
        return true;
    }
}
