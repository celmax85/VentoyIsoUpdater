import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Detail of a catalogue system, opened by a click on its card: the whole
// description (the card cuts it), its desktops, the ISOs of it already on
// the drive and every version its publisher offers, each downloadable.
// Bound to addIsos (detailsOf, loadVersions/versions, add, addVersion).
ModalPopup {
    id: root
    property string distroId: ""
    property var d: ({})
    property bool stableOnly: true
    readonly property bool multi: (d.editions || []).length > 1
    width: Math.min(680, parent ? parent.width - 32 : 680)

    function show(id) {
        distroId = id
        reload()
        addIsos.loadVersions(id, "")
        open()
    }
    function reload() { d = addIsos.detailsOf(distroId) }
    function categoryLabel(c) {
        return ({ "linux": qsTr("Linux"), "windows": qsTr("Windows"), "tools": qsTr("Outils"),
                  "server": qsTr("Serveur"), "security": qsTr("Sécurité"), "gaming": qsTr("Jeux"),
                  "bsd": qsTr("BSD") })[c] || c
    }
    function statusLabel(s) {
        return ({ "ok": qsTr("À jour"), "outdated": qsTr("Mise à jour disponible"),
                  "superseded": qsTr("Ancienne version"), "manual": qsTr("À vérifier") })[s] || ""
    }

    // the drive and the queue change while it is open: "Sur la clé", "Dans la file"
    Connections {
        target: addIsos
        enabled: root.opened
        function onChanged() { root.reload() }
    }
    Connections {
        target: session
        enabled: root.opened
        function onResultsChanged() { root.reload() }
    }
    Connections {
        target: downloads
        enabled: root.opened
        function onChanged() { root.reload() }
    }

    contentItem: Flickable {
        id: flick
        implicitHeight: body.implicitHeight
        contentHeight: body.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}

        ColumnLayout {
            id: body
            width: flick.width
            spacing: 14
            Accessible.role: Accessible.Dialog
            Accessible.name: title.text

            // --- header ---------------------------------------------------------------
            RowLayout {
                Layout.fillWidth: true
                spacing: 14
                DistroLogo { Layout.alignment: Qt.AlignTop; logo: root.d.logo || ""; tint: root.d.color || Theme.muted; size: 52 }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    spacing: 4
                    UiText {
                        id: title
                        Layout.fillWidth: true
                        text: root.d.name || ""
                        px: 20
                        font.weight: Font.Bold
                        wrapMode: Text.WordWrap
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: 8
                        LevelPill { level: root.d.level || "" }
                        UiText { text: root.categoryLabel(root.d.category || ""); px: 13; color: Theme.muted; height: 24; verticalAlignment: Text.AlignVCenter }
                        UiText {
                            visible: (root.d.sizeBytes || 0) > 0
                            text: "· " + Fmt.size(root.d.sizeBytes || 0)
                            px: 13; color: Theme.muted; height: 24; verticalAlignment: Text.AlignVCenter
                        }
                        UiText {
                            visible: (root.d.arch || "") !== ""
                            text: "· " + (root.d.arch || "")
                            px: 13; color: Theme.muted; height: 24; verticalAlignment: Text.AlignVCenter
                        }
                    }
                }
                IconButton { Layout.alignment: Qt.AlignTop; iconName: "close"; label: qsTr("Fermer"); onClicked: root.close() }
            }

            UiText {
                Layout.fillWidth: true
                visible: text !== ""
                text: Fmt.en ? (root.d.summaryEn || "") : (root.d.summaryFr || "")
                wrapMode: Text.WordWrap
                lineHeight: 1.25
            }

            // --- desktops -------------------------------------------------------------------
            ColumnLayout {
                Layout.fillWidth: true
                visible: root.multi
                spacing: 6
                UiText { text: qsTr("Environnement de bureau"); font.weight: Font.DemiBold }
                Flow {
                    Layout.fillWidth: true
                    spacing: 6
                    Repeater {
                        model: root.multi ? root.d.editions : []
                        delegate: AbstractButton {
                            id: chip
                            required property var modelData
                            readonly property bool on: modelData.distroId === root.distroId
                            implicitHeight: 30
                            leftPadding: 12
                            rightPadding: 12
                            implicitWidth: implicitContentWidth + leftPadding + rightPadding
                            hoverEnabled: true
                            focusPolicy: Qt.StrongFocus
                            checkable: true
                            checked: on
                            Accessible.role: Accessible.RadioButton
                            Accessible.name: chipText.text + (modelData.onDrive ? ", " + qsTr("sur la clé") : "")
                            onClicked: root.show(modelData.distroId)
                            background: Rectangle {
                                radius: 15
                                color: chip.on ? Theme.accentsoft : chip.hovered ? Theme.hover : Theme.surface2
                                border.width: chip.visualFocus ? 2 : 1
                                border.color: chip.visualFocus ? Theme.focus : chip.on ? Theme.accentline : Theme.border
                            }
                            contentItem: RowLayout {
                                spacing: 4
                                Icon { visible: chip.modelData.onDrive; name: "check"; size: 13; color: Theme.ok }
                                UiText {
                                    id: chipText
                                    text: Fmt.en ? chip.modelData.labelEn : chip.modelData.labelFr
                                    px: 13
                                    font.weight: chip.on ? Font.DemiBold : Font.Normal
                                    color: chip.on ? Theme.accent : Theme.text
                                }
                            }
                        }
                    }
                }
            }

            // --- actions --------------------------------------------------------------------
            Flow {
                Layout.fillWidth: true
                spacing: 8
                AppButton {
                    visible: !root.d.manual && !root.d.onDrive
                    kind: (root.d.addState || "") === "" ? "primary" : "secondary"
                    iconName: (root.d.addState || "") === "" ? "plus" : ""
                    enabled: (root.d.addState || "") === "" && addIsos.hasDrive
                    text: (root.d.addState || "") === "fetching" ? qsTr("Recherche…")
                        : root.d.addState === "queued" ? qsTr("Dans la file")
                        : root.d.addState === "done" ? qsTr("Ajoutée")
                        : (root.d.latestVersion ? qsTr("Ajouter la version %1").arg(root.d.latestVersion) : qsTr("Ajouter"))
                    onClicked: addIsos.add(root.distroId)
                }
                AppButton {
                    visible: (root.d.homepage || "") !== ""
                    kind: root.d.manual ? "primary" : "ghost"
                    iconName: "external"
                    text: root.d.manual ? qsTr("Télécharger sur le site officiel") : qsTr("Site officiel")
                    onClicked: Qt.openUrlExternally(root.d.homepage)
                }
            }
            UiText {
                Layout.fillWidth: true
                visible: !addIsos.hasDrive && !root.d.manual
                wrapMode: Text.WordWrap
                px: 13
                color: Theme.muted
                text: qsTr("Branche une clé Ventoy pour y ajouter ce système.")
            }

            // --- on the drive ----------------------------------------------------------------
            UiText { text: qsTr("Sur ta clé"); font.weight: Font.DemiBold; Layout.topMargin: 4 }
            UiText {
                Layout.fillWidth: true
                visible: (root.d.installed || []).length === 0
                px: 13
                color: Theme.muted
                wrapMode: Text.WordWrap
                text: addIsos.hasDrive ? qsTr("Aucune version de ce système sur la clé.") : qsTr("Aucune clé branchée.")
            }
            Repeater {
                model: root.d.installed || []
                delegate: Rectangle {
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: instRow.implicitHeight + 16
                    radius: 10
                    color: Theme.surface2
                    RowLayout {
                        id: instRow
                        anchors.fill: parent
                        anchors.margins: 8
                        anchors.leftMargin: 12
                        spacing: 10
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            spacing: 1
                            UiText {
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                                font.weight: Font.DemiBold
                                text: (modelData.version ? qsTr("Version %1").arg(modelData.version) : modelData.name)
                                      + (root.multi && modelData.name ? " · " + modelData.name : "")
                            }
                            UiText {
                                Layout.fillWidth: true
                                mono: true; px: 11; color: Theme.muted
                                elide: Text.ElideMiddle
                                text: (modelData.folder && modelData.folder !== "/" ? modelData.folder.replace(/^\//, "") + "/" : "")
                                      + modelData.filename + "  ·  " + Fmt.size(modelData.sizeBytes)
                            }
                        }
                        Icon {
                            visible: modelData.integrity === "ok" || modelData.integrity === "bad"
                            name: modelData.integrity === "bad" ? "warning" : modelData.integrityBasis === "copy" ? "check" : "shield"
                            size: 14
                            color: modelData.integrity === "ok" ? Theme.ok : Theme.danger
                        }
                        UiText {
                            text: root.statusLabel(modelData.status)
                            visible: text !== ""
                            px: 12
                            font.weight: Font.DemiBold
                            color: modelData.status === "ok" ? Theme.ok : modelData.status === "outdated" ? Theme.warn : Theme.muted
                        }
                    }
                }
            }

            // --- published versions -----------------------------------------------------------
            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 4
                visible: !root.d.manual
                spacing: 10
                UiText { Layout.fillWidth: true; text: qsTr("Versions téléchargeables"); font.weight: Font.DemiBold }
                Toggle {
                    checked: root.stableOnly
                    accessibleName: qsTr("Versions stables uniquement")
                    onToggled: root.stableOnly = checked
                }
                UiText { text: qsTr("Stables uniquement"); px: 13; color: Theme.muted }
            }
            RowLayout {
                visible: !root.d.manual && addIsos.versionsState === "loading"
                spacing: 10
                Spinner { size: 16 }
                UiText { text: qsTr("On demande la liste à l'éditeur…"); color: Theme.muted }
            }
            UiText {
                visible: !root.d.manual && addIsos.versionsState === "done" && versionRep.count === 0
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                color: Theme.muted
                px: 13
                text: qsTr("Aucune version trouvée : l'éditeur ne publie pas sa liste, ou la connexion a échoué.")
            }
            Repeater {
                id: versionRep
                model: root.d.manual ? null : addIsos.versions
                delegate: Rectangle {
                    id: v
                    required property int index
                    required property var model
                    readonly property bool shown: !root.stableOnly || model.stable
                    Layout.fillWidth: true
                    visible: shown
                    implicitHeight: shown ? vRow.implicitHeight + 14 : 0
                    radius: 10
                    color: index % 2 === 0 ? Theme.surface2 : "transparent"
                    RowLayout {
                        id: vRow
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.leftMargin: 12
                        anchors.rightMargin: 8
                        spacing: 10
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            spacing: 1
                            Flow {
                                Layout.fillWidth: true
                                spacing: 8
                                UiText { text: v.model.version + (v.model.label ? " · " + v.model.label : ""); font.weight: Font.DemiBold }
                                UiText { visible: v.model.isLatest; text: qsTr("dernière"); px: 12; color: Theme.ok; font.weight: Font.DemiBold }
                                UiText { visible: !v.model.stable; text: qsTr("non stable"); px: 12; color: Theme.warn; font.weight: Font.DemiBold }
                            }
                            UiText {
                                Layout.fillWidth: true
                                mono: true; px: 11; color: Theme.muted
                                elide: Text.ElideMiddle
                                text: v.model.filename + (v.model.sizeBytes > 0 ? "  ·  " + Fmt.size(v.model.sizeBytes) : "")
                            }
                        }
                        UiText { visible: v.model.onDrive; text: qsTr("Sur la clé"); px: 13; color: Theme.ok; font.weight: Font.DemiBold }
                        AppButton {
                            visible: !v.model.onDrive
                            implicitHeight: 30
                            kind: v.model.state === "" ? "secondary" : "ghost"
                            iconName: v.model.state === "" ? "download" : "check"
                            enabled: v.model.state === "" && addIsos.hasDrive
                            text: v.model.state === "" ? qsTr("Télécharger") : qsTr("Dans la file")
                            accessibleName: qsTr("Télécharger la version %1").arg(v.model.version)
                            onClicked: addIsos.addVersion(v.index)
                        }
                    }
                }
            }
        }
    }
}
