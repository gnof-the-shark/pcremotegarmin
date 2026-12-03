import Toybox.Application;
import Toybox.Attention;
import Toybox.Graphics;
import Toybox.Lang;
import Toybox.Math;
import Toybox.Timer;
import Toybox.WatchUi;

class ModeSelectView extends WatchUi.View {
    private var _modes as Array<Dictionary> = [] as Array<Dictionary>;
    private var _modeIdx as Number = 0;
    private var _angle1 as Number = 0;
    private var _angle2 as Number = 180;
    private var _pulsePhase as Number = 0;
    private var _slideOffset as Number = 0;
    private var _spinBoost as Number = 0;
    private var _launchFlash as Boolean = false;
    private var _animTimer as Timer.Timer?;
    private var _screenW as Number = 260;

    function initialize() {
        View.initialize();
        reloadSettings();
    }

    function onLayout(dc as Graphics.Dc) as Void {
        _screenW = dc.getWidth();
    }

    function onShow() as Void {
        reloadSettings();
        _launchFlash = false;
        startAnimTimer();
    }

    function onHide() as Void {
        stopAnimTimer();
    }

    private function startAnimTimer() as Void {
        stopAnimTimer();
        _animTimer = new Timer.Timer();
        (_animTimer as Timer.Timer).start(method(:onAnimTick), 55, true);
    }

    private function stopAnimTimer() as Void {
        if (_animTimer != null) {
            (_animTimer as Timer.Timer).stop();
            _animTimer = null;
        }
    }

    function onAnimTick() as Void {
        var speed1 = 4 + _spinBoost;
        var speed2 = 6 + _spinBoost;
        _angle1 = (_angle1 + speed1) % 360;
        _angle2 = (_angle2 - speed2 + 360) % 360;
        _pulsePhase = (_pulsePhase + 1) % 24;

        if (_spinBoost > 0) {
            _spinBoost -= 2;
            if (_spinBoost < 0) {
                _spinBoost = 0;
            }
        }

        if (_slideOffset != 0) {
            _slideOffset = (_slideOffset * 5) / 10;
            if (_slideOffset > -4 && _slideOffset < 4) {
                _slideOffset = 0;
            }
        }

        WatchUi.requestUpdate();
    }

    function reloadSettings() as Void {
        var defaults = [
            { :enabled => true, :name => "CODAGE", :color => 0 },
            { :enabled => true, :name => "MUSIQUE", :color => 5 },
            { :enabled => true, :name => "SPY", :color => 2 },
            { :enabled => false, :name => "MODE 4", :color => 3 },
            { :enabled => false, :name => "MODE 5", :color => 1 },
            { :enabled => false, :name => "MODE 6", :color => 4 }
        ];
        var updated = [] as Array<Dictionary>;
        for (var i = 0; i < 6; i++) {
            var n = (i + 1).toString();
            var def = defaults[i] as Dictionary;
            var enabled = readBoolProp("mode" + n + "Enabled", def[:enabled] as Boolean);
            if (!enabled) {
                continue;
            }
            var name = readStringProp("mode" + n + "Name", def[:name] as String);
            var colIdx = readNumberProp("mode" + n + "Color", def[:color] as Number);
            updated.add({
                :kind => :remote,
                :modeNum => i + 1,
                :name => name,
                :color => mapColor(colIdx),
                :dimColor => mapDimColor(colIdx)
            });
        }
        if (readBoolProp("tuyaModeEnabled", true)) {
            updated.add({ :kind => :lamp, :modeNum => 0, :name => "LAMPE RGB", :color => 0xFACC15, :dimColor => 0x713F12 });
        }
        if (readBoolProp("thermoModeEnabled", true)) {
            updated.add({ :kind => :thermo, :modeNum => 0, :name => "THERMOPOMPE", :color => 0x06B6D4, :dimColor => 0x164E63 });
        }
        if (updated.size() == 0) {
            updated.add({ :kind => :remote, :modeNum => 1, :name => "CODAGE", :color => mapColor(0), :dimColor => mapDimColor(0) });
        }
        _modes = updated;
        if (_modeIdx >= _modes.size()) {
            _modeIdx = 0;
        }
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

    function nextMode() as Void {
        if (_modes.size() <= 1) {
            return;
        }
        _modeIdx = (_modeIdx + 1) % _modes.size();
        _slideOffset = _screenW / 2;
        _spinBoost = 16;
        if (Attention has :vibrate) {
            Attention.vibrate([new Attention.VibeProfile(25, 35)]);
        }
        WatchUi.requestUpdate();
    }

    function prevMode() as Void {
        if (_modes.size() <= 1) {
            return;
        }
        _modeIdx = (_modeIdx - 1 + _modes.size()) % _modes.size();
        _slideOffset = -(_screenW / 2);
        _spinBoost = 16;
        if (Attention has :vibrate) {
            Attention.vibrate([new Attention.VibeProfile(25, 35)]);
        }
        WatchUi.requestUpdate();
    }

    function launchCurrentMode() as Void {
        _launchFlash = true;
        if (Attention has :vibrate) {
            Attention.vibrate([new Attention.VibeProfile(60, 80)]);
        }
        WatchUi.requestUpdate();

        var mode = _modes[_modeIdx] as Dictionary;
        var kind = mode[:kind] as Symbol;
        if (kind == :lamp) {
            var lv = new LampControlView();
            WatchUi.pushView(lv, new LampControlDelegate(lv), WatchUi.SLIDE_UP);
            return;
        }
        if (kind == :thermo) {
            var tv = new ThermoControlView();
            WatchUi.pushView(tv, new ThermoControlDelegate(tv), WatchUi.SLIDE_UP);
            return;
        }
        var modeNum = mode[:modeNum] as Number;
        var remoteView = new PCRemoteView(modeNum);
        WatchUi.pushView(remoteView, new PCRemoteDelegate(remoteView), WatchUi.SLIDE_UP);
    }

    function getScreenWidth() as Number {
        return _screenW;
    }

    function onUpdate(dc as Graphics.Dc) as Void {
        var w = dc.getWidth();
        var h = dc.getHeight();
        _screenW = w;

        dc.setColor(0x050814, 0x050814);
        dc.clear();

        if (_modes.size() == 0) {
            return;
        }

        var mode = _modes[_modeIdx] as Dictionary;
        var accent = mode[:color] as Number;
        var dimAccent = mode[:dimColor] as Number;
        var modeName = mode[:name] as String;

        var cx = w / 2;
        var cy = h / 2;
        var minDim = (w < h) ? w : h;

        // 1. Subtle outer HUD track ring
        dc.setPenWidth(1);
        dc.setColor(dimAccent, Graphics.COLOR_TRANSPARENT);
        dc.drawCircle(cx, cy, (minDim * 45) / 100);
        dc.drawCircle(cx, cy, (minDim * 34) / 100);

        // 2. Rotating segmented outer spy arcs
        var rOuter = (minDim * 45) / 100;
        dc.setPenWidth(3);
        dc.setColor(accent, Graphics.COLOR_TRANSPARENT);
        dc.drawArc(cx, cy, rOuter, Graphics.ARC_COUNTER_CLOCKWISE, _angle1, (_angle1 + 70) % 360);
        dc.drawArc(cx, cy, rOuter, Graphics.ARC_COUNTER_CLOCKWISE, (_angle1 + 180) % 360, (_angle1 + 250) % 360);

        // 3. Counter-rotating inner HUD arcs (pulsing width)
        var rInner = (minDim * 38) / 100;
        var innerPen = (_pulsePhase < 12) ? 2 : 3;
        dc.setPenWidth(innerPen);
        dc.setColor(0xE2E8F0, Graphics.COLOR_TRANSPARENT);
        dc.drawArc(cx, cy, rInner, Graphics.ARC_COUNTER_CLOCKWISE, _angle2, (_angle2 + 45) % 360);
        dc.setColor(accent, Graphics.COLOR_TRANSPARENT);
        dc.drawArc(cx, cy, rInner, Graphics.ARC_COUNTER_CLOCKWISE, (_angle2 + 120) % 360, (_angle2 + 210) % 360);

        // 4. Cardinal radar ticks
        dc.setPenWidth(2);
        dc.setColor(accent, Graphics.COLOR_TRANSPARENT);
        var tickIn = (minDim * 41) / 100;
        var tickOut = (minDim * 47) / 100;
        dc.drawLine(cx, cy - tickOut, cx, cy - tickIn);
        dc.drawLine(cx - tickOut, cy, cx - tickIn, cy);
        dc.drawLine(cx + tickIn, cy, cx + tickOut, cy);
        dc.setPenWidth(1);

        // 5. Center MODE header + animated sliding Mode Name
        var textX = cx + _slideOffset;
        dc.setColor(accent, Graphics.COLOR_TRANSPARENT);
        dc.drawText(textX, (h * 28) / 100, Graphics.FONT_XTINY, "MODE", Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);

        dc.setColor(0xF8FAFC, Graphics.COLOR_TRANSPARENT);
        var nameFont = (w <= 260) ? Graphics.FONT_SMALL : Graphics.FONT_MEDIUM;
        dc.drawText(textX, (h * 43) / 100, nameFont, modeName, Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);

        // 6. Left / right subtle navigation chevrons
        dc.setColor(dimAccent, Graphics.COLOR_TRANSPARENT);
        dc.drawText((w * 11) / 100, (h * 43) / 100, Graphics.FONT_SMALL, "<", Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        dc.drawText((w * 89) / 100, (h * 43) / 100, Graphics.FONT_SMALL, ">", Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);

        // 7. Mode indicator dots
        var dotY = (h * 56) / 100;
        var dotGap = 14;
        var startDotX = cx - ((_modes.size() - 1) * dotGap) / 2;
        for (var i = 0; i < _modes.size(); i++) {
            var dx = startDotX + i * dotGap;
            if (i == _modeIdx) {
                dc.setColor(accent, Graphics.COLOR_TRANSPARENT);
                dc.fillCircle(dx, dotY, 4);
            } else {
                dc.setColor(0x334155, Graphics.COLOR_TRANSPARENT);
                dc.fillCircle(dx, dotY, 3);
            }
        }

        // 8. Spy movie LAUNCH button
        var btnW = (w * 46) / 100;
        var btnH = (h * 16) / 100;
        var btnX = cx - btnW / 2;
        var btnY = (h * 66) / 100;

        var btnFill = _launchFlash ? accent : 0x0F172A;
        var btnText = _launchFlash ? 0x050814 : 0xF8FAFC;
        dc.setColor(btnFill, Graphics.COLOR_TRANSPARENT);
        dc.fillRoundedRectangle(btnX, btnY, btnW, btnH, 12);

        dc.setPenWidth(2);
        dc.setColor(accent, Graphics.COLOR_TRANSPARENT);
        dc.drawRoundedRectangle(btnX, btnY, btnW, btnH, 12);
        dc.setPenWidth(1);

        dc.setColor(btnText, Graphics.COLOR_TRANSPARENT);
        dc.drawText(cx, btnY + btnH / 2, Graphics.FONT_SMALL, "LAUNCH", Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
    }

    private function readStringProp(key as String, fallback as String) as String {
        try {
            var val = Application.Properties.getValue(key);
            if (val != null && val instanceof String) {
                var s = val as String;
                if (s.length() > 0) {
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
        return 0x38BDF8; // Blue
    }

    private function mapDimColor(colorIdx as Number) as Number {
        if (colorIdx == 1) {
            return 0x0F4C46;
        } else if (colorIdx == 2) {
            return 0x14532D;
        } else if (colorIdx == 3) {
            return 0x7C2D12;
        } else if (colorIdx == 4) {
            return 0x7F1D1D;
        } else if (colorIdx == 5) {
            return 0x4C1D95;
        }
        return 0x0C4A6E;
    }
}
