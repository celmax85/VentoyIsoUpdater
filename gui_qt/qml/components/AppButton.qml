import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Text button. kind: "primary" (teal), "secondary" (surface + border),
// "ghost" (transparent), "danger" (red), "dangerOutline" (red text and
// border). large = 44 px main action.
AbstractButton {
    id: root
    property string kind: "secondary"
    property string iconName: ""
    property bool large: false
    property string accessibleName: text

    readonly property color fg: kind === "primary" ? Theme.onaccent
                              : kind === "danger" ? (Theme.dark ? "#2a0a08" : "#ffffff")
                              : kind === "dangerOutline" ? Theme.danger
                              : kind === "ghost" ? Theme.muted : Theme.text
    readonly property color bgColor: kind === "primary" ? Theme.accentbg
                                   : kind === "danger" ? Theme.danger
                                   : kind === "ghost" || kind === "dangerOutline" ? "transparent" : Theme.surface

    implicitHeight: large ? 44 : 38
    implicitWidth: row.implicitWidth + (large ? 36 : 32)
    focusPolicy: Qt.StrongFocus
    hoverEnabled: true
    Accessible.role: Accessible.Button
    Accessible.name: accessibleName
    opacity: enabled ? 1 : 0.5
    scale: down ? 0.98 : 1
    Behavior on scale { NumberAnimation { duration: Theme.dur(100) } }

    background: Rectangle {
        radius: Theme.radiusButton
        color: {
            if (root.kind === "ghost" || root.kind === "secondary" || root.kind === "dangerOutline")
                return root.hovered ? Theme.hover : root.bgColor
            return root.hovered ? Qt.lighter(root.bgColor, 1.08) : root.bgColor
        }
        border.width: root.visualFocus ? 2 : 1
        border.color: root.visualFocus ? Theme.focus
                    : root.kind === "secondary" ? Theme.border
                    : root.kind === "dangerOutline" ? Theme.dangerline
                    : root.kind === "ghost" ? "transparent" : root.bgColor
        Behavior on color { ColorAnimation { duration: Theme.fast } }
    }
    contentItem: Item {
        RowLayout {
            id: row
            anchors.centerIn: parent
            spacing: 8
            Icon { name: root.iconName; color: root.fg; size: 16; visible: root.iconName !== "" }
            UiText {
                text: root.text
                color: root.fg
                px: root.large ? 15 : 14
                font.weight: Font.DemiBold
            }
        }
    }
}
