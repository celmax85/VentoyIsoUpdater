import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Drive selector card of the sidebar, bound to the DriveManager (`drives`):
// name, Ventoy version, number of other drives, space gauge.
Card {
    id: root
    property bool collapsed: false
    signal pickDrive()
    signal createDrive()

    readonly property var drive: drives.current
    readonly property bool hasDrive: drives.hasDrive
    readonly property int others: Math.max(0, drives.count - 1)
    readonly property real usedRatio: hasDrive && drive.totalBytes > 0 ? drive.usedBytes / drive.totalBytes : 0

    function subtitle() {
        if (!hasDrive) return drives.scanning ? qsTr("Recherche des clés…") : qsTr("Branche une clé Ventoy")
        var v = drive.ventoyVersion ? qsTr("Ventoy %1").arg(drive.ventoyVersion) : qsTr("Ventoy")
        if (others > 1) return qsTr("%1 · %2 autres clés").arg(v).arg(others)
        if (others === 1) return qsTr("%1 · 1 autre clé").arg(v)
        return v
    }

    padding: collapsed ? 6 : 12
    implicitHeight: col.implicitHeight + 2 * padding

    ColumnLayout {
        id: col
        width: parent.width
        spacing: 10

        AbstractButton {
            id: picker
            Layout.fillWidth: true
            implicitHeight: 42
            hoverEnabled: true
            focusPolicy: Qt.StrongFocus
            Accessible.role: Accessible.ComboBox
            Accessible.name: (root.hasDrive ? Fmt.driveName(root.drive) : qsTr("Choisir une clé")) + ", " + root.subtitle()
            onClicked: root.pickDrive()
            background: Rectangle {
                anchors.fill: parent
                anchors.margins: -4
                radius: Theme.radiusSmall
                color: picker.hovered ? Theme.hover : "transparent"
                border.width: picker.visualFocus ? 2 : 0
                border.color: Theme.focus
            }
            contentItem: RowLayout {
                spacing: 10
                Rectangle {
                    Layout.alignment: root.collapsed ? Qt.AlignHCenter : Qt.AlignLeft
                    width: 34; height: 34; radius: 9
                    color: root.hasDrive ? Theme.accentsoft : Theme.surface2
                    Icon { anchors.centerIn: parent; name: "usb"; color: root.hasDrive ? Theme.accent : Theme.muted }
                    Rectangle {  // updates dot, collapsed mode
                        visible: root.collapsed && root.hasDrive && root.drive.updates > 0
                        width: 8; height: 8; radius: 4
                        color: Theme.warn
                        anchors.right: parent.right; anchors.top: parent.top
                        anchors.margins: -2
                    }
                }
                ColumnLayout {
                    visible: !root.collapsed
                    Layout.fillWidth: true
                    spacing: 1
                    UiText {
                        Layout.fillWidth: true
                        text: root.hasDrive ? Fmt.driveName(root.drive) : qsTr("Aucune clé branchée")
                        font.weight: Font.DemiBold
                    }
                    UiText { Layout.fillWidth: true; px: 12; color: Theme.muted; text: root.subtitle() }
                }
                Icon { visible: !root.collapsed; name: "chevronDown"; size: 16; color: Theme.muted }
            }
            Tip { text: picker.Accessible.name; visible: root.collapsed && picker.hovered }
        }

        Rectangle {
            visible: !root.collapsed && root.hasDrive
            Layout.fillWidth: true
            implicitHeight: 6
            radius: 3
            color: Theme.surface2
            clip: true
            Accessible.role: Accessible.ProgressBar
            Accessible.name: qsTr("%1 libres").arg(Fmt.size(root.drive.freeBytes || 0))
            Rectangle {
                width: parent.width * root.usedRatio
                height: parent.height
                radius: 3
                color: root.usedRatio > 0.9 ? Theme.warn : Theme.accentbg
                Behavior on width { NumberAnimation { duration: Theme.normal } }
            }
        }

        RowLayout {
            visible: !root.collapsed
            Layout.fillWidth: true
            UiText {
                Layout.fillWidth: true
                px: 12
                color: Theme.muted
                text: root.hasDrive ? qsTr("%1 libres").arg(Fmt.size(root.drive.freeBytes)) : ""
            }
            AbstractButton {
                id: createLink
                hoverEnabled: true
                focusPolicy: Qt.StrongFocus
                Accessible.role: Accessible.Link
                Accessible.name: qsTr("Créer une clé")
                onClicked: root.createDrive()
                contentItem: UiText {
                    text: qsTr("+ Créer une clé")
                    px: 12
                    color: Theme.accent
                    font.weight: Font.DemiBold
                    font.underline: createLink.hovered || createLink.visualFocus
                }
                background: null
            }
        }
    }
}
