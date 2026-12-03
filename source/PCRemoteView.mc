import Toybox.Application;
import Toybox.Application.Storage;
import Toybox.Attention;
import Toybox.Communications;
import Toybox.Graphics;
import Toybox.Lang;
import Toybox.System;
import Toybox.Timer;
import Toybox.WatchUi;

class PCRemoteView extends WatchUi.View {
    private var _modeIndex as Number = 1;
    private var _modeName as String = "CODAGE";
    private var _modeColor as Number = 0x38BDF8;
    private var _serverUrl as String = "http://192.168.1.100:8765";
    private var _wifiUrl as String = "";
    private var _authToken as String = "";
    private var _buttons as Array<Dictionary> = [] as Array<Dictionary>;
    private var _selectedIndex as Number = 0;
    private var _activeIndex as Number = -1;
    private var _statusText as String = "CODAGE";
    private var _statusColor as Number = 0x38BDF8;
    private var _statusTimer as Timer.Timer?;
    private var _screenW as Number = 0;
    private var _screenH as Number = 0;
    private var _pendingLabel as String = "OK";
    private var _pendingParams as Dictionary<Object, Object>?;

    function initialize(modeIndex as Number) {
        View.initialize();
        _modeIndex = modeIndex;
        reloadSettings();
    }

    function onLayout(dc as Graphics.Dc) as Void {
        _screenW = dc.getWidth();
        _screenH = dc.getHeight();
        computeButtonLayout(_screenW, _screenH);
    }

    function onShow() as Void {
        reloadSettings();
        if (_screenW > 0 && _screenH > 0) {
            computeButtonLayout(_screenW, _screenH);
        }
    }

    function onHide() as Void {
        if (_statusTimer != null) {
            (_statusTimer as Timer.Timer).stop();
            _statusTimer = null;
        }
    }

    function reloadSettings() as Void {
        _serverUrl = readStringProp("serverUrl", "http://192.168.1.100:8765");
        _wifiUrl = readStringProp("wifiUrl", "");
        _authToken = readStringProp("authToken", "");

        var mStr = _modeIndex.toString();
        var defaultModeName = "MODE " + mStr;
        var defaultModeColor = 0;
        if (_modeIndex == 1) { defaultModeName = "CODAGE"; defaultModeColor = 0; }
        else if (_modeIndex == 2) { defaultModeName = "MUSIQUE"; defaultModeColor = 5; }
        else if (_modeIndex == 3) { defaultModeName = "SPY"; defaultModeColor = 2; }
        else if (_modeIndex == 4) { defaultModeColor = 3; }
        else if (_modeIndex == 5) { defaultModeColor = 1; }
        else if (_modeIndex == 6) { defaultModeColor = 4; }
        _modeName = readStringProp("mode" + mStr + "Name", defaultModeName);
        _modeColor = mapColor(readNumberProp("mode" + mStr + "Color", defaultModeColor));
        _statusText = "< " + _modeName;
        _statusColor = _modeColor;

        var defaults = getModeDefaults(_modeIndex);
        var updated = [] as Array<Dictionary>;
        for (var i = 0; i < 5; i++) {
            var bStr = (i + 1).toString();
            var prefix = "m" + mStr + "b" + bStr;
            var enabled = readBoolProp(prefix + "Enabled", true);
            if (!enabled) {
                continue;
            }
            var def = defaults[i] as Dictionary;
            var lbl = readStringProp(prefix + "Label", def[:label] as String);
            var ico = readNumberProp(prefix + "Icon", def[:icon] as Number);
            var slot = readNumberProp(prefix + "Slot", def[:slot] as Number);

            updated.add({
                :label => lbl,
                :icon => ico,
                :slot => slot,
                :color => _modeColor,
                :x => 0,
                :y => 0,
                :w => 0,
                :h => 0
            });
        }
        _buttons = updated;
        if (_selectedIndex >= _buttons.size()) {
            _selectedIndex = 0;
        }
        if (_screenW > 0 && _screenH > 0) {
            computeButtonLayout(_screenW, _screenH);
        }
    }

    private function getModeDefaults(modeIdx as Number) as Array<Dictionary> {
        if (modeIdx == 2) {
            return [
                { :label => "Live 12", :icon => 10, :slot => 6 },
                { :label => "Play", :icon => 0, :slot => 7 },
                { :label => "Vol +", :icon => 1, :slot => 8 },
                { :label => "Vol -", :icon => 2, :slot => 9 },
                { :label => "Mute", :icon => 3, :slot => 10 }
            ];
        } else if (modeIdx == 3) {
            return [
                { :label => "Menu", :icon => 10, :slot => 11 },
                { :label => "Msg", :icon => 9, :slot => 12 },
                { :label => "PIN", :icon => 7, :slot => 13 },
                { :label => "Capture", :icon => 7, :slot => 14 },
                { :label => "Lock", :icon => 6, :slot => 15 }
            ];
        }
        if (modeIdx >= 4) {
            var baseSlot = (modeIdx - 1) * 5;
            return [
                { :label => "Btn 1", :icon => 9, :slot => baseSlot + 1 },
                { :label => "Btn 2", :icon => 9, :slot => baseSlot + 2 },
                { :label => "Btn 3", :icon => 9, :slot => baseSlot + 3 },
                { :label => "Btn 4", :icon => 9, :slot => baseSlot + 4 },
                { :label => "Btn 5", :icon => 9, :slot => baseSlot + 5 }
            ];
        }
        return [
            { :label => "Enter", :icon => 4, :slot => 1 },
            { :label => "Coller", :icon => 9, :slot => 2 },
            { :label => "Gemini", :icon => 10, :slot => 3 },
            { :label => "CMD", :icon => 9, :slot => 4 },
            { :label => "Chrome", :icon => 10, :slot => 5 }
        ];
    }

    private function computeButtonLayout(w as Number, h as Number) as Void {
        var count = _buttons.size();
        if (count == 0) {
            return;
        }
        var gap = (w * 3) / 100;
        if (gap < 4) {
            gap = 4;
        }

        var r1Margin = (w * 12) / 100;
        var r2Margin = (w * 7) / 100;
        var r1W = (w - 2 * r1Margin - gap) / 2;
        var r2W = (w - 2 * r2Margin - gap) / 2;
        var r3W = (w * 58) / 100;
        var r3X = (w - r3W) / 2;

        if (count == 1) {
            var w1 = (w * 72) / 100;
            var h1 = (h * 60) / 100;
            setBounds(0, (w - w1) / 2, (h * 21) / 100, w1, h1);
        } else if (count == 2) {
            var w2 = (w * 70) / 100;
            var h2 = (h * 34) / 100;
            var x2 = (w - w2) / 2;
            var y2a = (h * 17) / 100;
            setBounds(0, x2, y2a, w2, h2);
            setBounds(1, x2, y2a + h2 + gap, w2, h2);
        } else if (count == 3) {
            var y3a = (h * 16) / 100;
            var h3a = (h * 35) / 100;
            var w3b = (w * 68) / 100;
            var h3b = (h * 33) / 100;
            setBounds(0, r1Margin, y3a, r1W, h3a);
            setBounds(1, r1Margin + r1W + gap, y3a, r1W, h3a);
            setBounds(2, (w - w3b) / 2, y3a + h3a + gap, w3b, h3b);
        } else if (count == 4) {
            var y4 = (h * 16) / 100;
            var h4 = (h * 35) / 100;
            setBounds(0, r1Margin, y4, r1W, h4);
            setBounds(1, r1Margin + r1W + gap, y4, r1W, h4);
            setBounds(2, r2Margin, y4 + h4 + gap, r2W, h4);
            setBounds(3, r2Margin + r2W + gap, y4 + h4 + gap, r2W, h4);
        } else {
            var r1Y = (h * 15) / 100;
            var r1H = (h * 25) / 100;
            var r2Y = r1Y + r1H + gap;
            var r2H = (h * 25) / 100;
            var r3Y = r2Y + r2H + gap;
            var r3H = (h * 23) / 100;
            setBounds(0, r1Margin, r1Y, r1W, r1H);
            setBounds(1, r1Margin + r1W + gap, r1Y, r1W, r1H);
            setBounds(2, r2Margin, r2Y, r2W, r2H);
            setBounds(3, r2Margin + r2W + gap, r2Y, r2W, r2H);
            setBounds(4, r3X, r3Y, r3W, r3H);
        }
    }

    private function setBounds(idx as Number, x as Number, y as Number, w as Number, h as Number) as Void {
        var btn = _buttons[idx] as Dictionary;
        btn[:x] = x;
        btn[:y] = y;
        btn[:w] = w;
        btn[:h] = h;
    }

    function onUpdate(dc as Graphics.Dc) as Void {
        var w = dc.getWidth();
        var h = dc.getHeight();
        _screenW = w;
        _screenH = h;
        if (_buttons.size() > 0 && ((_buttons[0] as Dictionary)[:w] as Number) == 0) {
            computeButtonLayout(w, h);
        }

        dc.setColor(0x0B1120, 0x0B1120);
        dc.clear();

        var headerY = (h * 8) / 100;
        dc.setColor(_statusColor, Graphics.COLOR_TRANSPARENT);
        dc.drawText(w / 2, headerY, Graphics.FONT_XTINY, _statusText, Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);

        if (_buttons.size() == 0) {
            dc.setColor(0x94A3B8, Graphics.COLOR_TRANSPARENT);
            dc.drawText(w / 2, h / 2, Graphics.FONT_SMALL, "Aucun bouton actif", Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
            return;
        }

        for (var i = 0; i < _buttons.size(); i++) {
            drawButton(dc, i, _buttons[i] as Dictionary);
        }
    }

    private function drawButton(dc as Graphics.Dc, idx as Number, btn as Dictionary) as Void {
        var x = btn[:x] as Number;
        var y = btn[:y] as Number;
        var w = btn[:w] as Number;
        var h = btn[:h] as Number;
        var baseColor = btn[:color] as Number;
        var isSelected = (idx == _selectedIndex);
        var isActive = (idx == _activeIndex);

        var fillColor = isActive ? baseColor : 0x1E293B;
        var borderColor = isSelected ? 0xF8FAFC : baseColor;
        var textColor = isActive ? 0x0B1120 : 0xF8FAFC;
        var iconColor = isActive ? 0x0B1120 : baseColor;

        dc.setColor(fillColor, Graphics.COLOR_TRANSPARENT);
        dc.fillRoundedRectangle(x, y, w, h, 10);

        dc.setPenWidth(isSelected ? 3 : 2);
        dc.setColor(borderColor, Graphics.COLOR_TRANSPARENT);
        dc.drawRoundedRectangle(x, y, w, h, 10);
        dc.setPenWidth(1);

        var cx = x + w / 2;
        var iconSize = (h * 44) / 100;
        if (iconSize > 64) {
            iconSize = 64;
        }
        var iconCy = y + (h * 37) / 100;
        PCRemoteIcons.drawIcon(dc, btn[:icon] as Number, cx, iconCy, iconSize, iconColor);

        dc.setColor(textColor, Graphics.COLOR_TRANSPARENT);
        var labelY = y + (h * 77) / 100;
        var labelFont = (h >= 120) ? Graphics.FONT_SMALL : Graphics.FONT_XTINY;
        dc.drawText(cx, labelY, labelFont, btn[:label] as String, Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
    }

    function isHeaderHit(py as Number) as Boolean {
        return (_screenH > 0 && py < (_screenH * 15) / 100);
    }

    function hitTest(px as Number, py as Number) as Number {
        for (var i = 0; i < _buttons.size(); i++) {
            var btn = _buttons[i] as Dictionary;
            var x = btn[:x] as Number;
            var y = btn[:y] as Number;
            var w = btn[:w] as Number;
            var h = btn[:h] as Number;
            var pad = 6;
            if (px >= (x - pad) && px <= (x + w + pad) && py >= (y - pad) && py <= (y + h + pad)) {
                return i;
            }
        }
        return -1;
    }

    function getSelectedIndex() as Number {
        return _selectedIndex;
    }

    function moveSelection(delta as Number) as Void {
        if (_buttons.size() == 0) {
            return;
        }
        _selectedIndex = (_selectedIndex + delta + _buttons.size()) % _buttons.size();
        WatchUi.requestUpdate();
    }

    function triggerButton(idx as Number) as Void {
        if (idx < 0 || idx >= _buttons.size()) {
            return;
        }
        _selectedIndex = idx;
        _activeIndex = idx;
        var btn = _buttons[idx] as Dictionary;
        var label = btn[:label] as String;
        var slot = btn[:slot] as Number;

        if (Attention has :vibrate) {
            Attention.vibrate([new Attention.VibeProfile(45, 60)]);
        }

        _statusText = "Envoi: " + label;
        _statusColor = 0xFACC15;
        WatchUi.requestUpdate();

        sendSlotRequest(slot, label);
    }

    private function buildEndpoint(rawUrl as String) as String {
        if (rawUrl.length() == 0) {
            return "";
        }
        var baseUrl = rawUrl;
        var lower = baseUrl.toLower();
        if (lower.find("http://") != 0 && lower.find("https://") != 0) {
            baseUrl = "http://" + baseUrl;
        }
        if (baseUrl.substring(baseUrl.length() - 1, baseUrl.length()).equals("/")) {
            baseUrl = baseUrl.substring(0, baseUrl.length() - 1);
        }
        return baseUrl + "/shortcut";
    }

    private function buildParams(slot as Number, label as String) as Dictionary<Object, Object> {
        var params = {
            "slot" => slot,
            "label" => label
        } as Dictionary<Object, Object>;

        if (_authToken.length() > 0) {
            params["token"] = _authToken;
        }
        return params;
    }

    private function sendSlotRequest(slot as Number, label as String) as Void {
        var params = buildParams(slot, label);
        var deviceSettings = System.getDeviceSettings();

        if (!deviceSettings.phoneConnected) {
            launchWifiSync(label, params);
            return;
        }

        var url = buildEndpoint(_serverUrl);
        if (url.length() == 0) {
            setTransientStatus("URL vide", 0xEF4444);
            return;
        }

        _pendingLabel = label;
        _pendingParams = params;

        var options = {
            :method => Communications.HTTP_REQUEST_METHOD_POST,
            :headers => {
                "Content-Type" => Communications.REQUEST_CONTENT_TYPE_JSON
            },
            :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
        };

        Communications.cancelAllRequests();
        Communications.makeWebRequest(url, params, options, method(:onWebResponse));
    }

    private function launchWifiSync(label as String, params as Dictionary<Object, Object>) as Void {
        var targetBase = (_wifiUrl.length() > 0) ? _wifiUrl : _serverUrl;
        var url = buildEndpoint(targetBase);
        if (url.length() == 0) {
            setTransientStatus("URL Wi-Fi vide", 0xEF4444);
            return;
        }

        if (!(Communications has :startSync)) {
            setTransientStatus("Wi-Fi non supporte", 0xEF4444);
            return;
        }

        Storage.setValue("pendingShortcut", {
            "url" => url,
            "params" => params,
            "label" => label
        });

        _activeIndex = -1;
        if (Communications has :startSync2) {
            Communications.startSync2({ :message => "Wi-Fi: " + label });
        } else {
            Communications.startSync();
        }
    }

    function onWebResponse(responseCode as Number, data as Communications.ContentType or Null) as Void {
        _activeIndex = -1;
        var label = _pendingLabel;
        var params = _pendingParams;
        _pendingParams = null;

        if (responseCode == 200) {
            if (data instanceof Dictionary && "show_screen".equals((data as Dictionary)["action"])) {
                var baseUrl = _serverUrl;
                var lowerBase = baseUrl.toLower();
                if (lowerBase.find("http://") != 0 && lowerBase.find("https://") != 0) {
                    baseUrl = "http://" + baseUrl;
                }
                if (baseUrl.length() > 0 && baseUrl.substring(baseUrl.length() - 1, baseUrl.length()).equals("/")) {
                    baseUrl = baseUrl.substring(0, baseUrl.length() - 1);
                }
                var viewer = new ScreenViewerView(baseUrl, _authToken);
                WatchUi.pushView(viewer, new ScreenViewerDelegate(viewer), WatchUi.SLIDE_UP);
                return;
            }
            setTransientStatus("OK: " + label, 0x22C55E);
        } else if (responseCode == -104 && params != null && (Communications has :startSync)) {
            launchWifiSync(label, params as Dictionary<Object, Object>);
        } else if (responseCode == -1001) {
            setTransientStatus("HTTPS requis", 0xF97316);
        } else if (responseCode == -104) {
            setTransientStatus("Tel. deconnecte", 0xEF4444);
        } else if (responseCode == -101) {
            setTransientStatus("File pleine (-101)", 0xF97316);
        } else if (responseCode == -300) {
            setTransientStatus("Timeout (-300)", 0xF97316);
        } else {
            setTransientStatus("Err " + responseCode.toString(), 0xEF4444);
        }
    }

    private function setTransientStatus(msg as String, color as Number) as Void {
        _statusText = msg;
        _statusColor = color;
        _activeIndex = -1;
        WatchUi.requestUpdate();

        if (_statusTimer != null) {
            (_statusTimer as Timer.Timer).stop();
        }
        _statusTimer = new Timer.Timer();
        (_statusTimer as Timer.Timer).start(method(:resetStatus), 2500, false);
    }

    function resetStatus() as Void {
        _statusText = "< " + _modeName;
        _statusColor = _modeColor;
        _activeIndex = -1;
        WatchUi.requestUpdate();
    }

    private function readStringProp(key as String, fallback as String) as String {
        try {
            var val = Application.Properties.getValue(key);
            if (val != null && val instanceof String) {
                var s = val as String;
                if (s.length() > 0 || key.equals("authToken") || key.equals("wifiUrl")) {
                    return s;
                }
            }
        } catch (ex) {
        }
        return fallback;
    }

    private function readNumberProp(key as String, fallback as Number) as Number {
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

    private function readBoolProp(key as String, fallback as Boolean) as Boolean {
        try {
            var val = Application.Properties.getValue(key);
            if (val != null && val instanceof Boolean) {
                return val as Boolean;
            }
        } catch (ex) {
        }
        return fallback;
    }

    private function mapColor(colorIdx as Number) as Number {
        if (colorIdx == 1) {
            return 0x14B8A6; // Teal
        } else if (colorIdx == 2) {
            return 0x22C55E; // Green
        } else if (colorIdx == 3) {
            return 0xF97316; // Orange
        } else if (colorIdx == 4) {
            return 0xEF4444; // Red
        } else if (colorIdx == 5) {
            return 0xA855F7; // Purple
        }
        return 0x38BDF8; // Blue (default)
    }
}
