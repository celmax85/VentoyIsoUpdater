import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// A ready-made selection, adjusted before use: which systems to take, and
// for each one "Dernière version", "Dernière LTS" or a precise version
// (picked in the version browser). Then add them to the drive, or keep
// them as a profile (the same three rules). Bound to addIsos.
ModalPopup {
    id: root
    width: Math.min(620, parent ? parent.width - 48 : 620)
    signal pickVersion(string distroId)     // opens the version browser in "choose" mode
    signal profileCreated()

    readonly property var sel: addIsos.editedSelection
    function label(o, key) { return o && o[key + "Fr"] ? (Fmt.en ? o[key + "En"] : o[key + "Fr"]) : "" }
    function show(selectionId) {
        addIsos.openSelection(selectionId)
        open()
    }
    onClosed: addIsos.closeSelection()

    function ruleText(r) {
        if (r.manual) return qsTr("Site officiel")
        if (r.rule === "lts") return r.ltsVersion !== "" ? qsTr("Dernière LTS · %1").arg(r.ltsVersion) : qsTr("Dernière LTS")
        if (r.rule === "pinned") return qsTr("Version %1").arg(r.version)
        return r.latestVersion !== "" ? qsTr("Dernière version · %1").arg(r.latestVersion) : qsTr("Dernière version")
    }

    contentItem: ColumnLayout {
        spacing: 14
        Accessible.role: Accessible.Dialog
        Accessible.name: title.text

        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            Rectangle {
                width: 38; height: 38; radius: 10
                color: Theme.accentsoft
                Icon { anchors.centerIn: parent; name: root.sel.icon || "layers"; size: 20; color: Theme.accent }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                UiText { id: title; text: root.label(root.sel, "label"); px: 17; font.weight: Font.Bold }
                UiText {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    px: 13
                    color: Theme.muted
                    text: qsTr("Coche les ISO à prendre et choisis la version de chacune.")
                }
            }
            IconButton { Layout.alignment: Qt.AlignTop; iconName: "close"; label: qsTr("Fermer"); onClicked: root.close() }
        }

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(contentHeight, root.parent ? root.parent.height * 0.5 : 360)
            clip: true
            spacing: 2
            model: addIsos.selectionItems
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            Accessible.role: Accessible.List
            delegate: Rectangle {
                id: row
                required property int index
                required property var model
                width: ListView.view.width
                implicitHeight: line.implicitHeight + 16
                radius: 10
                color: index % 2 === 0 ? Theme.surface2 : "transparent"
                RowLayout {
                    id: line
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.leftMargin: 10
                    anchors.rightMargin: 8
                    spacing: 10
                    CheckBox {
                        id: take
                        checked: row.model.include
                        Accessible.name: qsTr("Prendre %1").arg(row.model.name)
                        onToggled: addIsos.setSelectionInclude(row.model.distroId, checked)
                        padding: 0
                        indicator: Rectangle {
                            width: 20; height: 20; radius: 6
                            color: take.checked ? Theme.accentbg : Theme.surface
                            border.width: take.visualFocus ? 2 : 1.5
                            border.color: take.visualFocus ? Theme.focus : (take.checked ? Theme.accentbg : Theme.border)
                            Icon { anchors.centerIn: parent; visible: take.checked; name: "check"; size: 14; color: Theme.onaccent }
                        }
                    }
                    DistroLogo { logo: row.model.logo; tint: row.model.tint; size: 28 }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        spacing: 1
                        UiText {
                            Layout.fillWidth: true
                            text: row.model.name
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                            color: row.model.include ? Theme.text : Theme.muted
                        }
                        UiText {
                            Layout.fillWidth: true
                            px: 12
                            color: row.model.onDrive ? Theme.ok : Theme.muted
                            elide: Text.ElideRight
                            text: [row.model.onDrive ? (row.model.localVersion !== "" ? qsTr("Sur la clé : %1").arg(row.model.localVersion)
                                                                                      : qsTr("Déjà sur la clé")) : "",
                                   row.model.addState === "queued" ? qsTr("Dans la file") : "",
                                   row.model.sizeBytes > 0 ? Fmt.size(row.model.sizeBytes) : ""]
                                  .filter(function (x) { return x }).join(" · ")
                        }
                    }
                    Spinner { visible: row.model.loading; size: 14 }
                    // version: the menu offers the rules of the profiles
                    AppButton {
                        id: verBtn
                        enabled: !row.model.manual
                        implicitHeight: 30
                        Layout.maximumWidth: list.width * 0.45
                        kind: "secondary"
                        text: root.ruleText(row.model) + (row.model.manual ? "" : "  ▾")
                        accessibleName: qsTr("Version de %1 : %2").arg(row.model.name).arg(root.ruleText(row.model))
                        onClicked: verMenu.popup(verBtn, 0, verBtn.height + 4)
                        AppMenu {
                            id: verMenu
                            implicitWidth: 260
                            AppMenuItem {
                                current: row.model.rule === "latest"
                                text: row.model.latestVersion !== "" ? qsTr("Dernière version · %1").arg(row.model.latestVersion)
                                                                     : qsTr("Dernière version")
                                onTriggered: addIsos.setSelectionRule(row.model.distroId, "latest")
                            }
                            AppMenuItem {
                                visible: row.model.supportsLts
                                height: visible ? implicitHeight : 0
                                current: row.model.rule === "lts"
                                text: row.model.ltsVersion !== "" ? qsTr("Dernière LTS · %1").arg(row.model.ltsVersion)
                                                                  : qsTr("Dernière LTS")
                                onTriggered: addIsos.setSelectionRule(row.model.distroId, "lts")
                            }
                            AppMenuItem {
                                iconName: "list"
                                current: row.model.rule === "pinned"
                                text: row.model.rule === "pinned" ? qsTr("Version %1 (changer…)").arg(row.model.version)
                                                                  : qsTr("Une version précise…")
                                onTriggered: root.pickVersion(row.model.distroId)
                            }
                        }
                    }
                }
            }
        }

        UiText {
            visible: (root.sel.manual || 0) > 0
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            px: 12
            color: Theme.muted
            text: qsTr("Les systèmes à télécharger sur leur site officiel (Windows…) sont gardés dans le profil, mais pas téléchargés ici.")
        }

        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }

        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            UiText {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                px: 13
                color: Theme.muted
                text: (root.sel.count || 0) === 0 ? qsTr("Aucune ISO cochée.")
                      : qsTr("%1 ISO · %2").arg(root.sel.count).arg(Fmt.size(root.sel.sizeBytes || 0))
            }
            AppButton {
                text: qsTr("Créer un profil")
                iconName: "profiles"
                enabled: (root.sel.count || 0) > 0
                onClicked: {
                    addIsos.profileFromEditedSelection()
                    root.profileCreated()
                    root.close()
                }
            }
            AppButton {
                kind: "primary"
                iconName: "plus"
                enabled: addIsos.hasDrive && (root.sel.addable || 0) > 0
                text: (root.sel.addable || 0) > 0 ? qsTr("Ajouter à la clé · %1").arg(Fmt.size(root.sel.addBytes || 0))
                                                  : qsTr("Ajouter à la clé")
                onClicked: {
                    addIsos.addSelectionItems()
                    root.close()
                }
            }
        }
    }
}
