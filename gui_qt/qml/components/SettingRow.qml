import QtQuick
import QtQuick.Layouts

// One line of the "L'application" settings: icon tile, title, hint, control.
Item {
    id: root
    property string iconName: ""
    property string title: ""
    property string hint: ""
    property bool last: false
    default property alias control: slot.data

    implicitHeight: Math.max(textCol.implicitHeight, slot.childrenRect.height, 36) + 28

    RowLayout {
        anchors.fill: parent
        spacing: 14
        Rectangle {
            Layout.alignment: Qt.AlignVCenter
            width: 36; height: 36; radius: 10
            color: Theme.surface2
            Icon { anchors.centerIn: parent; name: root.iconName; color: Theme.muted }
        }
        ColumnLayout {
            id: textCol
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignVCenter
            spacing: 2
            UiText { text: root.title; font.weight: Font.DemiBold; Layout.fillWidth: true }
            UiText { text: root.hint; px: 13; color: Theme.muted; Layout.fillWidth: true; visible: text !== "" }
        }
        Item {
            id: slot
            Layout.alignment: Qt.AlignVCenter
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
