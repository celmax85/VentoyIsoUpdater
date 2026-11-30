import QtQuick
import QtQuick.Layouts

// Current download, bound to the DownloadQueue (`downloads`); hidden when
// the queue is empty.
Card {
    id: root
    property bool collapsed: false
    readonly property var item: downloads.current
    readonly property bool active: downloads.active
    readonly property real ratio: active && item.totalBytes > 0 ? item.doneBytes / item.totalBytes : 0
    readonly property bool paused: active && downloads.allPaused
    readonly property bool waiting: active && item.state === "queued"
    readonly property bool retrying: active && item.state === "waiting"
    signal openPanel()

    property real now: Date.now()
    Timer { interval: 1000; running: root.retrying; repeat: true; onTriggered: root.now = Date.now() }

    function detail() {
        if (!active || item.name === undefined) return ""
        if (paused) return qsTr("En pause · %1 sur %2").arg(Fmt.size(item.doneBytes)).arg(Fmt.size(item.totalBytes))
        if (waiting) return qsTr("En attente · %1").arg(Fmt.size(item.totalBytes))
        if (retrying) return qsTr("Connexion perdue · reprise dans %1 s")
                             .arg(Math.max(0, Math.round((item.retryAt - now) / 1000)))
        var eta = item.etaSeconds >= 0 ? " · " + Fmt.duration(item.etaSeconds) : ""
        return qsTr("%1 sur %2").arg(Fmt.size(item.doneBytes)).arg(Fmt.size(item.totalBytes)) + eta
    }

    visible: active
    padding: collapsed ? 6 : 12
    implicitHeight: col.implicitHeight + 2 * padding
    Accessible.name: active ? item.name + ", " + detail() : qsTr("Aucun téléchargement")
    Accessible.role: Accessible.Button
    Accessible.onPressAction: root.openPanel()

    MouseArea {   // under the pause button: the button keeps its own clicks
        anchors.fill: col
        cursorShape: Qt.PointingHandCursor
        onClicked: root.openPanel()
    }

    ColumnLayout {
        id: col
        width: parent.width
        spacing: 8

        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            visible: !root.collapsed
            Image {
                source: root.item.logo || ""
                visible: source !== ""
                sourceSize.width: 52
                sourceSize.height: 52
                Layout.preferredWidth: 26
                Layout.preferredHeight: 26
                fillMode: Image.PreserveAspectFit
                Accessible.ignored: true
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1
                UiText { Layout.fillWidth: true; px: 13; font.weight: Font.DemiBold; text: root.item.name || "" }
                UiText { Layout.fillWidth: true; px: 12; color: root.retrying ? Theme.warn : Theme.muted; text: root.detail() }
            }
            IconButton {
                size: 30
                iconName: root.paused ? "play" : "pause"
                label: root.paused ? qsTr("Reprendre") : qsTr("Mettre en pause")
                onClicked: downloads.togglePause()
            }
        }

        StripedBar {
            Layout.fillWidth: true
            value: root.ratio
            running: root.active && !root.paused && !root.waiting && !root.retrying
            barHeight: root.collapsed ? 6 : 8
            Accessible.name: qsTr("Progression du téléchargement")
        }

        RowLayout {
            Layout.fillWidth: true
            visible: !root.collapsed && (downloads.queuedCount > 0 || downloads.rateLimit > 0)
            UiText {
                Layout.fillWidth: true
                px: 12
                color: Theme.muted
                text: downloads.queuedCount > 0 ? qsTr("+ %1 en attente").arg(downloads.queuedCount) : ""
            }
            UiText {
                px: 12
                color: Theme.muted
                text: downloads.rateLimit > 0 ? qsTr("Limité à %1").arg(Fmt.rate(downloads.rateLimit)) : ""
            }
        }
    }
}
