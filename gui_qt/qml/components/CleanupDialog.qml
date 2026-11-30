import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// After an update (V2-Moments): "Ubuntu 26.04.1 est sur ta clé" — keep both
// versions or delete the old one. Opens by itself for each finished update.
ModalPopup {
    id: root
    readonly property var offer: session.cleanupOffer
    readonly property bool has: offer.name !== undefined
    closePolicy: Popup.CloseOnEscape

    onHasChanged: if (has) open(); else close()
    Component.onCompleted: if (has) open()
    onClosed: if (has) session.keepOld()   // Échap = keep both

    contentItem: ColumnLayout {
        spacing: 14
        Accessible.role: Accessible.Dialog
        Accessible.name: title.text
        Rectangle {
            width: 44; height: 44; radius: 12
            color: Theme.oksoft
            Icon { anchors.centerIn: parent; name: "check"; size: 22; color: Theme.ok }
        }
        UiText {
            id: title
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            px: 17
            font.weight: Font.Bold
            text: qsTr("%1 est sur ta clé").arg(root.offer.name || "")
        }
        UiText {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            color: Theme.muted
            textFormat: Text.StyledText
            text: (root.offer.verified ? qsTr("Fichier vérifié.") + " " : "")
                  + qsTr("Tu peux supprimer l'ancienne version %1 pour récupérer %2.")
                    .arg(root.offer.oldVersion || "").arg("<b>" + Fmt.size(root.offer.replacesBytes || 0) + "</b>")
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            AppButton { kind: "ghost"; text: qsTr("Garder les deux"); onClicked: session.keepOld() }
            AppButton {
                kind: "primary"
                iconName: "trash"
                text: qsTr("Supprimer l'ancienne")
                onClicked: session.deleteOld()
            }
        }
    }
}
