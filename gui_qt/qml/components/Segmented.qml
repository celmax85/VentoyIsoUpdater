import QtQuick
import QtQuick.Controls.Basic

// Segmented control of the mockups: options = [{value, label}].
Rectangle {
    id: root
    property var options: []
    property string value: ""
    property string accessibleName: ""
    property int itemHeight: 34
    // true: the segments share the width given to the control (it can then
    // be narrower than its labels' natural width, labels are elided)
    property bool equal: false
    signal picked(string value)

    implicitWidth: row.implicitWidth + 6
    implicitHeight: itemHeight + 6
    radius: 10
    color: Theme.surface2
    border.color: Theme.border
    Accessible.role: Accessible.Grouping
    Accessible.name: accessibleName

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 2
        Repeater {
            model: root.options
            delegate: AbstractButton {
                id: seg
                required property var modelData
                readonly property bool on: modelData.value === root.value
                height: root.itemHeight
                width: root.equal ? (root.width - 6 - (root.options.length - 1) * row.spacing) / root.options.length
                                  : segLabel.implicitWidth + 28
                checkable: false
                focusPolicy: Qt.StrongFocus
                hoverEnabled: true
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData.label
                Accessible.checked: on
                onClicked: root.picked(modelData.value)
                background: Rectangle {
                    radius: 8
                    color: seg.on ? Theme.surface : (seg.hovered ? Theme.hover : "transparent")
                    border.width: seg.visualFocus ? 2 : 0
                    border.color: Theme.focus
                    Behavior on color { ColorAnimation { duration: Theme.fast } }
                }
                contentItem: Item {
                    UiText {
                        id: segLabel
                        anchors.centerIn: parent
                        width: Math.min(implicitWidth, parent.width - 8)
                        horizontalAlignment: Text.AlignHCenter
                        elide: Text.ElideRight
                        text: seg.modelData.label
                        px: 13
                        font.weight: Font.DemiBold
                        color: seg.on ? Theme.text : Theme.muted
                    }
                }
            }
        }
    }
}
