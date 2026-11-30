import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Simple card of a system (V2-Ajouter): logo, name, the version "+ Ajouter"
// downloads (with "Autre version"), one sentence, level, size, then
// "Déjà sur la clé" / "Dans la file" / "+ Ajouter".
// Bound to a row of AddIsos' models (required properties).
Item {
    id: root
    required property string distroId
    required property string name
    required property string summaryFr
    required property string summaryEn
    required property string level
    required property real sizeBytes
    required property string logo
    required property string color
    required property bool onDrive
    required property string addState
    required property bool manual
    required property string version
    required property string versionState     // "" | loading | none
    property bool compact: false
    signal versionsRequested(string distroId)

    readonly property string summary: Fmt.en ? summaryEn : summaryFr
    implicitHeight: col.implicitHeight + 28
    Rectangle { anchors.fill: parent; radius: 14; color: Theme.surface; border.color: Theme.border }
    Accessible.role: Accessible.Grouping
    Accessible.name: name + ". " + summary

    RowLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 12
        DistroLogo {
            Layout.alignment: Qt.AlignTop
            logo: root.logo
            tint: root.color
            size: root.compact ? 32 : 40
        }
        ColumnLayout {
            id: col
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.alignment: Qt.AlignTop
            spacing: 6
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                UiText { Layout.fillWidth: true; text: root.name; px: 15; font.weight: Font.Bold; elide: Text.ElideRight }
                UiText {
                    visible: root.sizeBytes > 0 && !root.compact
                    text: Fmt.size(root.sizeBytes)
                    px: 12
                    color: Theme.muted
                }
            }
            // version that will be downloaded, and the way to another one
            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Spinner { visible: root.versionState === "loading"; size: 12 }
                UiText {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    elide: Text.ElideRight
                    px: 12
                    font.weight: root.version !== "" ? Font.DemiBold : Font.Normal
                    color: root.version !== "" ? Theme.text : Theme.muted
                    text: root.manual ? qsTr("À télécharger sur le site officiel")
                        : root.version !== "" ? qsTr("Version %1").arg(root.version)
                        : root.versionState === "loading" ? qsTr("Recherche de la version…")
                        : root.versionState === "none" ? qsTr("Version inconnue")
                        : qsTr("Dernière version")
                }
                AbstractButton {
                    id: other
                    visible: !root.manual
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    padding: 2
                    Accessible.role: Accessible.Button
                    Accessible.name: qsTr("Choisir une autre version de %1").arg(root.name)
                    onClicked: root.versionsRequested(root.distroId)
                    background: Rectangle {
                        radius: 4
                        color: "transparent"
                        border.width: other.visualFocus ? 2 : 0
                        border.color: Theme.focus
                    }
                    contentItem: RowLayout {
                        spacing: 3
                        UiText {
                            text: qsTr("Autre version")
                            px: 12
                            font.weight: Font.DemiBold
                            font.underline: other.hovered
                            color: Theme.accent
                        }
                        Icon { name: "chevronDown"; size: 12; color: Theme.accent }
                    }
                }
            }
            UiText {
                Layout.fillWidth: true
                visible: text !== ""
                text: root.summary
                px: 13
                color: Theme.muted
                wrapMode: Text.WordWrap
                maximumLineCount: root.compact ? 1 : 3
                elide: Text.ElideRight
            }
            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 4
                spacing: 8
                LevelPill { level: root.level }
                Item { Layout.fillWidth: true }
                RowLayout {
                    visible: root.onDrive
                    spacing: 4
                    Icon { name: "check"; size: 14; color: Theme.ok }
                    UiText { text: qsTr("Déjà sur la clé"); px: 13; font.weight: Font.DemiBold; color: Theme.ok }
                }
                AppButton {
                    visible: !root.onDrive
                    implicitHeight: 32
                    kind: root.addState === "" ? "primary" : "secondary"
                    iconName: root.manual ? "external" : (root.addState === "" ? "plus" : "")
                    enabled: (root.addState === "" && (addIsos.hasDrive || root.manual))
                    text: root.manual ? qsTr("Site officiel")
                        : root.addState === "fetching" ? qsTr("Recherche…")
                        : root.addState === "queued" ? qsTr("Dans la file")
                        : root.addState === "done" ? qsTr("Ajoutée")
                        : qsTr("Ajouter")
                    accessibleName: root.manual ? qsTr("Télécharger %1 sur le site officiel").arg(root.name)
                                                : qsTr("Ajouter %1 à la clé").arg(root.name)
                    onClicked: addIsos.add(root.distroId)
                }
            }
        }
    }
}
