import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// "Choisir un thème": the ready-made boot menu themes (core/grub_presets.py)
// with a preview drawn from the drive's ISOs, and "Partir de zéro". The one
// chosen replaces the theme in the editor; nothing is written before
// "Enregistrer sur la clé". Bound to themeEditor.
ModalPopup {
    id: root
    width: Math.min(900, parent ? parent.width - 32 : 900)
    property string replacing: ""     // asks before replacing unsaved changes

    function use(id) {
        if (themeEditor.changeCount > 0 && replacing !== id) {
            replacing = id
            return
        }
        replacing = ""
        themeEditor.applyPreset(id)
        close()
    }
    onClosed: replacing = ""

    contentItem: ColumnLayout {
        spacing: 14
        Accessible.role: Accessible.Dialog
        Accessible.name: title.text
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                UiText { id: title; Layout.fillWidth: true; text: qsTr("Choisir un thème"); px: 18; font.weight: Font.Bold }
                UiText {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    color: Theme.muted
                    px: 13
                    text: qsTr("Le thème choisi remplace celui de l'éditeur : tu peux ensuite tout modifier. Rien n'est écrit sur la clé avant « Enregistrer sur la clé », et les icônes des systèmes sont gardées.")
                }
            }
            IconButton { Layout.alignment: Qt.AlignTop; iconName: "close"; label: qsTr("Fermer"); onClicked: root.close() }
        }
        UiText {
            Layout.fillWidth: true
            visible: root.replacing !== ""
            wrapMode: Text.WordWrap
            px: 13
            color: Theme.warn
            font.weight: Font.DemiBold
            text: qsTr("Tes modifications non enregistrées seront perdues. Clique à nouveau sur « Utiliser » pour confirmer.")
        }
        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: grid.implicitHeight
            Layout.minimumHeight: 120
            contentWidth: availableWidth
            clip: true
            GridLayout {
                id: grid
                width: scroll.availableWidth
                columns: Math.max(1, Math.floor((width + 12) / 270))
                columnSpacing: 12
                rowSpacing: 12
                Repeater {
                    model: themeEditor.presets
                    delegate: Rectangle {
                        id: card
                        required property var modelData
                        readonly property bool confirming: root.replacing === modelData.id
                        Layout.fillWidth: true
                        Layout.preferredWidth: (grid.width - (grid.columns - 1) * 12) / grid.columns
                        Layout.alignment: Qt.AlignTop
                        implicitHeight: cardCol.implicitHeight + 20
                        radius: 14
                        color: Theme.surface2
                        border.color: card.confirming ? Theme.warnline : Theme.border
                        Accessible.role: Accessible.Grouping
                        Accessible.name: modelData.name
                        ColumnLayout {
                            id: cardCol
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.margins: 10
                            spacing: 8
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: width * 9 / 16
                                radius: 8
                                color: Theme.grub
                                clip: true
                                Image {
                                    anchors.fill: parent
                                    source: root.opened ? "image://themepreset/" + card.modelData.id + "/" + themeEditor.previewRev : ""
                                    asynchronous: true
                                    cache: false
                                    fillMode: Image.PreserveAspectCrop
                                    smooth: true
                                    Accessible.role: Accessible.Graphic
                                    Accessible.name: qsTr("Aperçu du thème %1").arg(card.modelData.name)
                                    Spinner { anchors.centerIn: parent; size: 18; visible: parent.status === Image.Loading }
                                }
                            }
                            UiText { Layout.fillWidth: true; text: card.modelData.name; font.weight: Font.Bold }
                            UiText {
                                Layout.fillWidth: true
                                text: card.modelData.desc
                                wrapMode: Text.WordWrap
                                px: 12
                                color: Theme.muted
                            }
                            AppButton {
                                Layout.alignment: Qt.AlignRight
                                implicitHeight: 32
                                kind: card.confirming ? "primary" : "secondary"
                                iconName: card.modelData.blank ? "plus" : "brush"
                                enabled: themeEditor.busy === ""
                                text: card.confirming ? qsTr("Confirmer")
                                    : card.modelData.blank ? qsTr("Commencer") : qsTr("Utiliser")
                                accessibleName: card.modelData.blank ? qsTr("Partir d'un thème vide")
                                                                     : qsTr("Utiliser le thème %1").arg(card.modelData.name)
                                onClicked: root.use(card.modelData.id)
                            }
                        }
                    }
                }
            }
        }
    }
}
