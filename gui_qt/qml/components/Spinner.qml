import QtQuick

// Small rotating arc (static three-quarter ring when animations are off).
Item {
    id: root
    property int size: 16
    property color color: Theme.accent
    property bool running: true
    width: size
    height: size
    Accessible.role: Accessible.Animation
    Accessible.ignored: true

    Canvas {
        id: arc
        anchors.fill: parent
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            ctx.lineWidth = Math.max(1.5, root.size / 9)
            ctx.lineCap = "round"
            ctx.strokeStyle = root.color
            ctx.beginPath()
            var r = (root.size - ctx.lineWidth) / 2
            ctx.arc(root.size / 2, root.size / 2, r, 0, Math.PI * 1.5)
            ctx.stroke()
        }
        Connections { target: root; function onColorChanged() { arc.requestPaint() } }
        RotationAnimation on rotation {
            from: 0; to: 360; duration: 900
            loops: Animation.Infinite
            running: root.running && root.visible && Theme.animations
        }
    }
}
