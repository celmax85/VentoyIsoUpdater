import QtQuick

// Progress bar with moving diagonal stripes (static when animations are off).
Rectangle {
    id: root
    property real value: 0      // 0..1
    property bool running: true
    property int barHeight: 8

    implicitHeight: barHeight
    radius: barHeight / 2
    color: Theme.surface2
    clip: true
    Accessible.role: Accessible.ProgressBar

    Rectangle {
        id: fill
        width: Math.max(0, Math.min(1, root.value)) * root.width
        height: parent.height
        radius: parent.radius
        color: Theme.accentbg
        clip: true
        Behavior on width { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }

        Canvas {
            id: stripes
            width: parent.width + 20
            height: parent.height
            visible: root.running
            onPaint: {
                var ctx = getContext("2d")
                ctx.reset()
                ctx.fillStyle = "rgba(255,255,255,0.22)"
                for (var x = -height; x < width + height; x += 20) {
                    ctx.beginPath()
                    ctx.moveTo(x, height)
                    ctx.lineTo(x + 10, height)
                    ctx.lineTo(x + 10 + height, 0)
                    ctx.lineTo(x + height, 0)
                    ctx.closePath()
                    ctx.fill()
                }
            }
            onWidthChanged: requestPaint()
            NumberAnimation on x {
                from: -20; to: 0
                duration: 1200
                loops: Animation.Infinite
                running: root.running && Theme.animations
            }
        }
    }
}
