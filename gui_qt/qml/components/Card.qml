import QtQuick

// Surface card (radius 14 by default) with the light-theme 1 px shadow.
Rectangle {
    id: card
    property int padding: 12
    default property alias content: inner.data
    color: Theme.surface
    border.color: Theme.border
    radius: Theme.radiusCard
    implicitHeight: inner.childrenRect.height + 2 * padding

    Rectangle {  // shadow: 0 1px 2px rgba(16,24,40,.06), drawn under the card
        z: -1
        anchors.fill: parent
        anchors.topMargin: 1
        anchors.bottomMargin: -1
        radius: card.radius
        color: Theme.shadow
        visible: !Theme.dark
    }
    Item {
        id: inner
        anchors.fill: parent
        anchors.margins: card.padding
    }
}
