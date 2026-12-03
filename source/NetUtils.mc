import Toybox.Application;
import Toybox.Lang;
import Toybox.System;

module NetUtils {
    function readStringProp(key as String, fallback as String) as String {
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

    function readNumberProp(key as String, fallback as Number) as Number {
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

    function readBoolProp(key as String, fallback as Boolean) as Boolean {
        try {
            var val = Application.Properties.getValue(key);
            if (val != null && val instanceof Boolean) {
                return val as Boolean;
            }
        } catch (ex) {
        }
        return fallback;
    }

    function normalizeBaseUrl(rawUrl as String) as String {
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
        return baseUrl;
    }

    function activeBaseUrl() as String {
        var serverUrl = readStringProp("serverUrl", "http://192.168.1.100:8765");
        var wifiUrl = readStringProp("wifiUrl", "");
        var deviceSettings = System.getDeviceSettings();
        if (!deviceSettings.phoneConnected && wifiUrl.length() > 0) {
            return normalizeBaseUrl(wifiUrl);
        }
        return normalizeBaseUrl(serverUrl);
    }

    function activeToken() as String {
        return readStringProp("authToken", "");
    }
}
