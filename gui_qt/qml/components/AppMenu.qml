import QtQuick
import QtQuick.Controls.Basic

// Drop-down menu in the app's colours (light and dark).
Menu {
    id: root
    padding: 6
    implicitWidth: 240
    background: Rectangle {
        implicitWidth: root.implicitWidth
        radius: 12
        color: Theme.surface
        border.color: Theme.border
    }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.fast } }
    exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: Theme.fast } }
}
