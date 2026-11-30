import QtQuick
import QtQuick.Layouts

// Short message at the bottom of the window (errors of background actions).
Rectangle {
    id: root
    property string kind: "info"
    property string text: ""
    function show(k, t) {
        if (k === "error" && typeof sounds !== "undefined") sounds.play("error")
        kind = k
        text = t
        opacity = 1
        hide.restart()
    }
    anchors.horizontalCenter: parent ? parent.horizontalCenter : undefined
    anchors.bottom: parent ? parent.bottom : undefined
    anchors.bottomMargin: 24
    width: Math.min(row.implicitWidth + 36, parent ? parent.width - 48 : 480)
    height: row.implicitHeight + 24
    radius: 12
    color: kind === "error" ? Theme.dangersoft : Theme.surface
    border.color: kind === "error" ? Theme.dangerline : Theme.border
    opacity: 0
    visible: opacity > 0
    z: 100
    Behavior on opacity { NumberAnimation { duration: Theme.normal } }
    Accessible.role: Accessible.AlertMessage
    Accessible.name: text
    Timer { id: hide; interval: 5000; onTriggered: root.opacity = 0 }
    RowLayout {
        id: row
        anchors.centerIn: parent
        spacing: 10
        Icon { name: root.kind === "error" ? "warning" : "info"; size: 18; color: root.kind === "error" ? Theme.danger : Theme.accent }
        UiText { Layout.maximumWidth: 460; text: root.text; wrapMode: Text.WordWrap }
    }
}
