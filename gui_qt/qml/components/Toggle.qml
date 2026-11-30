import QtQuick
import QtQuick.Controls.Basic

Switch {
    id: control
    property string accessibleName: ""
    focusPolicy: Qt.StrongFocus
    Accessible.name: accessibleName
    padding: 0
    implicitWidth: 40
    implicitHeight: 22
    indicator: Rectangle {
        x: 0
        y: 0
        implicitWidth: 40
        implicitHeight: 22
        radius: 11
        color: control.checked ? Theme.accentbg : Theme.surface2
        border.color: control.visualFocus ? Theme.focus : (control.checked ? Theme.accentbg : Theme.border)
        border.width: control.visualFocus ? 2 : 1
        opacity: control.enabled ? 1 : 0.5
        Behavior on color { ColorAnimation { duration: Theme.fast } }
        Rectangle {
            width: 16; height: 16; radius: 8
            y: 3
            x: control.checked ? parent.width - width - 3 : 3
            color: control.checked ? Theme.onaccent : Theme.muted
            Behavior on x { NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
        }
    }
    contentItem: Item {}
}
