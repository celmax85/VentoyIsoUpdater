import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// "Mettre à jour la clé": the drive was organized by another version of
// the app; lists what would move (session.layoutOffer.moves) before
// anything is touched. Bound to session.
ModalPopup {
    id: root
    readonly property var offer: session.layoutOffer
    readonly property bool namesOnly: offer.namesOnly === true
    readonly property int moveCount: offer.count || 0
    readonly property int folderCount: offer.folders || 0
    readonly property bool has: moveCount + folderCount > 0
    readonly property bool busy: offer.busy === true
    readonly property bool downloading: (session.summary.downloading || 0) > 0 || downloads.active
    width: Math.min(620, parent ? parent.width - 48 : 620)
    closePolicy: busy ? Popup.NoAutoClose : Popup.CloseOnEscape | Popup.CloseOnPressOutside

    onHasChanged: if (!has) close()

    contentItem: ColumnLayout {
        spacing: 14
        Accessible.role: Accessible.Dialog
        Accessible.name: title.text
        Rectangle {
            width: 44; height: 44; radius: 12
            color: Theme.accentsoft
            Icon { anchors.centerIn: parent; name: "folder"; size: 22; color: Theme.accent }
        }
        UiText {
            id: title
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            px: 17
            font.weight: Font.Bold
            text: root.namesOnly ? qsTr("Donner un nom lisible aux ISO") : qsTr("Ranger la clé selon le classement actuel")
        }
        UiText {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            color: Theme.muted
            lineHeight: 1.25
            text: root.namesOnly
                  ? qsTr("Les fichiers restent dans leur dossier, rien n'est écrasé, et les réglages de ventoy.json qui citent un fichier renommé suivent.")
                  : qsTr("Chaque ISO reconnue va dans un dossier par catégorie puis par système. Les fichiers non reconnus ne bougent pas, rien n'est écrasé, et les réglages de ventoy.json qui citent un fichier déplacé suivent.")
        }
        UiText {
            visible: root.moveCount > 0
            text: root.namesOnly ? (root.moveCount === 1 ? qsTr("1 fichier à renommer") : qsTr("%1 fichiers à renommer").arg(root.moveCount))
                  : root.moveCount === 1 ? qsTr("1 fichier à déplacer") : qsTr("%1 fichiers à déplacer").arg(root.moveCount)
            font.weight: Font.DemiBold
        }
        Rectangle {
            Layout.fillWidth: true
            visible: root.moveCount > 0
            Layout.preferredHeight: Math.min(list.contentHeight + 12, root.folderCount > 0 ? 180 : 260)
            Layout.fillHeight: true
            Layout.minimumHeight: Math.min(list.contentHeight + 12, 56)
            radius: 12
            color: Theme.surface2
            border.color: Theme.border
            ListView {
                id: list
                anchors.fill: parent
                anchors.margins: 6
                clip: true
                model: root.offer.moves || []
                ScrollBar.vertical: ScrollBar {}
                Accessible.role: Accessible.List
                Accessible.name: qsTr("Fichiers à déplacer")
                delegate: ColumnLayout {
                    required property var modelData
                    width: list.width - 12
                    spacing: 1
                    Accessible.role: Accessible.ListItem
                    Accessible.name: modelData.from + " → " + modelData.to
                    UiText { Layout.topMargin: 6; text: modelData.name; px: 13; font.weight: Font.DemiBold }
                    UiText { Layout.fillWidth: true; text: modelData.from; mono: true; px: 11; color: Theme.muted; elide: Text.ElideMiddle }
                    UiText { Layout.fillWidth: true; text: "→ " + modelData.to; mono: true; px: 11; color: Theme.accent; elide: Text.ElideMiddle }
                }
            }
        }
        UiText {
            visible: root.folderCount > 0
            text: root.folderCount === 1 ? qsTr("1 dossier inutile à supprimer") : qsTr("%1 dossiers inutiles à supprimer").arg(root.folderCount)
            font.weight: Font.DemiBold
        }
        UiText {
            Layout.fillWidth: true
            visible: root.folderCount > 0
            wrapMode: Text.WordWrap
            px: 13
            color: Theme.muted
            text: qsTr("Vides, ou ne contenant que des restes : téléchargements interrompus (.part), archives déjà décompressées, empreintes sans leur image. Un dossier qui contient autre chose est gardé.")
        }
        Rectangle {
            Layout.fillWidth: true
            visible: root.folderCount > 0
            Layout.preferredHeight: Math.min(cleanList.contentHeight + 12, root.moveCount > 0 ? 140 : 260)
            Layout.fillHeight: true
            Layout.minimumHeight: Math.min(cleanList.contentHeight + 12, 48)
            radius: 12
            color: Theme.surface2
            border.color: Theme.border
            ListView {
                id: cleanList
                anchors.fill: parent
                anchors.margins: 6
                clip: true
                model: root.offer.cleanup || []
                ScrollBar.vertical: ScrollBar {}
                Accessible.role: Accessible.List
                Accessible.name: qsTr("Dossiers à supprimer")
                delegate: ColumnLayout {
                    required property var modelData
                    readonly property string content: (modelData.emptied ? [qsTr("vidé par le rangement")] : [])
                        .concat(modelData.files.length === 0 && !modelData.emptied ? [qsTr("vide")] : [])
                        .concat(modelData.files.length > 0 ? [modelData.files.join(", ")
                                + (modelData.more > 0 ? " " + qsTr("et %1 autres").arg(modelData.more) : "")] : [])
                        .join(" · ")
                    width: cleanList.width - 12
                    spacing: 1
                    Accessible.role: Accessible.ListItem
                    Accessible.name: modelData.folder + " : " + content
                    UiText { Layout.topMargin: 6; Layout.fillWidth: true; text: modelData.folder + "/"; mono: true; px: 12; font.weight: Font.DemiBold; elide: Text.ElideMiddle }
                    UiText {
                        Layout.fillWidth: true
                        text: parent.content + (modelData.size > 0 ? " · " + Fmt.size(modelData.size) : "")
                        mono: true; px: 11; color: Theme.muted; elide: Text.ElideRight
                    }
                }
            }
        }
        UiText {
            Layout.fillWidth: true
            visible: root.downloading
            wrapMode: Text.WordWrap
            px: 13
            color: Theme.warn
            text: qsTr("Attends la fin des téléchargements en cours pour ranger la clé.")
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            Spinner { visible: root.busy; size: 16 }
            AppButton { kind: "ghost"; text: qsTr("Plus tard"); enabled: !root.busy; onClicked: { session.dismissLayout(); root.close() } }
            AppButton {
                kind: "primary"
                iconName: "folder"
                enabled: !root.busy && !root.downloading
                text: root.busy ? qsTr("Rangement…") : root.namesOnly ? qsTr("Renommer") : qsTr("Mettre à jour la clé")
                onClicked: session.reorganizeDrive()
            }
        }
    }
}
