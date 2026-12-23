import QtQuick
import QtQuick.Layouts

// h1 26 px + subtitle, actions on the right (wraps under on narrow widths).
Item {
    id: root
    property string title: ""
    property string subtitle: ""
    default property alias actions: actionRow.data
    implicitHeight: flow.implicitHeight
    Layout.fillWidth: true

    Flow {
        id: flow
        width: parent.width
        spacing: 16
        ColumnLayout {
            id: titles
            spacing: 4
            width: Math.max(Math.min(flow.width, 260), flow.width - actionRow.implicitWidth - 16)
            UiText {
                Layout.fillWidth: true
                text: root.title
                px: 26
                font.weight: Font.Bold
                font.letterSpacing: -0.5
                Accessible.role: Accessible.Heading
                Accessible.name: text
                Accessible.ignored: false
            }
            UiText { Layout.fillWidth: true; text: root.subtitle; color: Theme.muted; visible: text !== ""; wrapMode: Text.WordWrap }
        }
        Row {
            id: actionRow
            spacing: 8
            anchors.bottom: undefined
        }
    }
}
