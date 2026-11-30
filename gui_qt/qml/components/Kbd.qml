import QtQuick

Rectangle {
    property alias text: label.text
    implicitWidth: label.implicitWidth + 12
    implicitHeight: label.implicitHeight + 2
    radius: 5
    color: Theme.surface2
    border.color: Theme.border
    UiText {
        id: label
        anchors.centerIn: parent
        px: 11
        color: Theme.muted
        font.weight: Font.DemiBold
    }
}
