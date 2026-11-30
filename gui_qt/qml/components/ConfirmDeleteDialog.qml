import QtQuick
import QtQuick.Layouts

// "Supprimer de la clé": asks before deleting an ISO file.
ModalPopup {
    id: root
    property int index: -1
    property var iso: ({})

    function ask(i) {
        index = i
        iso = session.selected
        open()
    }

    contentItem: ColumnLayout {
        spacing: 14
        Accessible.role: Accessible.Dialog
        Accessible.name: title.text
        Rectangle {
            width: 44; height: 44; radius: 12
            color: Theme.dangersoft
            Icon { anchors.centerIn: parent; name: "trash"; size: 20; color: Theme.danger }
        }
        UiText {
            id: title
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            px: 17
            font.weight: Font.Bold
            text: qsTr("Supprimer %1 de la clé ?").arg(root.iso.name || "")
        }
        UiText {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            color: Theme.muted
            text: qsTr("Le fichier %1 sera effacé définitivement et libérera %2.")
                  .arg(root.iso.filename || "").arg(Fmt.size(root.iso.sizeBytes || 0))
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            AppButton { kind: "ghost"; text: qsTr("Annuler"); onClicked: root.close() }
            AppButton {
                kind: "danger"
                iconName: "trash"
                text: qsTr("Supprimer")
                onClicked: { session.deleteIso(root.index); root.close() }
            }
        }
    }
}
