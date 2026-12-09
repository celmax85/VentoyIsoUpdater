import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Simple card of a system (V2-Ajouter): logo, name, the version "+ Ajouter"
// downloads (with "Autre version"), one sentence, level, size, then
// "Déjà sur la clé" / "Dans la file" / "+ Ajouter".
// A system with several desktops (GNOME, KDE Plasma…) has one card: the
// desktop is chosen in the menu "+ Ajouter" opens (`editions`).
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
    required property var editions            // [] or [{distroId, labelFr, labelEn, onDrive, addState, isDefault}]
    property bool compact: false
    readonly property bool multi: (editions || []).length > 1
    readonly property int editionsOnDrive: {
        var n = 0
        for (var i = 0; i < (editions || []).length; i++) if (editions[i].onDrive) n++
        return n
    }
    readonly property bool allOnDrive: multi ? editionsOnDrive === editions.length : onDrive
    function editionLabel(e) { return Fmt.en ? e.labelEn : e.labelFr }
    // what the edition menu does once a desktop is picked: "add" | "versions"
    property string menuMode: "add"
    function openEditions(mode, anchor) {
        menuMode = mode
        editionMenu.popup(anchor, 0, anchor.height + 4)
    }
    signal versionsRequested(string distroId)
    signal detailsRequested(string distroId)   // a click on the card: the detail window

    readonly property string summary: Fmt.en ? summaryEn : summaryFr
    implicitHeight: col.implicitHeight + 28
    Rectangle {
        anchors.fill: parent
        radius: 14
        color: hover.hovered ? Theme.hover : Theme.surface
        border.width: root.activeFocus ? 2 : 1
        border.color: root.activeFocus ? Theme.focus : Theme.border
        Behavior on color { ColorAnimation { duration: Theme.fast } }
    }
    // the whole card opens the detail window (its buttons keep their own action)
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: name + ". " + summary
    Accessible.description: qsTr("Voir les détails et les versions")
    Accessible.onPressAction: root.detailsRequested(root.distroId)
    Keys.onReturnPressed: root.detailsRequested(root.distroId)
    Keys.onEnterPressed: root.detailsRequested(root.distroId)
    Keys.onSpacePressed: root.detailsRequested(root.distroId)
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.detailsRequested(root.distroId) }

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
                    onClicked: root.multi ? root.openEditions("versions", other) : root.versionsRequested(root.distroId)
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
                visible: root.multi
                px: 12
                color: Theme.muted
                elide: Text.ElideRight
                text: qsTr("%1 bureaux au choix").arg(root.multi ? root.editions.length : 0)
                      + (root.editionsOnDrive > 0 ? qsTr(" · %1 sur la clé").arg(root.editionsOnDrive) : "")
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
                    visible: root.allOnDrive
                    spacing: 4
                    Icon { name: "check"; size: 14; color: Theme.ok }
                    UiText { text: qsTr("Déjà sur la clé"); px: 13; font.weight: Font.DemiBold; color: Theme.ok }
                }
                AppButton {
                    id: addButton
                    visible: !root.allOnDrive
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
                    onClicked: root.multi && !root.manual ? root.openEditions("add", addButton)
                                                          : addIsos.add(root.distroId)
                }
            }
        }
    }

    // "+ Ajouter" (or "Autre version") on a system with several desktops
    AppMenu {
        id: editionMenu
        implicitWidth: 340
        MenuItem {
            enabled: false
            implicitHeight: 30
            contentItem: UiText {
                text: root.menuMode === "add" ? qsTr("Choisis ton environnement de bureau")
                                              : qsTr("Versions de quel bureau ?")
                px: 12
                font.weight: Font.DemiBold
                color: Theme.muted
            }
            background: null
        }
        Instantiator {
            model: root.multi ? root.editions : []
            delegate: AppMenuItem {
                required property var modelData
                readonly property bool busy: modelData.addState !== ""
                text: root.editionLabel(modelData)
                      + (modelData.onDrive ? qsTr(" · déjà sur la clé")
                         : modelData.addState === "queued" || modelData.addState === "fetching" ? qsTr(" · dans la file")
                         : modelData.addState === "done" ? qsTr(" · ajoutée") : "")
                iconName: modelData.onDrive ? "check" : (root.menuMode === "add" ? "plus" : "")
                enabled: root.menuMode === "versions" || (!modelData.onDrive && !busy && addIsos.hasDrive)
                Accessible.name: root.menuMode === "add" ? qsTr("Ajouter %1 %2 à la clé").arg(root.name).arg(text)
                                                         : qsTr("Choisir une autre version de %1 %2").arg(root.name).arg(text)
                onTriggered: root.menuMode === "add" ? addIsos.add(modelData.distroId)
                                                     : root.versionsRequested(modelData.distroId)
            }
            onObjectAdded: (index, object) => editionMenu.insertItem(index + 1, object)
            onObjectRemoved: (index, object) => editionMenu.removeItem(object)
        }
    }
}
