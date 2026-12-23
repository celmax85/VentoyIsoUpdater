import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

// V2-MaCle: summary of the current drive, space gauge, ISO list and the
// detail panel. Everything comes from `drives` and `session`.
Item {
    id: page
    signal addIsos()
    signal createDrive()
    signal deleteRequested(int index)
    signal openDownloads()
    signal versionsRequested(string distroId, string path)

    readonly property var s: session.summary
    readonly property var drive: drives.current
    readonly property bool wide: width >= 940

    function subtitle() {
        if (!drives.hasDrive) return ""
        var parts = [Fmt.driveName(drive)]
        if (s.state === "scanning") parts.push(qsTr("lecture du contenu…"))
        else if (s.state === "checking") parts.push(qsTr("vérification en cours"))
        else if (s.checkedAt > 0) parts.push(qsTr("vérifiée %1").arg(Fmt.relative(s.checkedAt)))
        if (s.state !== "scanning") parts.push(s.isoCount === 1 ? qsTr("1 ISO") : qsTr("%1 ISO").arg(s.isoCount))
        return parts.join(" · ")
    }

    // --- no drive ------------------------------------------------------------------
    ColumnLayout {
        anchors.centerIn: parent
        width: Math.min(parent.width - 64, 420)
        visible: !drives.hasDrive
        spacing: 14
        Rectangle {
            Layout.alignment: Qt.AlignHCenter
            width: 56; height: 56; radius: 16
            color: Theme.accentsoft
            Icon { anchors.centerIn: parent; name: "usb"; size: 26; color: Theme.accent }
        }
        UiText {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            text: qsTr("Branche une clé Ventoy")
            px: 18
            font.weight: Font.Bold
        }
        UiText {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            color: Theme.muted
            text: qsTr("Elle apparaîtra ici toute seule : on vérifiera ce qu'il y a dessus et ce qui peut être mis à jour.")
        }
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: 10
            Spinner { visible: drives.scanning; size: 14 }
            UiText {
                text: drives.scanning ? qsTr("Recherche des clés…") : qsTr("En attente d'une clé…")
                px: 13
                color: Theme.accent
                font.weight: Font.DemiBold
            }
        }
        AppButton {
            Layout.alignment: Qt.AlignHCenter
            text: qsTr("Créer une clé Ventoy")
            iconName: "plusCircle"
            onClicked: page.createDrive()
        }
    }

    // --- drive -------------------------------------------------------------------------
    Flickable {
        id: flick
        anchors.fill: parent
        visible: drives.hasDrive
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

            PageHeader {
                title: qsTr("Ma clé")
                subtitle: page.subtitle()
                AppButton { text: qsTr("Ajouter des ISO"); iconName: "plus"; onClicked: page.addIsos() }
                AppButton {
                    text: qsTr("Vérifier")
                    iconName: "refresh"
                    kind: "ghost"
                    enabled: !session.busy
                    accessibleName: qsTr("Vérifier les mises à jour (Ctrl R)")
                    onClicked: session.check()
                }
            }

            SummaryBanner { Layout.fillWidth: true }

            // the drive was organized by another version of the app
            Rectangle {
                id: layoutBanner
                readonly property var offer: session.layoutOffer
                visible: (offer.count || 0) + (offer.folders || 0) > 0
                Layout.fillWidth: true
                implicitHeight: layoutRow.implicitHeight + 28
                radius: 16
                color: Theme.accentsoft
                border.color: Theme.accentline
                Accessible.role: Accessible.StatusBar
                Accessible.name: layoutTitle.text + ". " + layoutText.text
                RowLayout {
                    id: layoutRow
                    anchors.fill: parent
                    anchors.margins: 14
                    anchors.leftMargin: 20
                    anchors.rightMargin: 16
                    spacing: 14
                    Icon { name: "folder"; size: 20; color: Theme.accent }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        UiText {
                            id: layoutTitle
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            font.weight: Font.Bold
                            text: layoutBanner.offer.namesOnly
                                  ? qsTr("Des ISO peuvent prendre un nom plus lisible")
                                  : layoutBanner.offer.keyVersion
                                  ? qsTr("Clé préparée avec la version %1 de l'appli").arg(layoutBanner.offer.keyVersion)
                                  : qsTr("Clé pas encore rangée par l'appli")
                        }
                        UiText {
                            id: layoutText
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            px: 13
                            color: Theme.muted
                            text: {
                                var o = layoutBanner.offer, parts = []
                                if (o.namesOnly)
                                    return o.count === 1 ? o.moves[0].from.split("/").pop() + " → " + o.moves[0].to.split("/").pop()
                                                         : qsTr("%1 fichiers à renommer").arg(o.count || 0)
                                if (o.count === 1) parts.push(qsTr("1 fichier n'est pas rangé comme le fait la version %1.").arg(o.appVersion || ""))
                                else if (o.count > 1) parts.push(qsTr("%1 fichiers ne sont pas rangés comme le fait la version %2.").arg(o.count).arg(o.appVersion || ""))
                                if (o.folders === 1) parts.push(qsTr("1 dossier inutile peut être supprimé."))
                                else if (o.folders > 1) parts.push(qsTr("%1 dossiers inutiles peuvent être supprimés.").arg(o.folders))
                                parts.push(qsTr("Mets la clé à jour pour l'homogénéiser."))
                                return parts.join(" ")
                            }
                        }
                    }
                    AppButton { kind: "ghost"; text: qsTr("Plus tard"); onClicked: session.dismissLayout() }
                    AppButton {
                        kind: "primary"
                        text: layoutBanner.offer.namesOnly ? qsTr("Renommer…") : qsTr("Mettre à jour la clé")
                        onClicked: layoutDialog.open()
                    }
                }
            }

            SpaceGauge {
                Layout.fillWidth: true
                visible: page.s.totalBytes > 0
                model: session.model
                selectedIndex: session.selectedIndex
                totalBytes: page.s.totalBytes
                freeBytes: page.s.freeBytes
                isoBytes: page.s.isoBytes
                onPicked: (i) => session.select(i)
            }

            GridLayout {
                Layout.fillWidth: true
                visible: page.s.isoCount > 0
                columns: page.wide ? 2 : 1
                columnSpacing: 20
                rowSpacing: 20

                // ISO list
                Card {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: page.wide ? 3 : 1
                    padding: 6
                    radius: 16
                    implicitHeight: isoCol.implicitHeight + 12
                    Accessible.role: Accessible.List
                    Accessible.name: qsTr("ISO sur la clé")

                    Column {
                        id: isoCol
                        width: parent.width
                        spacing: 2
                        Repeater {
                            model: session.model
                            delegate: IsoRow { width: isoCol.width }
                        }
                    }
                }

                IsoDetail {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: page.wide ? 2 : 1
                    Layout.maximumWidth: page.wide ? 420 : 100000
                    Layout.minimumWidth: page.wide ? 340 : 0
                    radius: 16
                    checkedAt: page.s.checkedAt
                    onDeleteRequested: (i) => page.deleteRequested(i)
                    onVersionsRequested: (id, path) => page.versionsRequested(id, path)
                }
            }
        }
    }

    // --- pieces ------------------------------------------------------------------------
    component IsoRow: AbstractButton {
        id: row
        required property int index
        required property string name
        required property string filename
        required property string logo
        required property string color
        required property real sizeBytes
        required property string localVersion
        required property string latestVersion
        required property string status
        required property string downloadState
        required property real downloadProgress
        required property string integrity
        required property string integrityBasis
        readonly property bool current: index === session.selectedIndex

        implicitHeight: 56
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.role: Accessible.ListItem
        Accessible.name: name + ", " + verLine.text + ", " + pill.Accessible.name
                         + (integrity === "ok" ? ", " + qsTr("fichier intact")
                            : integrity === "bad" ? ", " + qsTr("fichier abîmé") : "")
        Accessible.selected: current
        onClicked: session.select(index)
        Keys.onDownPressed: session.select(index + 1)
        Keys.onUpPressed: session.select(Math.max(0, index - 1))

        background: Rectangle {
            radius: 12
            color: row.current ? Theme.accentsoft : (row.hovered ? Theme.hover : "transparent")
            border.width: row.visualFocus ? 2 : 1
            border.color: row.visualFocus ? Theme.focus : (row.current ? Theme.accentline : "transparent")
            Behavior on color { ColorAnimation { duration: Theme.fast } }
        }
        contentItem: RowLayout {
            spacing: 12
            Rectangle { Layout.leftMargin: 12; width: 4; height: 28; radius: 2; color: row.color }
            DistroLogo { logo: row.logo; tint: row.color; size: 32 }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                UiText { Layout.fillWidth: true; text: row.name; font.weight: Font.DemiBold }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    UiText {
                        id: verLine
                        Layout.fillWidth: true
                        px: 12
                        color: Theme.muted
                        elide: Text.ElideRight
                        text: {
                            var v = row.status === "outdated" && row.latestVersion
                                    ? row.localVersion + " → " + row.latestVersion
                                    : (row.localVersion || "")
                            return (v ? v + " · " : "") + Fmt.size(row.sizeBytes)
                        }
                    }
                    // integrity, checked by itself in the background
                    Spinner { visible: row.integrity === "checking"; size: 10 }
                    Icon {
                        visible: row.integrity === "ok" || row.integrity === "bad"
                        name: row.integrity === "bad" ? "warning" : row.integrityBasis === "copy" ? "check" : "shield"
                        size: 13
                        color: row.integrity === "ok" ? Theme.ok : Theme.danger
                    }
                    UiText {
                        visible: row.integrity === "bad"
                        px: 12
                        color: Theme.danger
                        font.weight: Font.DemiBold
                        text: qsTr("abîmée")
                    }
                }
            }
            StatusPill { id: pill; status: row.status; Layout.rightMargin: 12; visible: !row.downloadState }
            ColumnLayout {
                visible: row.downloadState !== ""
                Layout.rightMargin: 12
                Layout.preferredWidth: 110
                spacing: 4
                UiText {
                    Layout.alignment: Qt.AlignRight
                    px: 12
                    font.weight: Font.DemiBold
                    color: row.downloadState === "failed" ? Theme.danger
                         : row.downloadState === "waiting" ? Theme.warn : Theme.accent
                    text: row.downloadState === "queued" ? qsTr("En attente")
                        : row.downloadState === "paused" ? qsTr("En pause")
                        : row.downloadState === "waiting" ? qsTr("Reprise…")
                        : row.downloadState === "failed" ? qsTr("Échec")
                        : qsTr("%1 %").arg(Math.round(row.downloadProgress * 100))
                }
                StripedBar {
                    Layout.fillWidth: true
                    value: row.downloadProgress
                    running: row.downloadState === "running"
                    barHeight: 5
                }
            }
        }
    }

    component SummaryBanner: Rectangle {
        id: banner
        readonly property var s: page.s
        readonly property int checkable: s.isoCount - s.unknown
        readonly property string kind: s.state === "scanning" || s.state === "checking" ? "busy"
                                      : s.isoCount === 0 ? "empty"
                                      : s.downloading > 0 ? "downloading"
                                      : s.outdated > 0 ? "updates"
                                      : s.corrupt > 0 ? "corrupt"
                                      : s.errors > 0 && s.errors >= s.isoCount - s.unknown - s.manual ? "offline"
                                      : "uptodate"
        readonly property color fg: kind === "corrupt" ? Theme.danger : kind === "downloading" ? Theme.accent
                                  : kind === "updates" ? Theme.warn : kind === "uptodate" ? Theme.ok
                                  : kind === "offline" ? Theme.danger : Theme.accent

        implicitHeight: bannerRow.implicitHeight + 36
        radius: 16
        color: kind === "corrupt" ? Theme.dangersoft : kind === "updates" ? Theme.warnsoft : kind === "uptodate" ? Theme.oksoft
             : kind === "offline" ? Theme.dangersoft : kind === "empty" ? Theme.surface : Theme.accentsoft
        border.color: kind === "corrupt" ? Theme.dangerline : kind === "updates" ? Theme.warnline : kind === "uptodate" ? Theme.okline
                    : kind === "offline" ? Theme.dangerline : kind === "empty" ? Theme.border : Theme.accentline
        Accessible.role: Accessible.StatusBar
        Accessible.name: title.text + ". " + detail.text
        Behavior on color { ColorAnimation { duration: Theme.normal } }

        function titleText() {
            switch (kind) {
            case "busy": return s.state === "scanning" ? qsTr("On regarde ce qu'il y a sur ta clé…") : qsTr("On vérifie tes ISO…")
            case "empty": return qsTr("Ta clé est vide")
            case "downloading": return qsTr("Mise à jour en cours")
            case "updates": return s.outdated * 2 <= checkable ? qsTr("Ta clé est presque à jour") : qsTr("Ta clé a besoin d'une mise à jour")
            case "offline": return qsTr("Impossible de vérifier les versions")
            case "corrupt": return s.corrupt === 1 ? qsTr("Une ISO est abîmée") : qsTr("%1 ISO sont abîmées").arg(s.corrupt)
            }
            return qsTr("Tout est à jour")
        }
        function detailText() {
            switch (kind) {
            case "busy":
                return s.state === "scanning" ? qsTr("Ça ne prend que quelques secondes.")
                     : s.pending === 1 ? qsTr("Plus qu'une à vérifier.") : qsTr("Encore %1 à vérifier.").arg(s.pending)
            case "empty": return qsTr("Ajoute des systèmes : on les gardera à jour pour toi.")
            case "downloading":
                var n = s.downloading === 1 ? qsTr("1 nouvelle version se télécharge.")
                                            : qsTr("%1 nouvelles versions se téléchargent.").arg(s.downloading)
                return n + " " + qsTr("Tu peux continuer à utiliser l'appli, ou même la réduire.")
            case "offline": return qsTr("Vérifie ta connexion internet, puis réessaie.")
            case "corrupt": return qsTr("Son contenu ne correspond pas à l'empreinte publiée : elle risque de ne pas démarrer. Supprime-la et télécharge-la à nouveau.")
            case "updates":
                var size = (s.updateBytesApprox ? qsTr("environ %1") : "%1").arg(Fmt.size(s.updateBytes))
                var first = s.outdated === 1 ? qsTr("1 nouvelle version disponible (%1).").arg(size)
                                             : qsTr("%1 nouvelles versions disponibles (%2).").arg(s.outdated).arg(size)
                return first + " " + (s.enoughSpace ? qsTr("Il te reste assez de place.")
                                                   : qsTr("Il manque %1 de place : on te proposera quoi libérer.")
                                                     .arg(Fmt.size(s.updateBytes - s.freeBytes)))
            }
            var parts = [s.upToDate === 1 ? qsTr("1 ISO est à sa dernière version.")
                                          : qsTr("Les %1 ISO reconnues sont à leur dernière version.").arg(s.upToDate)]
            if (s.manual > 0) parts.push(s.manual === 1 ? qsTr("1 est à vérifier toi-même.") : qsTr("%1 sont à vérifier toi-même.").arg(s.manual))
            if (s.errors > 0) parts.push(s.errors === 1 ? qsTr("1 n'a pas pu être vérifiée.") : qsTr("%1 n'ont pas pu être vérifiées.").arg(s.errors))
            if (s.intact > 0) parts.push(s.intact === 1 ? qsTr("1 fichier vérifié intact.") : qsTr("%1 fichiers vérifiés intacts.").arg(s.intact))
            if (s.verifying > 0) parts.push(s.verifying === 1 ? qsTr("Vérification de l'intégrité d'1 fichier en cours.")
                                                               : qsTr("Vérification de l'intégrité de %1 fichiers en cours.").arg(s.verifying))
            if (s.superseded > 0) parts.push((s.superseded === 1 ? qsTr("1 ancienne version peut être supprimée (%1).")
                                                                 : qsTr("%1 anciennes versions peuvent être supprimées (%2).").arg(s.superseded))
                                             .arg(Fmt.size(s.supersededBytes)))
            return parts.join(" ")
        }

        RowLayout {
            id: bannerRow
            anchors.fill: parent
            anchors.margins: 18
            anchors.leftMargin: 20
            anchors.rightMargin: 20
            spacing: 16
            Rectangle {
                width: 44; height: 44; radius: 12
                color: banner.kind === "empty" ? Theme.surface2 : Theme.surface
                Spinner { anchors.centerIn: parent; visible: banner.kind === "busy"; size: 20; color: banner.fg }
                Icon {
                    anchors.centerIn: parent
                    visible: banner.kind !== "busy"
                    size: 22
                    color: banner.kind === "empty" ? Theme.muted : banner.fg
                    name: banner.kind === "downloading" ? "download"
                        : banner.kind === "updates" ? "spark" : banner.kind === "uptodate" ? "check"
                        : banner.kind === "offline" || banner.kind === "corrupt" ? "warning" : "usb"
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3
                UiText { id: title; Layout.fillWidth: true; text: banner.titleText(); px: 16; font.weight: Font.Bold; wrapMode: Text.WordWrap }
                UiText { id: detail; Layout.fillWidth: true; text: banner.detailText(); color: Theme.muted; wrapMode: Text.WordWrap }
            }
            AppButton {
                visible: banner.kind === "updates"
                kind: "primary"
                large: true
                iconName: "download"
                text: s.updatable === 1 && s.outdated === 1 ? qsTr("Mettre à jour") : qsTr("Tout mettre à jour")
                enabled: s.updatable > 0
                onClicked: session.updateAll()
            }
            AppButton {
                visible: banner.kind === "downloading"
                iconName: "download"
                text: qsTr("Voir les téléchargements")
                onClicked: page.openDownloads()
            }
            AppButton {
                visible: banner.kind === "offline"
                iconName: "refresh"
                text: qsTr("Réessayer")
                onClicked: session.check()
            }
            AppButton {
                visible: banner.kind === "empty"
                kind: "primary"
                iconName: "plus"
                text: qsTr("Ajouter des ISO")
                onClicked: page.addIsos()
            }
        }
    }

    LayoutDialog { id: layoutDialog; parent: Overlay.overlay }
}
