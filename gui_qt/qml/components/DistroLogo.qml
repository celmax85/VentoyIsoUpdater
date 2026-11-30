import QtQuick

// Distribution logo, or a tile with its colour while the logo is missing
// (it may still be downloading in the background).
Item {
    id: root
    property string logo: ""
    property color tint: Theme.faint
    property int size: 32
    width: size
    height: size
    Accessible.ignored: true

    Image {
        id: img
        anchors.fill: parent
        source: root.logo
        visible: root.logo !== "" && status === Image.Ready
        sourceSize.width: root.size * 2
        sourceSize.height: root.size * 2
        fillMode: Image.PreserveAspectFit
        asynchronous: true
        smooth: true
    }
    Rectangle {
        anchors.fill: parent
        visible: !img.visible
        radius: root.size / 4
        color: Qt.rgba(root.tint.r, root.tint.g, root.tint.b, 0.16)
        Icon { anchors.centerIn: parent; name: "layers"; size: Math.round(root.size * 0.55); color: root.tint }
    }
}
