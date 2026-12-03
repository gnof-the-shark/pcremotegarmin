import Toybox.Lang;
import Toybox.WatchUi;

class LampControlDelegate extends WatchUi.InputDelegate {
    private var _view as LampControlView;

    function initialize(view as LampControlView) {
        InputDelegate.initialize();
        _view = view;
    }

    function onTap(clickEvent as WatchUi.ClickEvent) as Boolean {
        var coords = clickEvent.getCoordinates();
        if (coords.size() >= 2) {
            return _view.handleTap(coords[0], coords[1]);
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
        if (key == WatchUi.KEY_ESC || key == WatchUi.KEY_LAP) {
            WatchUi.popView(WatchUi.SLIDE_DOWN);
            return true;
        } else if (key == WatchUi.KEY_ENTER || key == WatchUi.KEY_START) {
            _view.activateFocused();
            return true;
        } else if (key == WatchUi.KEY_DOWN) {
            _view.moveFocus(1);
            return true;
        } else if (key == WatchUi.KEY_UP) {
            _view.moveFocus(-1);
            return true;
        } else if (key == WatchUi.KEY_MENU) {
            _view.nextLamp();
            return true;
        }
        return false;
    }
}
