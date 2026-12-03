import Toybox.Communications;
import Toybox.Graphics;
import Toybox.Lang;
import Toybox.WatchUi;

class ScreenViewerView extends WatchUi.View {
    private var _baseUrl as String;
    private var _token as String;
    private var _cx as Float = 0.5f;
    private var _cy as Float = 0.5f;
    private var _zoom as Float = 1.0f;
    private var _pixels as Array<Number> or Null = null;
    private var _imgW as Number = 0;
    private var _imgH as Number = 0;
    private var _lut as Array<Number>;
    private var _status as String = "Chargement...";
    private var _w as Number = 390;
    private var _h as Number = 390;

    function initialize(baseUrl as String, token as String) {
        View.initialize();
        _baseUrl = baseUrl;
        _token = token;
        _lut = new Array<Number>[128];
        for (var i = 0; i < 128; i++) {
            _lut[i] = 0;
        }
        var alpha = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/".toUtf8Array();
        for (var idx = 0; idx < 64; idx++) {
            var ch = alpha[idx] as Number;
            var r = ((idx >> 4) & 3) * 85;
            var g = ((idx >> 2) & 3) * 85;
            var b = (idx & 3) * 85;
            _lut[ch] = (r << 16) | (g << 8) | b;
        }
    }

    function onLayout(dc as Graphics.Dc) as Void {
        _w = dc.getWidth();
        _h = dc.getHeight();
    }

    function onShow() as Void {
        fetchTile(false);
    }

    function onHide() as Void {
        Communications.cancelAllRequests();
    }

    function refresh() as Void {
        fetchTile(true);
    }

    function pan(dx as Float, dy as Float) as Void {
        _cx += dx / _zoom;
        _cy += dy / _zoom;
        if (_cx < 0.05f) { _cx = 0.05f; }
        if (_cx > 0.95f) { _cx = 0.95f; }
        if (_cy < 0.05f) { _cy = 0.05f; }
        if (_cy > 0.95f) { _cy = 0.95f; }
        fetchTile(false);
    }

    function cycleZoom() as Void {
        if (_zoom < 1.5f) {
            _zoom = 2.5f;
        } else if (_zoom < 3.2f) {
            _zoom = 4.0f;
        } else {
            _zoom = 1.0f;
            _cx = 0.5f;
            _cy = 0.5f;
        }
        fetchTile(false);
    }

    private function fetchTile(fresh as Boolean) as Void {
        _status = fresh ? "Capture..." : "Chargement...";
        WatchUi.requestUpdate();

        var reqSize = (_w >= 300) ? 90 : 64;
        var url = _baseUrl + "/screen_json";
        var params = {
            "cx" => _cx.format("%.2f"),
            "cy" => _cy.format("%.2f"),
            "zoom" => _zoom.format("%.1f"),
            "w" => reqSize.toString(),
            "h" => reqSize.toString(),
            "fresh" => fresh ? "1" : "0"
        } as Dictionary<Object, Object>;

        if (_token.length() > 0) {
            params["token"] = _token;
        }

        var options = {
            :method => Communications.HTTP_REQUEST_METHOD_GET,
            :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
        };

        Communications.cancelAllRequests();
        Communications.makeWebRequest(url, params, options, method(:onScreenReceived));
    }

    function onScreenReceived(responseCode as Number, data as Dictionary or String or Null) as Void {
        if (responseCode == 200 && data instanceof Dictionary) {
            var dict = data as Dictionary;
            var wObj = dict["w"];
            var hObj = dict["h"];
            var dObj = dict["d"];
            if (wObj instanceof Number && hObj instanceof Number && dObj instanceof String) {
                _imgW = wObj as Number;
                _imgH = hObj as Number;
                _pixels = (dObj as String).toUtf8Array();
                _status = "";
            } else {
                _status = "Format invalide";
            }
        } else {
            _status = "Err " + responseCode.toString();
        }
        WatchUi.requestUpdate();
    }

    function onUpdate(dc as Graphics.Dc) as Void {
        _w = dc.getWidth();
        _h = dc.getHeight();
        dc.setColor(0x000000, 0x000000);
        dc.clear();

        if (_pixels != null && _imgW > 0 && _imgH > 0) {
            var bytes = _pixels as Array<Number>;
            var need = _imgW * _imgH;
            if (bytes.size() >= need) {
                var minDim = (_w < _h) ? _w : _h;
                var scale = minDim / _imgW;
                if (scale < 1) { scale = 1; }
                var drawW = _imgW * scale;
                var drawH = _imgH * scale;
                var ox = (_w - drawW) / 2;
                var oy = (_h - drawH) / 2;

                for (var y = 0; y < _imgH; y++) {
                    var row = y * _imgW;
                    var py = oy + y * scale;
                    var x = 0;
                    while (x < _imgW) {
                        var code = bytes[row + x] as Number;
                        var color = (code >= 0 && code < 128) ? _lut[code] : 0;
                        var run = 1;
                        while (x + run < _imgW && (bytes[row + x + run] as Number) == code) {
                            run++;
                        }
                        if (color != 0) {
                            dc.setColor(color, color);
                            dc.fillRectangle(ox + x * scale, py, run * scale, scale);
                        }
                        x += run;
                    }
                }
            }
        }

        if (_status.length() > 0) {
            dc.setColor(0x0B1120, 0x0B1120);
            dc.fillRoundedRectangle(_w / 4, _h / 2 - 18, _w / 2, 36, 8);
            dc.setColor(0x38BDF8, Graphics.COLOR_TRANSPARENT);
            dc.drawText(_w / 2, _h / 2, Graphics.FONT_XTINY, _status, Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        } else {
            var badge = _zoom.format("%.1f") + "x";
            dc.setColor(0x0B1120, 0x0B1120);
            dc.fillRoundedRectangle(_w / 2 - 28, _h - 32, 56, 22, 6);
            dc.setColor(0x38BDF8, Graphics.COLOR_TRANSPARENT);
            dc.drawText(_w / 2, _h - 21, Graphics.FONT_XTINY, badge, Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        }
    }
}