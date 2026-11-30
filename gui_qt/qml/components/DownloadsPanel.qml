import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Every download of the queue: progress, pause / resume, cancel, retry,
// rate limit. Opened from the sidebar's download card.
Popup {
    id: root
    width: Math.min(420, parent ? parent.width - 32 : 420)
    padding: 16
    focus: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.fast } }
    exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: Theme.fast } }
    background: Rectangle { radius: 16; color: Theme.surface; border.color: Theme.border }

    // seconds left before an automatic retry
    property real now: Date.now()
    Timer { interval: 1000; running: root.visible; repeat: true; onTriggered: root.now = Date.now() }

    readonly property var limits: [0, 5, 10, 20, 50]

    function line(d) {
        switch (d.state) {
        case "queued": return qsTr("En attente · %1").arg(Fmt.size(d.totalBytes))
        case "paused": return qsTr("En pause · %1 sur %2").arg(Fmt.size(d.doneBytes)).arg(Fmt.size(d.totalBytes))
        case "waiting":
            var s = Math.max(0, Math.round((d.retryAt - root.now) / 1000))
            return qsTr("Connexion perdue · reprise dans %1 s").arg(s)
        case "done": return qsTr("Terminé · %1").arg(Fmt.size(d.totalBytes))
        case "failed":
            if (d.errorKind === "space") return qsTr("Pas assez de place sur la clé")
            if (d.errorKind === "checksum") return qsTr("Fichier abîmé pendant le téléchargement")
            if (d.errorKind === "disk") return qsTr("Impossible d'écrire sur la clé")
            if (d.errorKind === "network") return qsTr("Connexion impossible")
            return qsTr("Le serveur a refusé le téléchargement")
        }
        var eta = d.etaSeconds >= 0 ? " · " + Fmt.duration(d.etaSeconds) : ""
        return qsTr("%1 sur %2").arg(Fmt.size(d.doneBytes)).arg(Fmt.size(d.totalBytes))
               + (d.speed > 0 ? " · " + Fmt.rate(d.speed) : "") + eta
    }

    contentItem: ColumnLayout {
        spacing: 12
        Accessible.role: Accessible.Dialog
        Accessible.name: qsTr("Téléchargements")
        RowLayout {
            Layout.fillWidth: true
            UiText { Layout.fillWidth: true; Layout.minimumWidth: 0; text: qsTr("Téléchargements"); px: 16; font.weight: Font.Bold }
            AppButton {
                kind: "ghost"
                implicitHeight: 30
                text: qsTr("Effacer les terminés")
                visible: downloads.finishedCount > 0
                onClicked: downloads.clearFinished()
            }
        }
        UiText {
            visible: downloads.count === 0
            color: Theme.muted
            text: qsTr("Aucun téléchargement")
        }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(contentHeight, 340)
            clip: true
            spacing: 6
            model: downloads.model
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            delegate: Rectangle {
                id: item
                required property var model
                required property int downloadId
                readonly property string st: model.state
                readonly property real ratio: model.totalBytes > 0 ? model.doneBytes / model.totalBytes : 0
                width: ListView.view.width
                implicitHeight: col.implicitHeight + 20
                radius: 12
                color: st === "failed" ? Theme.dangersoft : st === "waiting" ? Theme.warnsoft : Theme.surface2
                Accessible.role: Accessible.ListItem
                Accessible.name: model.name + ", " + root.line(model)
                ColumnLayout {
                    id: col
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: 10
                    spacing: 6
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10
                        DistroLogo { logo: item.model.logo || ""; tint: Theme.accent; size: 28 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 1
                            UiText { Layout.fillWidth: true; font.weight: Font.DemiBold; px: 13; text: item.model.name }
                            UiText {
                                Layout.fillWidth: true
                                px: 12
                                color: item.st === "failed" ? Theme.danger : item.st === "waiting" ? Theme.warn : Theme.muted
                                text: root.line(item.model)
                            }
                        }
                        IconButton {
                            size: 28
                            visible: ["running", "queued", "waiting", "paused"].indexOf(item.st) >= 0
                            iconName: item.st === "paused" ? "play" : "pause"
                            label: item.st === "paused" ? qsTr("Reprendre") : qsTr("Mettre en pause")
                            onClicked: item.st === "paused" ? downloads.resume(item.downloadId) : downloads.pause(item.downloadId)
                        }
                        IconButton {
                            size: 28
                            visible: item.st === "failed"
                            iconName: "refresh"
                            label: qsTr("Réessayer")
                            onClicked: downloads.retry(item.downloadId)
                        }
                        IconButton {
                            size: 28
                            visible: item.st !== "done"
                            iconName: "close"
                            label: qsTr("Annuler le téléchargement")
                            onClicked: downloads.cancel(item.downloadId)
                        }
                    }
                    StripedBar {
                        Layout.fillWidth: true
                        visible: item.st !== "done" && item.st !== "queued"
                        value: item.ratio
                        running: item.st === "running"
                        barHeight: 6
                    }
                    UiText {
                        Layout.fillWidth: true
                        visible: item.st === "waiting" && item.model.doneBytes > 0
                        wrapMode: Text.WordWrap
                        px: 12
                        color: Theme.muted
                        text: qsTr("%1 sur %2 déjà téléchargés, rien n'est perdu.")
                              .arg(Fmt.size(item.model.doneBytes)).arg(Fmt.size(item.model.totalBytes))
                    }
                }
            }
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 8
            UiText { text: qsTr("Limite de débit"); color: Theme.muted; px: 13 }
            Segmented {
                Layout.fillWidth: true
                implicitWidth: 0      // never wider than the panel
                equal: true
                itemHeight: 30
                accessibleName: qsTr("Limite de débit")
                value: String(Math.round(downloads.rateLimit / (1024 * 1024)))
                options: root.limits.map(function (v) {
                    return { value: String(v), label: v === 0 ? qsTr("Aucune") : qsTr("%1 Mo/s").arg(v) }
                })
                onPicked: (v) => downloads.rateLimit = Number(v) * 1024 * 1024
            }
        }
    }
}
