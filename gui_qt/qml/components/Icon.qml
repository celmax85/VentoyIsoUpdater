import QtQuick
import QtQuick.Window

// Line icon from gui_qt/icons.py, rendered by the "icon" image provider.
Image {
    id: root
    property string name: ""
    property color color: Theme.text
    property int size: 18

    width: size
    height: size
    visible: name !== ""
    source: name !== "" ? "image://icon/" + name + "/" + Theme.hex(color) : ""
    sourceSize.width: Math.ceil(size * Screen.devicePixelRatio)
    sourceSize.height: Math.ceil(size * Screen.devicePixelRatio)
    fillMode: Image.PreserveAspectFit
    smooth: true
    cache: true
    Accessible.ignored: true
}
