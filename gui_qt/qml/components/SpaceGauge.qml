import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Segmented gauge of V2-MaCle: one segment per ISO in its distribution's
// colour (hover = name + size), other files in grey, free space at the end.
ColumnLayout {
    id: root
    property var model: null          // IsoListModel
    property int selectedIndex: -1
    property real totalBytes: 0
    property real freeBytes: 0
    property real isoBytes: 0
    signal picked(int index)

    readonly property real usedBytes: Math.max(0, totalBytes - freeBytes)
    readonly property real otherBytes: Math.max(0, usedBytes - isoBytes)

    spacing: 10
    Accessible.role: Accessible.Graphic
    Accessible.name: qsTr("Répartition de l'espace : %1 ISO occupent %2, %3 libres")
        .arg(model ? model.count : 0).arg(Fmt.size(isoBytes)).arg(Fmt.size(freeBytes))

    RowLayout {
        Layout.fillWidth: true
        Text {
            Layout.fillWidth: true
            textFormat: Text.StyledText
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fs(13)
            color: Theme.muted
            text: qsTr("%1 sur %2")
                .arg("<span style='font-size:" + Theme.fs(15) + "px; font-weight:700; color:" + Theme.text + "'>"
                     + qsTr("%1 utilisés").arg(Fmt.size(root.usedBytes)) + "</span>")
                .arg(Fmt.size(root.totalBytes))
            Accessible.ignored: true
        }
        UiText { text: qsTr("%1 libres").arg(Fmt.size(root.freeBytes)); px: 13; color: Theme.muted }
    }

    Rectangle {
        id: bar
        Layout.fillWidth: true
        implicitHeight: 14
        radius: 7
        color: Theme.surface2
        clip: true
        layer.enabled: true      // clips the segments to the rounded ends

        Row {
            id: segs
            height: parent.height
            spacing: 2
            readonly property real avail: bar.width - 2 * Math.max(0, (root.model ? root.model.count : 0))
            Repeater {
                model: root.model
                delegate: Rectangle {
                    id: seg
                    required property int index
                    required property var model
                    width: root.totalBytes > 0 ? Math.max(3, seg.model.sizeBytes / root.totalBytes * segs.avail) : 0
                    height: segs.height
                    color: seg.model.color
                    opacity: root.selectedIndex === index || hover.hovered ? 1 : 0.75
                    Behavior on width { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }
                    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: root.picked(seg.index) }
                    Tip { text: seg.model.name + " · " + Fmt.size(seg.model.sizeBytes); visible: hover.hovered; delay: 150 }
                }
            }
            Rectangle {
                visible: root.totalBytes > 0 && root.otherBytes / root.totalBytes > 0.01
                width: visible ? root.otherBytes / root.totalBytes * segs.avail : 0
                height: segs.height
                color: Theme.faint
                opacity: otherHover.hovered ? 0.7 : 0.45
                HoverHandler { id: otherHover }
                Tip { text: qsTr("Autres fichiers · %1").arg(Fmt.size(root.otherBytes)); visible: otherHover.hovered; delay: 150 }
            }
        }
    }
}
