import Toybox.Application;
import Toybox.Communications;
import Toybox.Lang;
import Toybox.WatchUi;

class PCRemoteApp extends Application.AppBase {
    private var _modeView as ModeSelectView?;

    function initialize() {
        AppBase.initialize();
    }

    function onStart(state as Dictionary?) as Void {
    }

    function onStop(state as Dictionary?) as Void {
    }

    function getInitialView() as [Views] or [Views, InputDelegates] {
        var view = new ModeSelectView();
        _modeView = view;
        return [view, new ModeSelectDelegate(view)];
    }

    function getSyncDelegate() as Communications.SyncDelegate? {
        return new PCRemoteSyncDelegate();
    }

    function onSettingsChanged() as Void {
        var view = _modeView;
        if (view != null) {
            view.reloadSettings();
        }
        WatchUi.requestUpdate();
    }
}
