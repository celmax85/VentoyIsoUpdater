import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// An entry of AppMenu: optional icon, check mark, danger colour.
MenuItem {
    id: root
    property string iconName: ""
    property bool danger: false
    property bool current: false
    implicitHeight: 36
    leftPadding: 10
    rightPadding: 10
    Accessible.name: text
    contentItem: RowLayout {
        spacing: 10
        Icon {
            visible: root.iconName !== "" || root.current
            name: root.current ? "check" : root.iconName
            size: 15
            color: root.danger ? Theme.danger : (root.current ? Theme.accent : Theme.muted)
        }
        UiText {
            Layout.fillWidth: true
            text: root.text
            px: 13
            elide: Text.ElideRight
            color: !root.enabled ? Theme.faint : root.danger ? Theme.danger : Theme.text
            font.weight: root.current ? Font.DemiBold : Font.Normal
        }
    }
    background: Rectangle {
        radius: 8
        color: root.highlighted ? (root.danger ? Theme.dangersoft : Theme.hover) : "transparent"
    }
}
