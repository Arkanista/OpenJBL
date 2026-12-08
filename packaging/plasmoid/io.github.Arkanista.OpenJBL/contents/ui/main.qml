import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.plasma.plasmoid
import "i18n.js" as I18n

PlasmoidItem {
    id: root

    readonly property string effectiveLang: I18n.resolveLang(
        Plasmoid.configuration.language,
        Qt.locale().name
    )
    readonly property string helperPath: decodeURIComponent(
        Qt.resolvedUrl("../code/openjbl_plasmoid_helper.py").toString().replace(/^file:\/\//, "")
    )
    readonly property string iconSource: Qt.resolvedUrl("../icons/openjbl.svg").toString()

    property bool hasData: false
    property bool connected: false
    property bool earbudsConnected: false
    property bool permissionDenied: false
    property bool demoMode: false
    property bool appRunning: false
    property string statusCode: "disconnected"
    property string deviceName: ""
    property string hidrawPath: ""
    property string chipName: ""
    property string firmware: ""
    property string ancMode: "unknown"
    property string sourceKind: "none"

    property var battLeft: null
    property var battRight: null
    property var battCase: null
    property real battUpdatedAt: 0

    property bool audioAvailable: false
    property string audioCard: ""
    property int audioOutVol: 0
    property bool audioOutMuted: false
    property int audioMicVol: 0
    property bool audioMicMuted: false

    property bool busy: false

    function tr(key) {
        return I18n.tr(effectiveLang, key);
    }

    function shellQuote(text) {
        return "'" + String(text).replace(/'/g, "'\\''") + "'";
    }

    function batteryColor(pct) {
        if (pct === null || pct === undefined || isNaN(pct)) {
            return Kirigami.Theme.disabledTextColor;
        }
        if (pct >= 40) {
            return "#22C55E";
        }
        if (pct >= 20) {
            return "#F59E0B";
        }
        return "#EF4444";
    }

    function statusColor(code) {
        if (code === "connected") {
            return "#22C55E";
        }
        if (code === "in_case" || code === "hid_open" || code === "permission_denied") {
            return "#F59E0B";
        }
        if (code === "demo") {
            return "#3B82F6";
        }
        return Kirigami.Theme.disabledTextColor;
    }

    function statusLabel() {
        return tr("status_" + statusCode);
    }

    function ancLabel(mode) {
        return tr("anc_" + (mode || "unknown"));
    }

    function ancShortLabel(mode) {
        return tr("anc_short_" + (mode || "unknown"));
    }

    function formatBattery(pct) {
        if (pct === null || pct === undefined || isNaN(pct)) {
            return "--%";
        }
        return Math.round(pct) + "%";
    }

    function formatBatteryCompact(pct) {
        if (pct === null || pct === undefined || isNaN(pct)) {
            return "--";
        }
        return Math.round(pct) + "%";
    }

    function formatUpdatedTime() {
        if (battUpdatedAt <= 0) {
            return tr("never");
        }
        var d = new Date(battUpdatedAt * 1000);
        return Qt.formatTime(d, "hh:mm:ss");
    }

    function shortDeviceName() {
        if (!deviceName) {
            return "OpenJBL";
        }
        return deviceName.replace(/^.*?\bjbl\s+/i, "").trim() || "OpenJBL";
    }

    function applyStatusPayload(payload) {
        if (!payload || payload.schema !== 1) {
            return;
        }
        hasData = true;
        connected = Boolean(payload.connected);
        earbudsConnected = Boolean(payload.earbuds_connected);
        permissionDenied = Boolean(payload.permission_denied);
        demoMode = Boolean(payload.demo);
        appRunning = Boolean(payload.app_running);
        statusCode = payload.status_code || "disconnected";
        deviceName = payload.device_name || "";
        hidrawPath = payload.hidraw_path || "";
        chipName = payload.chip_name || "";
        firmware = payload.firmware || "";
        ancMode = payload.anc_mode || "unknown";
        sourceKind = payload.source || "none";

        var batt = payload.battery || {};
        battLeft = (batt.left !== undefined && batt.left !== null) ? Number(batt.left) : null;
        battRight = (batt.right !== undefined && batt.right !== null) ? Number(batt.right) : null;
        battCase = (batt.case !== undefined && batt.case !== null) ? Number(batt.case) : null;
        battUpdatedAt = Number(batt.updated_at || 0);

        var audio = payload.audio || {};
        audioAvailable = Boolean(audio.available);
        audioCard = audio.card_name || "";
        audioOutVol = Number(audio.output_volume || 0);
        audioOutMuted = Boolean(audio.output_muted);
        audioMicVol = Number(audio.mic_volume || 0);
        audioMicMuted = Boolean(audio.mic_muted);
    }

    function runHelper(args) {
        var cmd = "python3 " + shellQuote(helperPath) + " " + args.join(" ");
        executable.connectSource(cmd);
    }

    function pollStatus() {
        var args = ["--status"];
        if (Plasmoid.configuration.allowStandaloneProbe) {
            args.push("--allow-probe");
        }
        runHelper(args);
    }

    function requestRefresh() {
        busy = true;
        var args = ["--refresh"];
        if (Plasmoid.configuration.allowStandaloneProbe) {
            args.push("--allow-probe");
        }
        runHelper(args);
    }

    function requestSetAnc(mode) {
        busy = true;
        ancMode = mode;
        var args = ["--set-anc", shellQuote(mode)];
        if (Plasmoid.configuration.allowStandaloneProbe) {
            args.push("--allow-probe");
        }
        runHelper(args);
    }

    function requestOpenApp() {
        runHelper(["--open-app"]);
    }

    Plasmoid.icon: "openjbl"
    Plasmoid.status: (connected || demoMode) ? PlasmaCore.Types.ActiveStatus : PlasmaCore.Types.PassiveStatus
    Plasmoid.toolTipMainText: deviceName ? deviceName : "OpenJBL"
    Plasmoid.toolTipSubText: {
        var lines = [statusLabel()];
        if (earbudsConnected || demoMode || battLeft !== null || battRight !== null || battCase !== null) {
            lines.push(
                tr("short_left") + ": " + formatBattery(battLeft)
                + "  •  " + tr("short_right") + ": " + formatBattery(battRight)
                + "  •  " + tr("short_case") + ": " + formatBattery(battCase)
            );
        }
        if (earbudsConnected || demoMode) {
            lines.push("ANC: " + ancLabel(ancMode));
        }
        if (audioAvailable) {
            lines.push(
                tr("audio_output") + ": "
                + (audioOutMuted ? tr("audio_muted") : (audioOutVol + "%"))
            );
        }
        return lines.join("\n");
    }

    Plasma5Support.DataSource {
        id: executable
        engine: "executable"
        connectedSources: []

        onNewData: function(sourceName, data) {
            var out = (data && data["stdout"]) ? String(data["stdout"]).trim() : "";
            executable.disconnectSource(sourceName);
            root.busy = false;
            if (!out) {
                return;
            }
            try {
                var parsed = JSON.parse(out);
                if (parsed.schema === 1) {
                    root.applyStatusPayload(parsed);
                } else if (parsed.mode !== undefined) {
                    ancFollowUpTimer.restart();
                }
            } catch (err) {
                // Ignore malformed output cleanly
            }
        }
    }

    Timer {
        id: ancFollowUpTimer
        interval: 450
        repeat: false
        onTriggered: root.pollStatus()
    }

    Timer {
        id: pollTimer
        interval: Math.max(2, Plasmoid.configuration.pollIntervalSec) * 1000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: root.pollStatus()
    }

    compactRepresentation: CompactRepresentation {
        rootItem: root
    }

    fullRepresentation: FullRepresentation {
        rootItem: root
    }
}
