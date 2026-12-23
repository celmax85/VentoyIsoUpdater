import QtQuick
import QtQuick.Layouts

// One line of the "L'application" settings: icon tile, title, hint, control.
// When the control doesn't fit beside the text (narrow window, large text),
// it goes under it.
Item {
    id: root
    property string iconName: ""
    property string title: ""
    property string hint: ""
    property bool last: false
    default property alias control: slot.data

    readonly property real textMin: 200 * Theme.textFactor
    readonly property bool stacked: width > 0 && slot.implicitWidth > width - 50 - 14 - textMin
    implicitHeight: grid.implicitHeight + 28

    GridLayout {
        id: grid
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        columns: root.stacked ? 2 : 3
        columnSpacing: 14
        rowSpacing: 10
        Rectangle {
            Layout.alignment: Qt.AlignVCenter
            width: 36; height: 36; radius: 10
            color: Theme.surface2
            Icon { anchors.centerIn: parent; name: root.iconName; color: Theme.muted }
        }
        ColumnLayout {
            id: textCol
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.alignment: Qt.AlignVCenter
            spacing: 2
            UiText { text: root.title; font.weight: Font.DemiBold; Layout.fillWidth: true; wrapMode: Text.WordWrap }
            UiText { text: root.hint; px: 13; color: Theme.muted; Layout.fillWidth: true; visible: text !== ""; wrapMode: Text.WordWrap }
        }
        Item {
            id: slot
            Layout.column: root.stacked ? 1 : 2
            Layout.row: root.stacked ? 1 : 0
            Layout.alignment: root.stacked ? Qt.AlignLeft : Qt.AlignVCenter
            Layout.maximumWidth: root.stacked ? root.width - 50 : -1
            implicitWidth: childrenRect.width
            implicitHeight: childrenRect.height
        }
    }
    Rectangle {
        anchors.bottom: parent.bottom
        width: parent.width
        height: 1
        color: Theme.border
        visible: !root.last
    }
}
