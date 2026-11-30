import QtQuick
import QtQuick.Window

Image {
    property int size: 32
    width: size
    height: size
    source: assetsUrl + "logo.svg"
    sourceSize.width: Math.ceil(size * Screen.devicePixelRatio)
    sourceSize.height: Math.ceil(size * Screen.devicePixelRatio)
    smooth: true
    Accessible.role: Accessible.Graphic
    Accessible.name: "VentoyIsoUpdater"
}
