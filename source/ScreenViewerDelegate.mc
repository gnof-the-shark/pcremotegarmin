import Toybox.Lang;
import Toybox.WatchUi;

class ScreenViewerDelegate extends WatchUi.InputDelegate {
    private var _view as ScreenViewerView;

    function initialize(view as ScreenViewerView) {
        InputDelegate.initialize();
        _view = view;
    }

    function onSwipe(swipeEvent as WatchUi.SwipeEvent) as Boolean {
        var dir = swipeEvent.getDirection();
        if (dir == WatchUi.SWIPE_LEFT) {
            _view.pan(0.35f, 0.0f);
            return true;
        } else if (dir == WatchUi.SWIPE_RIGHT) {
            _view.pan(-0.35f, 0.0f);
            return true;
        } else if (dir == WatchUi.SWIPE_UP) {
            _view.pan(0.0f, 0.35f);
            return true;
        } else if (dir == WatchUi.SWIPE_DOWN) {
            _view.pan(0.0f, -0.35f);
            return true;
        }
        return false;
    }

    function onTap(clickEvent as WatchUi.ClickEvent) as Boolean {
        _view.cycleZoom();
        return true;
    }

    function onKey(keyEvent as WatchUi.KeyEvent) as Boolean {
        var key = keyEvent.getKey();
        if (key == WatchUi.KEY_ESC || key == WatchUi.KEY_LAP) {
            WatchUi.popView(WatchUi.SLIDE_DOWN);
            return true;
        } else if (key == WatchUi.KEY_ENTER || key == WatchUi.KEY_START) {
            _view.refresh();
            return true;
        }
        return false;
    }
}