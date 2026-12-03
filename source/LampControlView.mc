import Toybox.Attention;
import Toybox.Communications;
import Toybox.Graphics;
import Toybox.Lang;
import Toybox.WatchUi;

class LampControlView extends WatchUi.View {
    private var _lights as Array<Dictionary> = [] as Array<Dictionary>;
    private var _lightIdx as Number = 0;
    private var _isOn as Boolean = false;
    private var _brightness as Number = 80;
    private var _selectedColorIdx as Number = 0;
    private var _focusIdx as Number = 0; // 0:ON/OFF, 1:Bri-, 2:Bri+, 3..10:Colors
    private var _statusText as String = "Connexion...";
    private var _statusColor as Number = 0xFACC15;
    private var _w as Number = 260;
    private var _h as Number = 260;

    // [label, displayHex, r, g, b, isWhite]
    private var _palette as Array<Dictionary>;

    function initialize() {
        View.initialize();
        _palette = [
            { :name => "Blanc",  :hex => 0xF8FAFC, :r => 255, :g => 255, :b => 255, :w => true },
            { :name => "Rouge",  :hex => 0xEF4444, :r => 255, :g => 0,   :b => 0,   :w => false },
            { :name => "Orange", :hex => 0xF97316, :r => 255, :g => 110, :b => 0,   :w => false },
            { :name => "Jaune",  :hex => 0xFACC15, :r => 255, :g => 220, :b => 0,   :w => false },
            { :name => "Vert",   :hex => 0x22C55E, :r => 0,   :g => 255, :b => 40,  :w => false },
            { :name => "Cyan",   :hex => 0x06B6D4, :r => 0,   :g => 220, :b => 255, :w => false },
            { :name => "Bleu",   :hex => 0x3B82F6, :r => 20,  :g => 80,  :b => 255, :w => false },
            { :name => "Violet", :hex => 0xA855F7, :r => 180, :g => 30,  :b => 255, :w => false }
        ];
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
        _statusText = "Synchro Tuya...";
        _statusColor = 0xFACC15;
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
        Communications.makeWebRequest(baseUrl + "/api/smart/tuya/status", params, options, method(:onStatusResponse));
    }

    function onStatusResponse(responseCode as Number, data as Communications.ContentType or Null) as Void {
        if (responseCode == 200 && data instanceof Dictionary) {
            var dict = data as Dictionary;
            var conn = dict["connected"];
            if (conn instanceof Boolean && !(conn as Boolean)) {
                _statusText = "Lier Tuya sur PC";
                _statusColor = 0xF97316;
                WatchUi.requestUpdate();
                return;
            }
            var lights = dict["lights"];
            if (lights instanceof Array && (lights as Array).size() > 0) {
                _lights = lights as Array<Dictionary>;
                if (_lightIdx >= _lights.size()) {
                    _lightIdx = 0;
                }
                applyDeviceDict(_lights[_lightIdx] as Dictionary);
                _statusText = "Pret";
                _statusColor = 0x22C55E;
            } else {
                _statusText = "Aucune lampe";
                _statusColor = 0xF97316;
            }
        } else {
            _statusText = "Err " + responseCode.toString();
            _statusColor = 0xEF4444;
        }
        WatchUi.requestUpdate();
    }

    private function applyDeviceDict(dev as Dictionary) as Void {
        var onObj = dev["on"];
        if (onObj instanceof Boolean) {
            _isOn = onObj as Boolean;
        }
        var briObj = dev["brightness"];
        if (briObj instanceof Number) {
            _brightness = briObj as Number;
        }
    }

    function nextLamp() as Void {
        if (_lights.size() > 1) {
            _lightIdx = (_lightIdx + 1) % _lights.size();
            applyDeviceDict(_lights[_lightIdx] as Dictionary);
            WatchUi.requestUpdate();
        }
    }

    function moveFocus(delta as Number) as Void {
        var total = 3 + _palette.size();
        _focusIdx = (_focusIdx + delta + total) % total;
        WatchUi.requestUpdate();
    }

    function activateFocused() as Void {
        if (_focusIdx == 0) {
            togglePower();
        } else if (_focusIdx == 1) {
            adjustBrightness(-20);
        } else if (_focusIdx == 2) {
            adjustBrightness(20);
        } else {
            selectColor(_focusIdx - 3);
        }
    }

    function togglePower() as Void {
        _isOn = !_isOn;
        sendControl({ "power" => _isOn });
    }

    function adjustBrightness(delta as Number) as Void {
        _brightness += delta;
        if (_brightness < 10) { _brightness = 10; }
        if (_brightness > 100) { _brightness = 100; }
        _isOn = true;
        sendControl({ "power" => true, "brightness" => _brightness });
    }

    function selectColor(idx as Number) as Void {
        if (idx < 0 || idx >= _palette.size()) {
            return;
        }
        _selectedColorIdx = idx;
        _isOn = true;
        var col = _palette[idx] as Dictionary;
        if (col[:w] as Boolean) {
            sendControl({ "power" => true, "white" => true, "brightness" => _brightness });
        } else {
            sendControl({
                "power" => true,
                "brightness" => _brightness,
                "rgb" => [col[:r] as Number, col[:g] as Number, col[:b] as Number]
            });
        }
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
        if (_lights.size() > 0 && _lightIdx < _lights.size()) {
            var dev = _lights[_lightIdx] as Dictionary;
            if (dev["id"] != null) {
                params["device_id"] = dev["id"] as String;
            }
        }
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
        Communications.makeWebRequest(baseUrl + "/api/smart/tuya/control", params, options, method(:onControlResponse));
    }

    function onControlResponse(responseCode as Number, data as Communications.ContentType or Null) as Void {
        if (responseCode == 200 && data instanceof Dictionary) {
            var dev = (data as Dictionary)["device"];
            if (dev instanceof Dictionary) {
                applyDeviceDict(dev as Dictionary);
            }
            _statusText = _isOn ? "Allumee" : "Eteinte";
            _statusColor = 0x22C55E;
        } else {
            _statusText = "Err " + responseCode.toString();
            _statusColor = 0xEF4444;
        }
        WatchUi.requestUpdate();
    }

    function onUpdate(dc as Graphics.Dc) as Void {
        _w = dc.getWidth();
        _h = dc.getHeight();
        var cx = _w / 2;

        dc.setColor(0x050814, 0x050814);
        dc.clear();

        // Header
        var lampName = "LAMPE RGB";
        if (_lights.size() > 0 && _lightIdx < _lights.size()) {
            var nm = (_lights[_lightIdx] as Dictionary)["name"];
            if (nm instanceof String && (nm as String).length() > 0) {
                lampName = nm as String;
            }
        }
        dc.setColor(0xFACC15, Graphics.COLOR_TRANSPARENT);
        dc.drawText(cx, (_h * 9) / 100, Graphics.FONT_XTINY, "< " + lampName, Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);

        // 1. Power Toggle Pill
        var pwrW = (_w * 54) / 100;
        var pwrH = (_h * 15) / 100;
        var pwrX = cx - pwrW / 2;
        var pwrY = (_h * 18) / 100;
        var pwrFill = _isOn ? 0x22C55E : 0x1E293B;
        var pwrText = _isOn ? 0x052E16 : 0xF8FAFC;
        dc.setColor(pwrFill, Graphics.COLOR_TRANSPARENT);
        dc.fillRoundedRectangle(pwrX, pwrY, pwrW, pwrH, 12);
        dc.setPenWidth((_focusIdx == 0) ? 3 : 1);
        dc.setColor((_focusIdx == 0) ? 0xF8FAFC : 0x475569, Graphics.COLOR_TRANSPARENT);
        dc.drawRoundedRectangle(pwrX, pwrY, pwrW, pwrH, 12);
        dc.setPenWidth(1);
        dc.setColor(pwrText, Graphics.COLOR_TRANSPARENT);
        dc.drawText(cx, pwrY + pwrH / 2, Graphics.FONT_XTINY, _isOn ? "ON" : "OFF", Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);

        // 2. Brightness row: [-] [==== 80% ====] [+]
        var briY = (_h * 38) / 100;
        var briH = (_h * 14) / 100;
        var btnSide = briH;
        var rowMargin = (_w * 12) / 100;
        var minusX = rowMargin;
        var plusX = _w - rowMargin - btnSide;
        var barX = minusX + btnSide + 6;
        var barW = plusX - barX - 6;

        drawMiniBtn(dc, minusX, briY, btnSide, briH, "-", _focusIdx == 1);
        drawMiniBtn(dc, plusX, briY, btnSide, briH, "+", _focusIdx == 2);

        dc.setColor(0x1E293B, Graphics.COLOR_TRANSPARENT);
        dc.fillRoundedRectangle(barX, briY, barW, briH, 8);
        var fillW = (barW * _brightness) / 100;
        if (fillW > 4) {
            dc.setColor((_palette[_selectedColorIdx] as Dictionary)[:hex] as Number, Graphics.COLOR_TRANSPARENT);
            dc.fillRoundedRectangle(barX, briY, fillW, briH, 8);
        }
        dc.setColor(0xF8FAFC, Graphics.COLOR_TRANSPARENT);
        dc.drawText(barX + barW / 2, briY + briH / 2, Graphics.FONT_XTINY, _brightness.toString() + "%", Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);

        // 3. Color swatches (2 rows of 4)
        var r = (_w * 5) / 100;
        if (r < 8) { r = 8; }
        var colGap = (_w * 17) / 100;
        var startX = cx - (3 * colGap) / 2;
        var row1Y = (_h * 63) / 100;
        var row2Y = (_h * 77) / 100;
        for (var i = 0; i < _palette.size(); i++) {
            var cIdx = i % 4;
            var sx = startX + cIdx * colGap;
            var sy = (i < 4) ? row1Y : row2Y;
            var hex = (_palette[i] as Dictionary)[:hex] as Number;
            dc.setColor(hex, Graphics.COLOR_TRANSPARENT);
            dc.fillCircle(sx, sy, r);
            if (i == _selectedColorIdx || _focusIdx == (3 + i)) {
                dc.setPenWidth((_focusIdx == (3 + i)) ? 3 : 2);
                dc.setColor(0xF8FAFC, Graphics.COLOR_TRANSPARENT);
                dc.drawCircle(sx, sy, r + 3);
                dc.setPenWidth(1);
            }
        }

        // Status footer
        dc.setColor(_statusColor, Graphics.COLOR_TRANSPARENT);
        dc.drawText(cx, (_h * 91) / 100, Graphics.FONT_XTINY, _statusText, Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
    }

    private function drawMiniBtn(dc as Graphics.Dc, x as Number, y as Number, w as Number, h as Number, lbl as String, focused as Boolean) as Void {
        dc.setColor(0x1E293B, Graphics.COLOR_TRANSPARENT);
        dc.fillRoundedRectangle(x, y, w, h, 8);
        dc.setPenWidth(focused ? 3 : 1);
        dc.setColor(focused ? 0xF8FAFC : 0x38BDF8, Graphics.COLOR_TRANSPARENT);
        dc.drawRoundedRectangle(x, y, w, h, 8);
        dc.setPenWidth(1);
        dc.setColor(0xF8FAFC, Graphics.COLOR_TRANSPARENT);
        dc.drawText(x + w / 2, y + h / 2, Graphics.FONT_SMALL, lbl, Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
    }

    function handleTap(px as Number, py as Number) as Boolean {
        if (py < (_h * 15) / 100) {
            if (_lights.size() > 1 && px > (_w * 65) / 100) {
                nextLamp();
                return true;
            }
            WatchUi.popView(WatchUi.SLIDE_DOWN);
            return true;
        }
        if (py >= (_h * 17) / 100 && py <= (_h * 35) / 100) {
            togglePower();
            return true;
        }
        if (py >= (_h * 36) / 100 && py <= (_h * 55) / 100) {
            if (px < (_w * 35) / 100) {
                adjustBrightness(-20);
            } else if (px > (_w * 65) / 100) {
                adjustBrightness(20);
            } else {
                var pct = ((px - (_w * 20) / 100) * 100) / ((_w * 60) / 100);
                if (pct < 10) { pct = 10; }
                if (pct > 100) { pct = 100; }
                _brightness = pct;
                _isOn = true;
                sendControl({ "power" => true, "brightness" => _brightness });
            }
            return true;
        }
        if (py >= (_h * 56) / 100 && py <= (_h * 86) / 100) {
            var cx = _w / 2;
            var colGap = (_w * 17) / 100;
            var startX = cx - (3 * colGap) / 2;
            var rowIdx = (py < (_h * 70) / 100) ? 0 : 4;
            var bestC = 0;
            var bestDist = 9999;
            for (var c = 0; c < 4; c++) {
                var sx = startX + c * colGap;
                var d = (px > sx) ? (px - sx) : (sx - px);
                if (d < bestDist) {
                    bestDist = d;
                    bestC = c;
                }
            }
            selectColor(rowIdx + bestC);
            return true;
        }
        return false;
    }
}
