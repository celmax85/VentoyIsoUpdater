import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"

// V2-Profils: the profiles (lists of ISOs a drive must keep up to date),
// compared with the drive currently open. Bound to `profiles`.
Item {
    id: page
    signal applyToOtherDrive()
    signal pickVersion(string distroId)      // opens the version browser ("Une version précise…")

    readonly property var cur: profiles.current
    readonly property bool hasCurrent: profiles.currentId !== ""
    readonly property bool analysed: cur.state !== undefined && cur.state !== "unknown"
    readonly property bool narrow: width < 860 * Theme.textFactor

    function ruleText(rule, version) {
        if (rule === "lts") return qsTr("Dernière LTS")
        if (rule === "pinned") return qsTr("Version fixée : %1").arg(version)
        return qsTr("Dernière version")
    }
    function statusSpec(r) {
        if (r.status === "conform") {
            if (r.rule === "pinned") return [qsTr("Conforme"), Theme.ok, Theme.oksoft]
            return [r.localVersion ? qsTr("À jour (%1)").arg(r.localVersion) : qsTr("À jour"), Theme.ok, Theme.oksoft]
        }
        if (r.status === "outdated") {
            if (r.rule === "pinned")
                return [r.localVersion ? qsTr("Autre version (%1)").arg(r.localVersion) : qsTr("Autre version"), Theme.warn, Theme.warnsoft]
            return [r.localVersion && r.target ? qsTr("Périmée (%1 → %2)").arg(r.localVersion).arg(r.target) : qsTr("Périmée"),
                    Theme.warn, Theme.warnsoft]
        }
        if (r.status === "missing") return [qsTr("Absente de la clé"), Theme.danger, Theme.dangersoft]
        return [qsTr("Non comparée"), Theme.faint, Theme.surface2]
    }
    function profileLine(p) {
        if (p.state === "unknown") return [drives.hasDrive ? qsTr("Analyse de la clé…") : qsTr("Aucune clé branchée"), Theme.muted]
        if (p.state === "absent") return [qsTr("Pas appliqué ici"), Theme.muted]
        var todo = p.outdated + p.missing
        if (todo === 0) return [qsTr("Conforme"), Theme.ok]
        return [todo === 1 ? qsTr("1 action à faire") : qsTr("%1 actions à faire").arg(todo), Theme.warn]
    }
    function isoCount(n) { return n === 1 ? qsTr("1 ISO") : qsTr("%1 ISO").arg(n) }

    Flickable {
        id: flick
        anchors.fill: parent
        contentHeight: col.implicitHeight + 56
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.vertical: ScrollBar {}

        ColumnLayout {
            id: col
            x: 32
            y: 28
            width: flick.width - 64
            spacing: 20

            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                PageHeader {
                    Layout.fillWidth: true
                    title: qsTr("Profils de clé")
                    subtitle: qsTr("Un profil, c'est la liste des ISO qu'une clé doit toujours avoir, à jour.")
                }
                AppButton {
                    Layout.alignment: Qt.AlignBottom
                    iconName: "upload"
                    text: qsTr("Importer un profil")
                    onClicked: importDialog.open()
                }
                AppButton {
                    Layout.alignment: Qt.AlignBottom
                    kind: "primary"
                    iconName: "plus"
                    text: qsTr("Nouveau profil")
                    onClicked: nameDialog.ask("", "")
                }
            }

            // ---- no profile yet ----
            Card {
                visible: profiles.count === 0
                Layout.fillWidth: true
                Layout.maximumWidth: 760
                padding: 24
                implicitHeight: emptyCol.implicitHeight + 48
                ColumnLayout {
                    id: emptyCol
                    width: parent.width
                    spacing: 12
                    Icon { name: "profiles"; size: 28; color: Theme.accent }
                    UiText { text: qsTr("Aucun profil pour l'instant"); px: 17; font.weight: Font.Bold }
                    UiText {
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        color: Theme.muted
                        text: qsTr("Crée un profil (par exemple « Clé dépannage ») avec les ISO à garder : l'appli te dira ce qui manque ou est périmé sur chaque clé, et pourra en préparer une nouvelle en un clic.")
                    }
                    RowLayout {
                        spacing: 10
                        AppButton { kind: "primary"; iconName: "plus"; text: qsTr("Nouveau profil"); onClicked: nameDialog.ask("", "") }
                        AppButton { iconName: "upload"; text: qsTr("Importer un profil"); onClicked: importDialog.open() }
                    }
                }
            }

            GridLayout {
                visible: profiles.count > 0
                Layout.fillWidth: true
                columns: page.narrow ? 1 : 2
                columnSpacing: 20
                rowSpacing: 16

                // ---- the list ----
                ColumnLayout {
                    Layout.alignment: Qt.AlignTop
                    Layout.fillWidth: page.narrow
                    Layout.preferredWidth: page.narrow ? -1 : 250
                    Layout.maximumWidth: page.narrow ? 100000 : 250
                    spacing: 8
                    Accessible.role: Accessible.List
                    Accessible.name: qsTr("Profils")
                    Repeater {
                        model: profiles.model
                        delegate: AbstractButton {
                            id: pcard
                            required property string profileId
                            required property string name
                            required property string state
                            required property int total
                            required property int outdated
                            required property int missing
                            required property real sizeBytes
                            readonly property bool on: profiles.currentId === profileId
                            readonly property var line: page.profileLine({ state: state, outdated: outdated, missing: missing })
                            Layout.fillWidth: true
                            implicitHeight: pcol.implicitHeight + 28
                            hoverEnabled: true
                            focusPolicy: Qt.StrongFocus
                            Accessible.role: Accessible.ListItem
                            Accessible.name: name + ", " + page.isoCount(total) + ", " + line[0]
                            onClicked: profiles.select(profileId)
                            background: Rectangle {
                                radius: 14
                                color: pcard.on ? Theme.accentsoft : (pcard.hovered ? Theme.hover : Theme.surface)
                                border.width: pcard.visualFocus ? 2 : 1
                                border.color: pcard.visualFocus ? Theme.focus : (pcard.on ? Theme.accent : Theme.border)
                            }
                            contentItem: Item {
                                ColumnLayout {
                                    id: pcol
                                    x: 14
                                    y: 14
                                    width: parent.width - 28
                                    spacing: 4
                                    UiText { Layout.fillWidth: true; text: pcard.name; px: 15; font.weight: Font.Bold; elide: Text.ElideRight }
                                    UiText {
                                        px: 12
                                        color: Theme.muted
                                        text: page.isoCount(pcard.total) + (pcard.sizeBytes > 0 ? " · " + Fmt.size(pcard.sizeBytes) : "")
                                    }
                                    UiText { px: 12; font.weight: Font.DemiBold; color: pcard.line[1]; text: pcard.line[0] }
                                }
                            }
                        }
                    }
                }

                // ---- the selected profile ----
                ColumnLayout {
                    Layout.alignment: Qt.AlignTop
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    spacing: 16
                    visible: page.hasCurrent

                    Card {
                        Layout.fillWidth: true
                        padding: 20
                        implicitHeight: detail.implicitHeight + 40
                        ColumnLayout {
                            id: detail
                            width: parent.width
                            spacing: 16

                            GridLayout {
                                Layout.fillWidth: true
                                columns: detail.width > 620 * Theme.textFactor ? 4 : 2
                                columnSpacing: 8
                                rowSpacing: 10
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                    Layout.row: 0
                                    Layout.column: 0
                                    spacing: 4
                                    UiText {
                                        Layout.fillWidth: true
                                        text: page.cur.name || ""
                                        px: 20
                                        font.weight: Font.Bold
                                        elide: Text.ElideRight
                                        Accessible.role: Accessible.Heading
                                    }
                                    UiText {
                                        px: 13
                                        color: Theme.muted
                                        text: drives.hasDrive ? qsTr("Comparé à : %1").arg(Fmt.driveName(drives.current))
                                                              : qsTr("Branche une clé pour la comparer à ce profil")
                                    }
                                }
                                IconButton {
                                    id: moreBtn
                                    Layout.column: parent.columns - 1
                                    Layout.row: 0
                                    Layout.alignment: Qt.AlignTop
                                    size: 32
                                    iconName: "more"
                                    label: qsTr("Plus d'actions")
                                    onClicked: moreMenu.popup(moreBtn, 0, moreBtn.height + 4)
                                    AppMenu {
                                        id: moreMenu
                                        AppMenuItem { iconName: "pencil"; text: qsTr("Renommer"); onTriggered: nameDialog.ask(profiles.currentId, page.cur.name) }
                                        AppMenuItem { iconName: "trash"; danger: true; text: qsTr("Supprimer le profil"); onTriggered: deleteDialog.open() }
                                    }
                                }
                                Row {
                                    Layout.row: parent.columns === 4 ? 0 : 1
                                    Layout.column: parent.columns === 4 ? 1 : 0
                                    Layout.columnSpan: parent.columns === 4 ? 2 : 2
                                    Layout.alignment: parent.columns === 4 ? Qt.AlignRight | Qt.AlignTop : Qt.AlignLeft
                                    spacing: 8
                                    AppButton {
                                        implicitHeight: 32
                                        iconName: "usb"
                                        text: qsTr("Appliquer à une autre clé")
                                        enabled: (page.cur.total || 0) > 0
                                        onClicked: page.applyToOtherDrive()
                                    }
                                    AppButton { implicitHeight: 32; iconName: "share"; text: qsTr("Exporter"); onClicked: exportDialog.open() }
                                }
                            }

                            // summary band
                            Rectangle {
                                Layout.fillWidth: true
                                visible: (page.cur.total || 0) > 0
                                implicitHeight: band.implicitHeight + 28
                                radius: 12
                                readonly property bool todo: page.analysed && ((page.cur.outdated || 0) + (page.cur.missing || 0)) > 0
                                readonly property bool neutral: !page.analysed || page.cur.state === "absent"
                                color: neutral ? Theme.surface2 : todo ? Theme.warnsoft : Theme.oksoft
                                border.color: neutral ? Theme.border : todo ? Theme.warnline : Theme.okline
                                GridLayout {
                                    id: band
                                    x: 16
                                    y: 14
                                    width: parent.width - 32
                                    // one line when everything fits (counters + button), stacked otherwise
                                    readonly property real needed: [counters, busyText, fixButton, okText]
                                        .filter(function (it) { return it.visible })
                                        .reduce(function (sum, it, i) { return sum + it.implicitWidth + (i > 0 ? columnSpacing : 0) }, 0)
                                    columns: width >= needed + 24 ? 4 : 1
                                    columnSpacing: 16
                                    rowSpacing: 10
                                    UiText {
                                        visible: !page.analysed
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                        color: Theme.muted
                                        text: drives.hasDrive ? qsTr("Analyse de la clé en cours…")
                                                              : qsTr("Aucune clé branchée : l'état de chaque ISO s'affichera ici.")
                                    }
                                    UiText {
                                        visible: page.cur.state === "absent"
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                        color: Theme.muted
                                        text: qsTr("Aucune ISO de ce profil n'est sur cette clé.")
                                    }
                                    Row {
                                        id: counters
                                        visible: page.analysed && page.cur.state !== "absent"
                                        Layout.fillWidth: true
                                        spacing: 18
                                        Repeater {
                                            model: [
                                                [page.cur.conform || 0, page.cur.conform === 1 ? qsTr("conforme") : qsTr("conformes"), Theme.ok],
                                                [page.cur.outdated || 0, page.cur.outdated === 1 ? qsTr("périmée") : qsTr("périmées"), Theme.warn],
                                                [page.cur.missing || 0, page.cur.missing === 1 ? qsTr("manquante") : qsTr("manquantes"), Theme.danger]
                                            ]
                                            delegate: Row {
                                                required property var modelData
                                                spacing: 6
                                                UiText { text: modelData[0]; px: 18; font.weight: Font.Bold; color: modelData[2]; anchors.baseline: lbl.baseline }
                                                UiText { id: lbl; text: modelData[1]; px: 13; color: Theme.muted }
                                            }
                                        }
                                    }
                                    UiText {
                                        id: busyText
                                        visible: page.analysed && (page.cur.busyCount || 0) > 0
                                        px: 13
                                        color: Theme.accent
                                        text: qsTr("%1 en cours").arg(page.cur.busyCount || 0)
                                    }
                                    AppButton {
                                        id: fixButton
                                        visible: page.analysed && (page.cur.fixCount || 0) > 0
                                        kind: "primary"
                                        text: (page.cur.state === "absent" ? qsTr("Tout ajouter · %1") : qsTr("Tout mettre en conformité · %1"))
                                              .arg(Fmt.size(page.cur.fixBytes || 0))
                                        onClicked: profiles.fixAll()
                                    }
                                    UiText {
                                        id: okText
                                        visible: page.analysed && (page.cur.fixCount || 0) === 0 && (page.cur.busyCount || 0) === 0
                                                 && ((page.cur.outdated || 0) + (page.cur.missing || 0)) === 0
                                        px: 13
                                        font.weight: Font.DemiBold
                                        color: Theme.ok
                                        text: qsTr("La clé suit ce profil")
                                    }
                                }
                            }

                            // rows
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Repeater {
                                    model: profiles.items
                                    delegate: Rectangle {
                                        id: irow
                                        required property int index
                                        required property string distroId
                                        required property string name
                                        required property string logo
                                        required property string tint
                                        required property string rule
                                        required property string version
                                        required property string status
                                        required property string localVersion
                                        required property string target
                                        required property string busy
                                        required property bool manual
                                        required property bool supportsLts
                                        required property string pinTo
                                        readonly property var spec: page.statusSpec({ status: status, rule: rule, localVersion: localVersion, target: target })
                                        Layout.fillWidth: true
                                        implicitHeight: 56
                                        radius: 12
                                        color: rowHover.hovered ? Theme.hover : "transparent"
                                        HoverHandler { id: rowHover }
                                        Accessible.role: Accessible.ListItem
                                        Accessible.name: name + ", " + page.ruleText(rule, version) + ", " + spec[0]

                                        RowLayout {
                                            anchors.fill: parent
                                            anchors.leftMargin: 12
                                            anchors.rightMargin: 6
                                            spacing: 12
                                            DistroLogo { logo: irow.logo; tint: irow.tint || Theme.faint; size: 32 }
                                            ColumnLayout {
                                                Layout.fillWidth: true
                                                Layout.minimumWidth: 0
                                                spacing: 1
                                                UiText { Layout.fillWidth: true; text: irow.name; px: 14; font.weight: Font.DemiBold; elide: Text.ElideRight }
                                                AbstractButton {
                                                    id: ruleBtn
                                                    implicitHeight: 20
                                                    implicitWidth: ruleRow.implicitWidth
                                                    hoverEnabled: true
                                                    focusPolicy: Qt.StrongFocus
                                                    Accessible.name: qsTr("Règle : %1. Changer").arg(page.ruleText(irow.rule, irow.version))
                                                    onClicked: ruleMenu.popup(ruleBtn, 0, ruleBtn.height + 2)
                                                    contentItem: Row {
                                                        id: ruleRow
                                                        spacing: 3
                                                        UiText {
                                                            text: page.ruleText(irow.rule, irow.version)
                                                            px: 12
                                                            color: ruleBtn.hovered || ruleBtn.visualFocus ? Theme.accent : Theme.muted
                                                            font.underline: ruleBtn.hovered
                                                        }
                                                        Icon { name: "chevronDown"; size: 12; color: Theme.faint; anchors.verticalCenter: parent.verticalCenter }
                                                    }
                                                    background: Rectangle { radius: 4; color: "transparent"; border.width: ruleBtn.visualFocus ? 2 : 0; border.color: Theme.focus }
                                                    AppMenu {
                                                        id: ruleMenu
                                                        AppMenuItem {
                                                            text: qsTr("Dernière version")
                                                            current: irow.rule === "latest"
                                                            onTriggered: profiles.setRule(irow.distroId, "latest", "")
                                                        }
                                                        AppMenuItem {
                                                            text: qsTr("Dernière LTS (support long)")
                                                            current: irow.rule === "lts"
                                                            enabled: irow.supportsLts
                                                            height: irow.supportsLts ? implicitHeight : 0
                                                            visible: irow.supportsLts
                                                            onTriggered: profiles.setRule(irow.distroId, "lts", "")
                                                        }
                                                        AppMenuItem {
                                                            // shortcut: the version on the drive (or the latest)
                                                            visible: irow.pinTo !== "" && !(irow.rule === "pinned" && irow.version === irow.pinTo)
                                                            height: visible ? implicitHeight : 0
                                                            text: qsTr("Fixer à la version %1").arg(irow.pinTo)
                                                            onTriggered: profiles.setRule(irow.distroId, "pinned", irow.pinTo)
                                                        }
                                                        AppMenuItem {
                                                            iconName: irow.rule === "pinned" ? "" : "list"
                                                            current: irow.rule === "pinned"
                                                            visible: !irow.manual
                                                            height: visible ? implicitHeight : 0
                                                            text: irow.rule === "pinned" ? qsTr("Version %1 (changer…)").arg(irow.version)
                                                                                         : qsTr("Une version précise…")
                                                            onTriggered: page.pickVersion(irow.distroId)
                                                        }
                                                        AppMenuItem {
                                                            // systems downloaded from their website: only the shortcut above
                                                            visible: irow.manual && irow.rule === "pinned"
                                                            height: visible ? implicitHeight : 0
                                                            current: true
                                                            text: qsTr("Version fixée : %1").arg(irow.version)
                                                        }
                                                    }
                                                }
                                            }
                                            Rectangle {
                                                implicitHeight: 26
                                                implicitWidth: Math.min(stText.implicitWidth + 20, 230 * Theme.textFactor)
                                                Layout.maximumWidth: irow.width * 0.3
                                                Layout.minimumWidth: 0
                                                radius: 13
                                                color: irow.spec[2]
                                                UiText {
                                                    id: stText
                                                    anchors.centerIn: parent
                                                    width: Math.min(implicitWidth, parent.width - 16)
                                                    elide: Text.ElideRight
                                                    text: irow.spec[0]
                                                    px: 12
                                                    font.weight: Font.DemiBold
                                                    color: irow.spec[1]
                                                }
                                            }
                                            Item {
                                                Layout.preferredWidth: (irow.width > 560 * Theme.textFactor ? 126 : 96) * Theme.textFactor
                                                implicitHeight: 32
                                                RowLayout {
                                                    visible: irow.busy !== ""
                                                    anchors.right: parent.right
                                                    anchors.verticalCenter: parent.verticalCenter
                                                    spacing: 6
                                                    Spinner { size: 12; color: Theme.accent }
                                                    UiText { text: irow.busy === "fetching" ? qsTr("Recherche…") : qsTr("En file"); px: 12; color: Theme.accent }
                                                }
                                                AppButton {
                                                    visible: irow.busy === "" && (irow.status === "outdated" || irow.status === "missing")
                                                    anchors.right: parent.right
                                                    anchors.verticalCenter: parent.verticalCenter
                                                    implicitHeight: 32
                                                    kind: irow.manual ? "secondary" : "primary"
                                                    iconName: irow.manual ? "external" : ""
                                                    // a pinned version is not always newer than the one on the drive
                                                    text: irow.manual ? qsTr("Télécharger") : irow.status === "missing" ? qsTr("Ajouter")
                                                        : irow.rule === "pinned" ? qsTr("Télécharger") : qsTr("Mettre à jour")
                                                    accessibleName: text + " " + irow.name
                                                    onClicked: profiles.fixItem(irow.distroId)
                                                }
                                            }
                                            IconButton {
                                                size: 32
                                                iconName: "close"
                                                label: qsTr("Retirer %1 du profil").arg(irow.name)
                                                onClicked: profiles.removeItem(irow.distroId)
                                            }
                                        }
                                    }
                                }
                                UiText {
                                    visible: (page.cur.total || 0) === 0
                                    Layout.topMargin: 6
                                    color: Theme.muted
                                    text: qsTr("Ce profil est vide : ajoute les ISO que la clé doit toujours avoir.")
                                }
                            }

                            AppButton {
                                kind: "ghost"
                                iconName: "plus"
                                text: qsTr("Ajouter une ISO au profil")
                                onClicked: picker.open()
                            }
                        }
                    }

                    Card {
                        Layout.fillWidth: true
                        padding: 16
                        implicitHeight: tipRow.implicitHeight + 32
                        RowLayout {
                            id: tipRow
                            width: parent.width
                            spacing: 12
                            Icon { Layout.alignment: Qt.AlignTop; name: "info"; size: 18; color: Theme.accent }
                            UiText {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                px: 13
                                color: Theme.muted
                                textFormat: Text.StyledText
                                text: "<b>" + qsTr("Clé vierge ?") + "</b> " + qsTr("Branche-la puis « Appliquer à une autre clé » : Ventoy est installé, les ISO du profil téléchargées puis copiées dessus. L'export donne un petit fichier .ventoyprofile à envoyer à un collègue.")
                            }
                        }
                    }
                }
            }
        }
    }

    // ---- dialogs ----------------------------------------------------------------
    FileDialog {
        id: importDialog
        title: qsTr("Importer un profil")
        nameFilters: [qsTr("Profils VentoyIsoUpdater (*.ventoyprofile)")]
        onAccepted: profiles.importFile(selectedFile.toString())
    }
    FileDialog {
        id: exportDialog
        title: qsTr("Exporter le profil")
        fileMode: FileDialog.SaveFile
        defaultSuffix: "ventoyprofile"
        nameFilters: [qsTr("Profils VentoyIsoUpdater (*.ventoyprofile)")]
        onAccepted: profiles.exportCurrent(selectedFile.toString())
    }

    // new profile / rename
    ModalPopup {
        id: nameDialog
        property string profileId: ""
        function ask(id, name) {
            profileId = id
            nameField.text = name || ""
            open()
        }
        function save() {
            if (nameField.text.trim() === "") return
            if (profileId === "") profiles.newProfile(nameField.text)
            else profiles.rename(profileId, nameField.text)
            close()
        }
        onOpened: { nameField.selectAll(); nameField.forceActiveFocus() }
        contentItem: ColumnLayout {
            spacing: 14
            Accessible.role: Accessible.Dialog
            Accessible.name: nameDialog.profileId === "" ? qsTr("Nouveau profil") : qsTr("Renommer le profil")
            UiText { text: nameDialog.profileId === "" ? qsTr("Nouveau profil") : qsTr("Renommer le profil"); px: 16; font.weight: Font.Bold }
            UiText {
                visible: nameDialog.profileId === ""
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                px: 13
                color: Theme.muted
                text: qsTr("Donne-lui un nom qui dit à quoi sert la clé. Tu ajouteras les ISO juste après.")
            }
            TextField {
                id: nameField
                Layout.fillWidth: true
                implicitHeight: 40
                maximumLength: 60
                placeholderText: qsTr("Par exemple : Clé dépannage")
                placeholderTextColor: Theme.faint
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fs(14)
                leftPadding: 12
                selectionColor: Theme.accentsoft
                selectedTextColor: Theme.text
                Accessible.name: qsTr("Nom du profil")
                background: Rectangle {
                    radius: Theme.radiusButton
                    color: Theme.surface
                    border.width: nameField.activeFocus ? 2 : 1
                    border.color: nameField.activeFocus ? Theme.focus : Theme.border
                }
                onAccepted: nameDialog.save()
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 8
                AppButton { kind: "ghost"; text: qsTr("Annuler"); onClicked: nameDialog.close() }
                AppButton {
                    kind: "primary"
                    enabled: nameField.text.trim() !== ""
                    text: nameDialog.profileId === "" ? qsTr("Créer") : qsTr("Enregistrer")
                    onClicked: nameDialog.save()
                }
            }
        }
    }

    ModalPopup {
        id: deleteDialog
        contentItem: ColumnLayout {
            spacing: 14
            Accessible.role: Accessible.Dialog
            Accessible.name: qsTr("Supprimer le profil")
            UiText { text: qsTr("Supprimer « %1 » ?").arg(page.cur.name || ""); px: 16; font.weight: Font.Bold; Layout.fillWidth: true; wrapMode: Text.WordWrap }
            UiText {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                px: 13
                color: Theme.muted
                text: qsTr("Seule la liste est supprimée : aucune ISO n'est effacée des clés. Exporte-le d'abord si tu veux le garder.")
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 8
                AppButton { kind: "ghost"; text: qsTr("Annuler"); onClicked: deleteDialog.close() }
                AppButton {
                    kind: "danger"
                    text: qsTr("Supprimer")
                    onClicked: { profiles.remove(profiles.currentId); deleteDialog.close() }
                }
            }
        }
    }

    // "Ajouter une ISO au profil"
    ModalPopup {
        id: picker
        width: Math.min(520, page.width - 48)
        height: Math.min(560, page.height - 48)
        onOpened: { profiles.pickerQuery = ""; search.forceActiveFocus() }
        contentItem: ColumnLayout {
            spacing: 12
            Accessible.role: Accessible.Dialog
            Accessible.name: qsTr("Ajouter une ISO au profil")
            RowLayout {
                Layout.fillWidth: true
                UiText { Layout.fillWidth: true; text: qsTr("Ajouter une ISO au profil"); px: 16; font.weight: Font.Bold }
                IconButton { size: 32; iconName: "close"; label: qsTr("Fermer"); onClicked: picker.close() }
            }
            TextField {
                id: search
                Layout.fillWidth: true
                implicitHeight: 40
                leftPadding: 36
                placeholderText: qsTr("Rechercher un système (nom, usage…)")
                placeholderTextColor: Theme.faint
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fs(14)
                Accessible.name: qsTr("Rechercher un système")
                onTextChanged: profiles.pickerQuery = text
                Icon { x: 12; anchors.verticalCenter: parent.verticalCenter; name: "search"; size: 16; color: Theme.muted }
                background: Rectangle {
                    radius: Theme.radiusButton
                    color: Theme.surface
                    border.width: search.activeFocus ? 2 : 1
                    border.color: search.activeFocus ? Theme.focus : Theme.border
                }
            }
            ListView {
                id: pickList
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 2
                model: profiles.picker
                ScrollBar.vertical: ScrollBar {}
                Accessible.role: Accessible.List
                delegate: AbstractButton {
                    id: pick
                    required property var modelData
                    width: pickList.width - 8
                    implicitHeight: 48
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    enabled: !modelData.inProfile
                    Accessible.name: modelData.name + (modelData.inProfile ? ", " + qsTr("déjà dans le profil") : "")
                    onClicked: profiles.addItems([modelData.distroId])
                    background: Rectangle {
                        radius: 10
                        color: pick.hovered && pick.enabled ? Theme.hover : "transparent"
                        border.width: pick.visualFocus ? 2 : 0
                        border.color: Theme.focus
                    }
                    contentItem: RowLayout {
                        spacing: 12
                        DistroLogo { Layout.leftMargin: 8; logo: pick.modelData.logo; tint: pick.modelData.color || Theme.faint; size: 28 }
                        UiText { Layout.fillWidth: true; text: pick.modelData.name; px: 14; elide: Text.ElideRight; color: pick.enabled ? Theme.text : Theme.muted }
                        UiText {
                            Layout.rightMargin: 8
                            px: 12
                            text: pick.modelData.inProfile ? qsTr("Dans le profil") : qsTr("Ajouter")
                            color: pick.modelData.inProfile ? Theme.ok : Theme.accent
                            font.weight: Font.DemiBold
                        }
                    }
                }
            }
        }
    }
}
