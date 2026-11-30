import QtQuick
import QtQuick.Controls.Basic

// Styled tooltip; use as `Tip { text: ...; visible: hover.hovered }`.
ToolTip {
    id: tip
    delay: 500
    timeout: 6000
    padding: 8
    leftPadding: 10
    rightPadding: 10
    contentItem: UiText {
        text: tip.text
        px: 12
        color: Theme.dark ? Theme.bg : "#ffffff"
        elide: Text.ElideNone
    }
    background: Rectangle {
        radius: 8
        color: Theme.dark ? "#e7e9ed" : "#15181d"
    }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.fast } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Theme.fast } }
}
