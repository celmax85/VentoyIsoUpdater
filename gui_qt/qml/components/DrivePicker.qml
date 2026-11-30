import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Drive selector of V2-Moments: every detected drive (Ctrl 1..9), then
// "+ Créer une clé", "Renommer cette clé" and "Rechercher à nouveau".
Popup {
    id: root
    signal createDrive()
    signal renameDrive()

    modal: true
    focus: true
    width: 340
    padding: 6
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    Overlay.modal: Rectangle { color: "transparent" }
    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.fast }
        NumberAnimation { property: "scale"; from: 0.98; to: 1; duration: Theme.fast }
    }
    exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: Theme.fast } }
    onOpened: list.forceActiveFocus()

    background: Rectangle {
        radius: 16
        color: Theme.surface
        border.color: Theme.border
        Rectangle {  // 0 12px 32px shadow, approximated
            z: -1
            anchors.fill: parent
            anchors.margins: -1
            anchors.topMargin: 4
            radius: 17
            color: Qt.rgba(0, 0, 0, Theme.dark ? 0.35 : 0.08)
        }
    }

    function line(ventoy, updates, state) {
        var v = ventoy ? qsTr("Ventoy %1").arg(ventoy) : qsTr("Ventoy")
        if (state === "unknown") return qsTr("%1 · pas encore vérifiée").arg(v)
        if (updates > 0) return updates === 1 ? qsTr("%1 · 1 mise à jour").arg(v) : qsTr("%1 · %2 mises à jour").arg(v).arg(updates)
        return qsTr("%1 · à jour").arg(v)
    }

    contentItem: ColumnLayout {
        spacing: 2
        Accessible.role: Accessible.List
        Accessible.name: qsTr("Choisir une clé")

        UiText {
            visible: drives.count === 0
            Layout.fillWidth: true
            Layout.margins: 12
            text: drives.scanning ? qsTr("Recherche des clés…") : qsTr("Aucune clé Ventoy branchée")
            color: Theme.muted
        }

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(contentHeight, 9 * 58)
            visible: drives.count > 0
            clip: true
            spacing: 2
            model: drives.model
            currentIndex: drives.currentIndex
            keyNavigationEnabled: true
            boundsBehavior: Flickable.StopAtBounds
            Keys.onReturnPressed: { drives.select(currentIndex); root.close() }
            delegate: AbstractButton {
                id: row
                required property int index
                required property var model
                required property string ventoyVersion
                required property int updates
                required property string checkState
                required property int shortcut
                readonly property bool current: index === drives.currentIndex
                width: ListView.view.width
                implicitHeight: 56
                hoverEnabled: true
                focusPolicy: Qt.NoFocus
                Accessible.role: Accessible.ListItem
                readonly property string title: Fmt.driveName(model)
                Accessible.name: title + ", " + root.line(ventoyVersion, updates, checkState)
                Accessible.selected: current
                onClicked: { drives.select(index); root.close() }
                background: Rectangle {
                    radius: 10
                    color: row.current ? Theme.accentsoft
                         : (row.hovered || row.ListView.isCurrentItem && list.activeFocus) ? Theme.hover : "transparent"
                    // keyboard: the list has the focus, arrows move the current row
                    border.width: row.ListView.isCurrentItem && list.activeFocus ? 2 : 0
                    border.color: Theme.focus
                }
                contentItem: RowLayout {
                    spacing: 12
                    Rectangle {
                        Layout.leftMargin: 6
                        width: 34; height: 34; radius: 9
                        color: Theme.accentsoft
                        Icon { anchors.centerIn: parent; name: "usb"; color: Theme.accent }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        UiText { Layout.fillWidth: true; text: row.title; font.weight: Font.DemiBold }
                        UiText { Layout.fillWidth: true; text: root.line(row.ventoyVersion, row.updates, row.checkState); px: 12; color: Theme.muted }
                    }
                    Rectangle {
                        width: 8; height: 8; radius: 4
                        color: row.checkState === "unknown" ? Theme.faint : (row.updates > 0 ? Theme.warn : Theme.ok)
                    }
                    Kbd { visible: row.shortcut > 0; text: "Ctrl " + row.shortcut; Layout.rightMargin: 6 }
                }
            }
        }

        Rectangle { Layout.fillWidth: true; Layout.margins: 4; Layout.topMargin: 6; Layout.bottomMargin: 6; height: 1; color: Theme.border }

        MenuRow {
            iconName: "plus"
            text: qsTr("Créer une clé")
            accent: true
            onClicked: { root.close(); root.createDrive() }
        }
        MenuRow {
            visible: drives.hasDrive
            iconName: "text"
            text: qsTr("Renommer cette clé")
            onClicked: { root.close(); root.renameDrive() }
        }
        MenuRow {
            iconName: "refresh"
            text: drives.scanning ? qsTr("Recherche des clés…") : qsTr("Rechercher à nouveau")
            enabled: !drives.scanning
            onClicked: drives.rescan()
        }
    }

    component MenuRow: AbstractButton {
        id: mr
        property string iconName: ""
        property bool accent: false
        Layout.fillWidth: true
        implicitHeight: 42
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.role: Accessible.MenuItem
        Accessible.name: text
        background: Rectangle {
            radius: 10
            color: mr.hovered ? Theme.hover : "transparent"
            border.width: mr.visualFocus ? 2 : 0
            border.color: Theme.focus
        }
        contentItem: RowLayout {
            spacing: 12
            opacity: mr.enabled ? 1 : 0.6
            Icon { Layout.leftMargin: 12; name: mr.iconName; color: mr.accent ? Theme.accent : Theme.muted }
            UiText {
                Layout.fillWidth: true
                text: mr.text
                color: mr.accent ? Theme.accent : Theme.text
                font.weight: mr.accent ? Font.DemiBold : Font.Medium
            }
        }
    }
}
