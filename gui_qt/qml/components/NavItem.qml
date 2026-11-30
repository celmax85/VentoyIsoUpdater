import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Entry of the main navigation. In collapsed mode only the icon shows
// (badge becomes a dot, the label moves to the tooltip).
AbstractButton {
    id: root
    property string iconName: ""
    property bool active: false
    property bool collapsed: false
    property int badge: 0
    property string badgeLabel: ""

    implicitHeight: 42
    focusPolicy: Qt.StrongFocus
    hoverEnabled: true
    Accessible.role: Accessible.PageTab
    Accessible.name: badge > 0 ? text + ", " + badgeLabel : text
    Accessible.selected: active

    background: Rectangle {
        radius: Theme.radiusButton
        color: root.active ? Theme.accentsoft : (root.hovered ? Theme.hover : "transparent")
        border.width: root.visualFocus ? 2 : 0
        border.color: Theme.focus
        Behavior on color { ColorAnimation { duration: Theme.fast } }
    }

    contentItem: Item {
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: root.collapsed ? 0 : 12
            anchors.rightMargin: root.collapsed ? 0 : 12
            spacing: 12
            visible: !root.collapsed
            Icon { name: root.iconName; size: 18; color: root.active ? Theme.accent : Theme.muted }
            UiText {
                Layout.fillWidth: true
                text: root.text
                color: root.active ? Theme.accent : Theme.muted
                font.weight: root.active ? Font.DemiBold : Font.Medium
            }
            Rectangle {
                visible: root.badge > 0
                implicitHeight: 20
                implicitWidth: Math.max(20, badgeText.implicitWidth + 12)
                radius: 10
                color: Theme.warnsoft
                UiText {
                    id: badgeText
                    anchors.centerIn: parent
                    text: root.badge
                    px: 12
                    color: Theme.warn
                    font.weight: Font.Bold
                }
            }
        }
        Item {
            anchors.fill: parent
            visible: root.collapsed
            Icon {
                anchors.centerIn: parent
                name: root.iconName
                size: 18
                color: root.active ? Theme.accent : Theme.muted
            }
            Rectangle {
                visible: root.badge > 0
                width: 8; height: 8; radius: 4
                color: Theme.warn
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.horizontalCenterOffset: 9
                anchors.verticalCenter: parent.verticalCenter
                anchors.verticalCenterOffset: -8
            }
        }
    }
    Tip { text: root.text; visible: root.collapsed && root.hovered }
}
