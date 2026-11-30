import QtQuick
import QtQuick.Controls.Basic

// Square icon-only button; `label` is both the accessible name and the tooltip.
AbstractButton {
    id: root
    property string iconName: ""
    property string label: ""
    property int size: 32
    property int iconSize: 16
    property color iconColor: Theme.muted

    implicitWidth: size
    implicitHeight: size
    focusPolicy: Qt.StrongFocus
    hoverEnabled: true
    Accessible.role: Accessible.Button
    Accessible.name: label

    background: Rectangle {
        radius: Theme.radiusSmall
        color: root.down || root.hovered ? Theme.hover : "transparent"
        border.width: root.visualFocus ? 2 : 0
        border.color: Theme.focus
        Behavior on color { ColorAnimation { duration: Theme.fast } }
    }
    contentItem: Item {
        Icon {
            anchors.centerIn: parent
            name: root.iconName
            size: root.iconSize
            color: root.iconColor
        }
    }
    Tip { text: root.label; visible: root.hovered && root.label !== "" }
}
