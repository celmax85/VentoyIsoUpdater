import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// "Clé trop pleine" (V2-Moments): proposes what could be removed, nothing is
// deleted unless ticked. Opens when session.spaceRequest is filled.
ModalPopup {
    id: root
    readonly property var req: session.spaceRequest
    readonly property bool has: req.neededBytes !== undefined
    property var picked: ({})
    readonly property real freed: {
        var total = 0
        var c = has ? req.candidates : []
        for (var i = 0; i < c.length; i++) if (picked[c[i].path]) total += c[i].sizeBytes
        return total
    }
    readonly property bool enough: has && freed >= req.missingBytes
    width: Math.min(520, parent ? parent.width - 48 : 520)
    closePolicy: Popup.CloseOnEscape

    onHasChanged: {
        if (has) {
            // pre-tick the suggestions, in order, until it is enough
            var p = {}, total = 0
            for (var i = 0; i < req.candidates.length && total < req.missingBytes; i++) {
                p[req.candidates[i].path] = true
                total += req.candidates[i].sizeBytes
            }
            picked = p
            open()
        } else close()
    }
    onClosed: if (has) session.cancelSpaceRequest()

    function toggle(path) {
        var p = Object.assign({}, picked)
        p[path] = !p[path]
        picked = p
    }
    function reasonText(c) {
        if (c.replaced) return qsTr("Remplacée par la mise à jour")
        if (c.reason === "outdated") return qsTr("Version périmée")
        if (c.reason === "largest") return qsTr("Plus lourde")
        return qsTr("Sur la clé depuis %1").arg(Fmt.date(c.addedAt))
    }

    contentItem: ColumnLayout {
        spacing: 14
        Accessible.role: Accessible.Dialog
        Accessible.name: title.text
        UiText {
            id: title
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            px: 17
            font.weight: Font.Bold
            text: !root.has ? "" : root.req.count === 1
                  ? qsTr("Il manque %1 pour %2").arg(Fmt.size(root.req.missingBytes)).arg(root.req.name)
                  : qsTr("Il manque %1 pour les mises à jour").arg(Fmt.size(root.req.missingBytes))
        }
        UiText {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            color: Theme.muted
            text: !root.has ? "" : (root.req.count === 1
                  ? qsTr("%1 %2 fait %3 et il reste %4.").arg(root.req.name).arg(root.req.version)
                  : qsTr("Les %1 mises à jour font %2 et il reste %3.").arg(root.req.count))
                  .arg(Fmt.size(root.req.neededBytes)).arg(Fmt.size(root.req.freeBytes))
                  + " " + qsTr("Voici ce que tu pourrais retirer :")
        }
        Repeater {
            model: root.has ? root.req.candidates : []
            delegate: AbstractButton {
                id: cand
                required property var modelData
                readonly property bool on: root.picked[modelData.path] === true
                Layout.fillWidth: true
                implicitHeight: 54
                hoverEnabled: true
                focusPolicy: Qt.StrongFocus
                checkable: true
                checked: on
                Accessible.role: Accessible.CheckBox
                Accessible.name: modelData.name + " " + modelData.version + ", " + Fmt.size(modelData.sizeBytes)
                onClicked: root.toggle(modelData.path)
                background: Rectangle {
                    radius: 12
                    color: cand.on ? Theme.accentsoft : (cand.hovered ? Theme.hover : Theme.surface)
                    border.width: cand.visualFocus ? 2 : 1
                    border.color: cand.visualFocus ? Theme.focus : (cand.on ? Theme.accentline : Theme.border)
                }
                contentItem: RowLayout {
                    spacing: 12
                    Rectangle {
                        Layout.leftMargin: 12
                        width: 18; height: 18; radius: 5
                        color: cand.on ? Theme.accentbg : "transparent"
                        border.color: cand.on ? Theme.accentbg : Theme.faint
                        border.width: 1.5
                        Icon { anchors.centerIn: parent; visible: cand.on; name: "check"; size: 12; color: Theme.onaccent }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        UiText {
                            Layout.fillWidth: true
                            font.weight: Font.DemiBold
                            text: cand.modelData.name + (cand.modelData.version ? " · " + cand.modelData.version : "")
                        }
                        UiText { Layout.fillWidth: true; px: 12; color: Theme.muted; text: root.reasonText(cand.modelData) }
                    }
                    UiText { Layout.rightMargin: 12; text: Fmt.size(cand.modelData.sizeBytes); font.weight: Font.DemiBold }
                }
            }
        }
        UiText {
            Layout.fillWidth: true
            px: 13
            font.weight: Font.DemiBold
            color: root.enough ? Theme.ok : Theme.warn
            text: root.enough ? qsTr("%1 libérés, c'est bon").arg(Fmt.size(root.freed))
                              : qsTr("%1 libérés, il manque encore %2").arg(Fmt.size(root.freed))
                                .arg(Fmt.size(root.has ? root.req.missingBytes - root.freed : 0))
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            AppButton { kind: "ghost"; text: qsTr("Annuler"); onClicked: session.cancelSpaceRequest() }
            AppButton {
                kind: "primary"
                iconName: "download"
                enabled: root.enough
                text: qsTr("Libérer et télécharger")
                onClicked: {
                    var paths = []
                    for (var k in root.picked) if (root.picked[k]) paths.push(k)
                    session.freeSpaceAndUpdate(paths)
                }
            }
        }
    }
}
