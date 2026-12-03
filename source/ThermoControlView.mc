import Toybox.Attention;
import Toybox.Communications;
import Toybox.Graphics;
import Toybox.Lang;
import Toybox.WatchUi;

class ThermoControlView extends WatchUi.View {
    private var _temp as Number = 21;
    private var _power as Boolean = true;
    private var _mode as String = "heat";
    private var _deviceName as String = "THERMOPOMPE";
    private var _focusIdx as Number = 1; // 0:-, 1:+, 2:ON/OFF, 3:MODE
    private var _statusText as String = "Connexion...";
    private var _statusColor as Number = 0x06B6D4;
    private var _w as Number = 260;
    private var _h as Number = 260;

    function initialize() {
        View.initialize();
    }

    function onLayout(dc as Graphics.Dc) as Void {
        _w = dc.getWidth();
        _h = dc.getHeight();
    }

    function onShow() as Void {
        fetchStatus();
    }

    function onHide() as Void {
        Communications.cancelAllRequests();
    }

    function fetchStatus() as Void {
        var baseUrl = NetUtils.activeBaseUrl();
        if (baseUrl.length() == 0) {
            _statusText = "URL PC vide";
            _statusColor = 0xEF4444;
            WatchUi.requestUpdate();
            return;
        }
        _statusText = "Synchro...";
        _statusColor = 0x06B6D4;
        WatchUi.requestUpdate();

        var params = {} as Dictionary<Object, Object>;
        var tok = NetUtils.activeToken();
        if (tok.length() > 0) {
            params["token"] = tok;
        }
        var options = {
            :method => Communications.HTTP_REQUEST_METHOD_GET,
            :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
        };
        Communications.cancelAllRequests();
        Communications.makeWebRequest(baseUrl + "/api/smart/thermostat/status", params, options, method(:onStatusResponse));
    }

    function onStatusResponse(responseCode as Number, data as Communications.ContentType or Null) as Void {
        if (responseCode == 200 && data instanceof Dictionary) {
            var dict = data as Dictionary;
            applyStatusDict(dict);
            var conf = dict["configured"];
            if (conf instanceof Boolean && !(conf as Boolean)) {
                _statusText = "Config sur PC";
                _statusColor = 0xF97316;
            } else {
                _statusText = "Pret";
                _statusColor = 0x22C55E;
            }
        } else {
            _statusText = "Err " + responseCode.toString();
            _statusColor = 0xEF4444;
        }
        WatchUi.requestUpdate();
    }

    private function applyStatusDict(dict as Dictionary) as Void {
        if (dict["temp"] instanceof Number) {
            _temp = dict["temp"] as Number;
        }
        if (dict["power"] instanceof Boolean) {
            _power = dict["power"] as Boolean;
        }
        if (dict["mode"] instanceof String) {
            _mode = dict["mode"] as String;
        }
        if (dict["device_name"] instanceof String && (dict["device_name"] as String).length() > 0) {
            _deviceName = (dict["device_name"] as String).toUpper();
        }
    }

    function moveFocus(delta as Number) as Void {
        _focusIdx = (_focusIdx + delta + 4) % 4;
        WatchUi.requestUpdate();
    }

    function activateFocused() as Void {
        if (_focusIdx == 0) {
            adjustTemp(-1);
        } else if (_focusIdx == 1) {
            adjustTemp(1);
        } else if (_focusIdx == 2) {
            togglePower();
        } else {
            cycleMode();
        }
    }

    function adjustTemp(delta as Number) as Void {
        _temp += delta;
        if (_temp < 16) { _temp = 16; }
        if (_temp > 30) { _temp = 30; }
        _power = true;
        sendControl({ "power" => true, "temp" => _temp });
    }

    function togglePower() as Void {
        _power = !_power;
        sendControl({ "power" => _power });
    }

    function cycleMode() as Void {
        if (_mode.equals("heat")) {
            _mode = "cool";
        } else if (_mode.equals("cool")) {
            _mode = "auto";
        } else {
            _mode = "heat";
        }
        _power = true;
        sendControl({ "power" => true, "mode" => _mode });
    }

    private function sendControl(extra as Dictionary<Object, Object>) as Void {
        if (Attention has :vibrate) {
            Attention.vibrate([new Attention.VibeProfile(35, 45)]);
        }
        var baseUrl = NetUtils.activeBaseUrl();
        if (baseUrl.length() == 0) {
            _statusText = "URL PC vide";
            _statusColor = 0xEF4444;
            WatchUi.requestUpdate();
            return;
        }
        _statusText = "Envoi...";
        _statusColor = 0xFACC15;
        WatchUi.requestUpdate();

        var params = extra;
        var tok = NetUtils.activeToken();
        if (tok.length() > 0) {
            params["token"] = tok;
        }
        var options = {
            :method => Communications.HTTP_REQUEST_METHOD_POST,
            :headers => { "Content-Type" => Communications.REQUEST_CONTENT_TYPE_JSON },
            :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
        };
        Communications.cancelAllRequests();
        Communications.makeWebRequest(baseUrl + "/api/smart/thermostat/control", params, options, method(:onControlResponse));
    }

    function onControlResponse(responseCode as Number, data as Communications.ContentType or Null) as Void {
        if (responseCode == 200 && data instanceof Dictionary) {
            applyStatusDict(data as Dictionary);
            _statusText = _power ? (_temp.toString() + "C " + modeLabel()) : "Eteinte";
            _statusColor = 0x22C55E;
        } else {
            _statusText = "Err " + responseCode.toString();
            _statusColor = 0xEF4444;
        }
        WatchUi.requestUpdate();
    }

    private function modeLabel() as String {
        if (_mode.equals("heat")) { return "CHAUD"; }
        if (_mode.equals("cool")) { return "FROID"; }
        return "AUTO";
    }

    private function modeColor() as Number {
        if (!_power) { return 0x64748B; }
        if (_mode.equals("heat")) { return 0xF97316; }
        if (_mode.equals("cool")) { return 0x38BDF8; }
        return 0x22C55E;
    }

    function onUpdate(dc as Graphics.Dc) as Void {
        _w = dc.getWidth();
        _h = dc.getHeight();
        var cx = _w / 2;

        dc.setColor(0x050814, 0x050814);
        dc.clear();

        // Header
        dc.setColor(0x06B6D4, Graphics.COLOR_TRANSPARENT);
        dc.drawText(cx, (_h * 10) / 100, Graphics.FONT_XTINY, "< " + _deviceName, Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);

        // Temperature row: [-]  21°C  [+]
        var rowY = (_h * 38) / 100;
        var btnSize = (_w * 19) / 100;
        var margin = (_w * 10) / 100;
        drawBtn(dc, margin, rowY - btnSize / 2, btnSize, btnSize, "-", 0x1E293B, 0xF8FAFC, _focusIdx == 0);
        drawBtn(dc, _w - margin - btnSize, rowY - btnSize / 2, btnSize, btnSize, "+", 0x1E293B, 0xF8FAFC, _focusIdx == 1);

        var accent = modeColor();
        dc.setColor(accent, Graphics.COLOR_TRANSPARENT);
        dc.drawText(cx, rowY - 4, Graphics.FONT_NUMBER_MILD, _temp.toString() + "°", Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        dc.setColor(0x94A3B8, Graphics.COLOR_TRANSPARENT);
        dc.drawText(cx, rowY + (_h * 13) / 100, Graphics.FONT_XTINY, _power ? modeLabel() : "ETEINTE", Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);

        // Bottom controls: [ON / OFF]  [MODE]
        var botY = (_h * 64) / 100;
        var botH = (_h * 16) / 100;
        var botW = (_w * 34) / 100;
        var gap = (_w * 6) / 100;
        var leftX = cx - botW - gap / 2;
        var rightX = cx + gap / 2;

        drawBtn(dc, leftX, botY, botW, botH, _power ? "ON" : "OFF", _power ? 0x22C55E : 0x334155, _power ? 0x052E16 : 0xF8FAFC, _focusIdx == 2);
        drawBtn(dc, rightX, botY, botW, botH, modeLabel(), 0x1E293B, accent, _focusIdx == 3);

        // Footer
        dc.setColor(_statusColor, Graphics.COLOR_TRANSPARENT);
        dc.drawText(cx, (_h * 90) / 100, Graphics.FONT_XTINY, _statusText, Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
    }

    private function drawBtn(dc as Graphics.Dc, x as Number, y as Number, w as Number, h as Number, lbl as String, fill as Number, fg as Number, focused as Boolean) as Void {
        dc.setColor(fill, Graphics.COLOR_TRANSPARENT);
        dc.fillRoundedRectangle(x, y, w, h, 10);
        dc.setPenWidth(focused ? 3 : 1);
        dc.setColor(focused ? 0xF8FAFC : 0x334155, Graphics.COLOR_TRANSPARENT);
        dc.drawRoundedRectangle(x, y, w, h, 10);
        dc.setPenWidth(1);
        dc.setColor(fg, Graphics.COLOR_TRANSPARENT);
        dc.drawText(x + w / 2, y + h / 2, Graphics.FONT_XTINY, lbl, Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
    }

    function handleTap(px as Number, py as Number) as Boolean {
        if (py < (_h * 16) / 100) {
            WatchUi.popView(WatchUi.SLIDE_DOWN);
            return true;
        }
        if (py >= (_h * 22) / 100 && py <= (_h * 56) / 100) {
            if (px < (_w * 38) / 100) {
                adjustTemp(-1);
                return true;
            } else if (px > (_w * 62) / 100) {
                adjustTemp(1);
                return true;
            }
        }
        if (py >= (_h * 60) / 100 && py <= (_h * 84) / 100) {
            if (px < _w / 2) {
                togglePower();
            } else {
                cycleMode();
            }
            return true;
        }
        return false;
    }
}
