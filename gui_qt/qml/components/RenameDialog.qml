import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Gives the current drive a name of the user's choice (stored in the
// preferences, keyed by the volume id: it follows the drive, not the port).
Popup {
    id: root
    modal: true
    focus: true
    width: 380
    padding: 20
    x: Math.round((parent.width - width) / 2)
    y: Math.round((parent.height - height) / 3)
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, Theme.dark ? 0.5 : 0.28) }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.normal } }
    exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: Theme.fast } }
    background: Rectangle { radius: 16; color: Theme.surface; border.color: Theme.border }

    onOpened: {
        field.text = Fmt.driveName(drives.current)
        field.selectAll()
        field.forceActiveFocus()
    }
    function save() {
        // keeping the automatic name must not freeze it as a custom one
        var automatic = Fmt.driveName({ brand: drives.current.brand, nominalGb: drives.current.nominalGb })
        drives.rename(field.text.trim() === automatic ? "" : field.text)
        close()
    }

    contentItem: ColumnLayout {
        spacing: 14
        Accessible.role: Accessible.Dialog
        Accessible.name: qsTr("Renommer cette clé")
        UiText { text: qsTr("Renommer cette clé"); px: 16; font.weight: Font.Bold }
        UiText {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: qsTr("Le nom n'est utilisé que dans l'appli : rien n'est écrit sur la clé. Laisse vide pour revenir au nom d'origine.")
            px: 13
            color: Theme.muted
        }
        TextField {
            id: field
            Layout.fillWidth: true
            implicitHeight: 40
            maximumLength: 60
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fs(14)
            leftPadding: 12
            selectionColor: Theme.accentsoft
            selectedTextColor: Theme.text
            Accessible.name: qsTr("Nom de la clé")
            background: Rectangle {
                radius: Theme.radiusButton
                color: Theme.surface
                border.width: field.activeFocus ? 2 : 1
                border.color: field.activeFocus ? Theme.focus : Theme.border
            }
            onAccepted: root.save()
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            AppButton { kind: "ghost"; text: qsTr("Annuler"); onClicked: root.close() }
            AppButton { kind: "primary"; text: qsTr("Enregistrer"); onClicked: root.save() }
        }
    }
}
