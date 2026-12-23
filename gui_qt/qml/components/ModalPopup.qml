import QtQuick
import QtQuick.Controls.Basic

// Common look of the centered dialogs (V2-Moments).
Popup {
    id: root
    modal: true
    focus: true
    width: Math.min(440, parent ? parent.width - 48 : 440)
    padding: 22
    // never taller than the window: the dialogs' lists shrink and scroll
    height: parent ? Math.min(implicitHeight, parent.height - 32) : implicitHeight
    x: parent ? Math.round((parent.width - width) / 2) : 0
    y: parent ? Math.max(16, Math.round((parent.height - height) / 3)) : 0
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, Theme.dark ? 0.5 : 0.28) }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.normal } }
    exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: Theme.fast } }
    background: Rectangle { radius: 18; color: Theme.surface; border.color: Theme.border }
}
