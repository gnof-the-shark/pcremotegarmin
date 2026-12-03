import Toybox.Lang;
import Toybox.WatchUi;

class ModeSelectDelegate extends WatchUi.InputDelegate {
    private var _view as ModeSelectView;

    function initialize(view as ModeSelectView) {
        InputDelegate.initialize();
        _view = view;
    }

    function onSwipe(swipeEvent as WatchUi.SwipeEvent) as Boolean {
        var dir = swipeEvent.getDirection();
        if (dir == WatchUi.SWIPE_LEFT) {
            _view.nextMode();
            return true;
        } else if (dir == WatchUi.SWIPE_RIGHT) {
            _view.prevMode();
            return true;
        }
        return false;
    }

    function onTap(clickEvent as WatchUi.ClickEvent) as Boolean {
        var coords = clickEvent.getCoordinates();
        var w = _view.getScreenWidth();
        if (coords.size() >= 2 && w > 0) {
            var x = coords[0];
            if (x < (w * 20) / 100) {
                _view.prevMode();
                return true;
            } else if (x > (w * 80) / 100) {
                _view.nextMode();
                return true;
            }
        }
        _view.launchCurrentMode();
        return true;
    }

    function onKey(keyEvent as WatchUi.KeyEvent) as Boolean {
        var key = keyEvent.getKey();
        if (key == WatchUi.KEY_MENU) {
            SettingsMenu.openMainSettings();
            return true;
        } else if (key == WatchUi.KEY_ENTER || key == WatchUi.KEY_START) {
            _view.launchCurrentMode();
            return true;
        } else if (key == WatchUi.KEY_DOWN) {
            _view.nextMode();
            return true;
        } else if (key == WatchUi.KEY_UP) {
            _view.prevMode();
            return true;
        }
        return false;
    }
}
