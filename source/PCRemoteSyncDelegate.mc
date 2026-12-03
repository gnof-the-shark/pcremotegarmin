import Toybox.Application;
import Toybox.Application.Storage;
import Toybox.Communications;
import Toybox.Lang;

class PCRemoteSyncDelegate extends Communications.SyncDelegate {
    function initialize() {
        SyncDelegate.initialize();
    }

    function isSyncNeeded() as Boolean {
        var pending = Storage.getValue("pendingShortcut");
        return (pending != null);
    }

    function onStartSync() as Void {
        var pending = Storage.getValue("pendingShortcut");
        if (pending == null || !(pending instanceof Dictionary)) {
            Communications.notifySyncComplete(null);
            return;
        }

        var payload = pending as Dictionary;
        var url = payload["url"] as String;
        var params = payload["params"] as Dictionary<Object, Object>;

        Communications.notifySyncProgress(35);

        var options = {
            :method => Communications.HTTP_REQUEST_METHOD_POST,
            :headers => {
                "Content-Type" => Communications.REQUEST_CONTENT_TYPE_JSON
            },
            :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
        };

        Communications.makeWebRequest(url, params, options, method(:onSyncResponse));
    }

    function onStopSync() as Void {
        Communications.cancelAllRequests();
        Storage.deleteValue("pendingShortcut");
        Communications.notifySyncComplete("Annule");
    }

    function onSyncResponse(responseCode as Number, data as Communications.ContentType or Null) as Void {
        Storage.deleteValue("pendingShortcut");
        if (responseCode == 200) {
            Communications.notifySyncProgress(100);
            Communications.notifySyncComplete(null);
        } else if (responseCode == -1001) {
            Communications.notifySyncComplete("HTTPS requis");
        } else {
            Communications.notifySyncComplete("Err " + responseCode.toString());
        }
    }
}
