import Toybox.Lang;
import Toybox.WatchUi;

class PCRemoteDelegate extends WatchUi.InputDelegate {
    private var _view as PCRemoteView;

    function initialize(view as PCRemoteView) {
        InputDelegate.initialize();
        _view = view;
    }

    function onTap(clickEvent as WatchUi.ClickEvent) as Boolean {
        var coords = clickEvent.getCoordinates();
        if (coords.size() >= 2) {
            if (_view.isHeaderHit(coords[1])) {
                WatchUi.popView(WatchUi.SLIDE_DOWN);
                return true;
            }
            var idx = _view.hitTest(coords[0], coords[1]);
            if (idx >= 0) {
                _view.triggerButton(idx);
            }
        }
        return true;
    }

    function onSwipe(swipeEvent as WatchUi.SwipeEvent) as Boolean {
        if (swipeEvent.getDirection() == WatchUi.SWIPE_RIGHT) {
            WatchUi.popView(WatchUi.SLIDE_DOWN);
            return true;
        }
        return false;
    }

    function onKey(keyEvent as WatchUi.KeyEvent) as Boolean {
        var key = keyEvent.getKey();
        if (key == WatchUi.KEY_MENU) {
            SettingsMenu.openMainSettings();
            return true;
        } else if (key == WatchUi.KEY_ESC || key == WatchUi.KEY_LAP) {
            WatchUi.popView(WatchUi.SLIDE_DOWN);
            return true;
        } else if (key == WatchUi.KEY_ENTER || key == WatchUi.KEY_START) {
            _view.triggerButton(_view.getSelectedIndex());
            return true;
        } else if (key == WatchUi.KEY_DOWN) {
            _view.moveSelection(1);
            return true;
        } else if (key == WatchUi.KEY_UP) {
            _view.moveSelection(-1);
            return true;
        }
        return false;
    }
}
