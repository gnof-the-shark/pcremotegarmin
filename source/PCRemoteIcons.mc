import Toybox.Graphics;
import Toybox.Lang;

module PCRemoteIcons {
    function drawIcon(dc as Graphics.Dc, iconId as Number, cx as Number, cy as Number, size as Number, color as Number) as Void {
        dc.setColor(color, Graphics.COLOR_TRANSPARENT);
        var r = size / 2;
        if (r < 4) {
            r = 4;
        }

        if (iconId == 0) {
            // Play / Pause
            var tri = [
                [cx - r, cy - (r * 3) / 4],
                [cx - r, cy + (r * 3) / 4],
                [cx + 1, cy]
            ];
            dc.fillPolygon(tri);
            var barW = (r / 3) > 2 ? (r / 3) : 2;
            dc.fillRectangle(cx + 3, cy - (r * 3) / 4, barW, (r * 3) / 2);
            dc.fillRectangle(cx + 5 + barW, cy - (r * 3) / 4, barW, (r * 3) / 2);
        } else if (iconId == 1) {
            // Volume +
            drawSpeaker(dc, cx - r / 3, cy, r);
            dc.setPenWidth(2);
            var px = cx + r / 2 + 1;
            var pr = r / 3;
            dc.drawLine(px - pr, cy, px + pr, cy);
            dc.drawLine(px, cy - pr, px, cy + pr);
            dc.setPenWidth(1);
        } else if (iconId == 2) {
            // Volume -
            drawSpeaker(dc, cx - r / 3, cy, r);
            dc.setPenWidth(2);
            var mx = cx + r / 2 + 1;
            var mr = r / 3;
            dc.drawLine(mx - mr, cy, mx + mr, cy);
            dc.setPenWidth(1);
        } else if (iconId == 3) {
            // Mute
            drawSpeaker(dc, cx - r / 3, cy, r);
            dc.setPenWidth(2);
            var xx = cx + r / 2 + 1;
            var xr = r / 3;
            dc.drawLine(xx - xr, cy - xr, xx + xr, cy + xr);
            dc.drawLine(xx - xr, cy + xr, xx + xr, cy - xr);
            dc.setPenWidth(1);
        } else if (iconId == 4) {
            // Next >>|
            var t1 = [
                [cx - r, cy - (r * 2) / 3],
                [cx - r, cy + (r * 2) / 3],
                [cx - 1, cy]
            ];
            var t2 = [
                [cx - 1, cy - (r * 2) / 3],
                [cx - 1, cy + (r * 2) / 3],
                [cx + r - 3, cy]
            ];
            dc.fillPolygon(t1);
            dc.fillPolygon(t2);
            dc.fillRectangle(cx + r - 2, cy - (r * 2) / 3, 3, (r * 4) / 3);
        } else if (iconId == 5) {
            // Prev |<<
            dc.fillRectangle(cx - r, cy - (r * 2) / 3, 3, (r * 4) / 3);
            var p1 = [
                [cx + 1, cy - (r * 2) / 3],
                [cx + 1, cy + (r * 2) / 3],
                [cx - r + 3, cy]
            ];
            var p2 = [
                [cx + r, cy - (r * 2) / 3],
                [cx + r, cy + (r * 2) / 3],
                [cx + 1, cy]
            ];
            dc.fillPolygon(p1);
            dc.fillPolygon(p2);
        } else if (iconId == 6) {
            // Lock
            dc.setPenWidth(2);
            dc.drawArc(cx, cy - r / 4, r / 2, Graphics.ARC_COUNTER_CLOCKWISE, 0, 180);
            dc.setPenWidth(1);
            dc.fillRoundedRectangle(cx - (r * 3) / 4, cy - 1, (r * 3) / 2, r, 3);
        } else if (iconId == 7) {
            // Camera / Screenshot
            dc.setPenWidth(2);
            dc.drawRoundedRectangle(cx - r, cy - (r * 2) / 3, r * 2, (r * 4) / 3, 3);
            dc.drawCircle(cx, cy, r / 2);
            dc.fillCircle(cx, cy, r / 5);
            dc.setPenWidth(1);
        } else if (iconId == 8) {
            // Microphone
            dc.fillRoundedRectangle(cx - r / 3, cy - r, (r * 2) / 3, (r * 4) / 3, r / 3);
            dc.setPenWidth(2);
            dc.drawArc(cx, cy + 1, (r * 2) / 3, Graphics.ARC_CLOCKWISE, 0, 180);
            dc.drawLine(cx, cy + (r * 2) / 3, cx, cy + r);
            dc.drawLine(cx - r / 2, cy + r, cx + r / 2, cy + r);
            dc.setPenWidth(1);
        } else if (iconId == 9) {
            // Lightning / Custom Macro
            var bolt = [
                [cx + 1, cy - r],
                [cx - (r * 2) / 3, cy + 1],
                [cx, cy + 1],
                [cx - 1, cy + r],
                [cx + (r * 2) / 3, cy - 1],
                [cx, cy - 1]
            ];
            dc.fillPolygon(bolt);
        } else if (iconId == 10) {
            // Monitor / Desktop
            dc.setPenWidth(2);
            dc.drawRectangle(cx - r, cy - (r * 3) / 4, r * 2, (r * 5) / 4);
            dc.drawLine(cx, cy + r / 2, cx, cy + r);
            dc.drawLine(cx - r / 2, cy + r, cx + r / 2, cy + r);
            dc.setPenWidth(1);
        } else {
            // Power (11 or fallback)
            dc.setPenWidth(2);
            dc.drawArc(cx, cy + 1, (r * 3) / 4, Graphics.ARC_COUNTER_CLOCKWISE, 125, 55);
            dc.drawLine(cx, cy - r, cx, cy);
            dc.setPenWidth(1);
        }
    }

    function drawSpeaker(dc as Graphics.Dc, cx as Number, cy as Number, r as Number) as Void {
        var boxW = r / 3;
        var boxH = (r * 2) / 3;
        dc.fillRectangle(cx - r / 2, cy - boxH / 2, boxW, boxH);
        var cone = [
            [cx - r / 2 + boxW - 1, cy - boxH / 2],
            [cx - r / 2 + boxW - 1, cy + boxH / 2],
            [cx + r / 3, cy + (r * 3) / 4],
            [cx + r / 3, cy - (r * 3) / 4]
        ];
        dc.fillPolygon(cone);
    }
}
