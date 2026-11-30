import QtQuick

Text {
    property int px: 14
    property bool mono: false
    color: Theme.text
    font.family: mono ? Theme.monoFamily : Theme.fontFamily
    font.pixelSize: Theme.fs(px)
    renderType: Text.QtRendering
    elide: Text.ElideRight
    Accessible.ignored: true
}
