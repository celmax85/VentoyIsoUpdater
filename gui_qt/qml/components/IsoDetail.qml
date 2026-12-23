import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Detail panel of the selected ISO (V2-MaCle), bound to session.selected.
// Read-only in step 2: actions that write on the drive are shown but wait
// for step 3 (downloads).
Card {
    id: root
    property var iso: session.selected
    signal deleteRequested(int index)
    signal versionsRequested(string distroId, string path)
    readonly property string dlState: has ? (iso.downloadState || "") : ""
    readonly property bool downloading: dlState !== ""
    property real checkedAt: 0
    readonly property bool has: iso && iso.path !== undefined
    readonly property string algo: has && iso.checksumType ? iso.checksumType.toUpperCase().replace("SHA", "SHA-") : ""
    property bool moreOpen: false

    padding: 20
    implicitHeight: col.implicitHeight + 2 * padding
    Accessible.role: Accessible.Pane
    Accessible.name: qsTr("Détails de l'ISO")

    function description() {
        if (!has) return ""
        if (!iso.distroId) return qsTr("Ce fichier n'est pas dans notre liste de distributions : on ne peut pas suivre ses versions.")
        var d = {
            "linux": qsTr("Un système Linux, à essayer sans installer ou à installer."),
            "windows": qsTr("L'installateur officiel de Windows."),
            "tools": qsTr("Un outil pour dépanner, sauvegarder ou réparer un PC."),
            "server": qsTr("Un système pour monter un serveur."),
            "security": qsTr("Un système pour la sécurité informatique et les tests d'intrusion."),
            "gaming": qsTr("Un système pensé pour jouer."),
            "bsd": qsTr("Un système de la famille BSD.")
        }
        return d[iso.category] || ""
    }

    ColumnLayout {
        id: col
        width: parent.width
        spacing: 16
        visible: root.has

        // --- header ---------------------------------------------------------
        RowLayout {
            Layout.fillWidth: true
            spacing: 14
            DistroLogo { size: 48; logo: root.has ? root.iso.logo : ""; tint: root.has ? root.iso.color : Theme.faint; Layout.alignment: Qt.AlignTop }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                UiText {
                    Layout.fillWidth: true
                    text: root.has ? root.iso.name : ""
                    px: 18
                    font.weight: Font.Bold
                    wrapMode: Text.WordWrap
                    Accessible.role: Accessible.Heading
                    Accessible.name: text
                    Accessible.ignored: false
                }
                UiText {
                    Layout.fillWidth: true
                    text: root.description()
                    px: 13
                    color: Theme.muted
                    wrapMode: Text.WordWrap
                    lineHeight: 1.25
                }
            }
        }

        // --- status box --------------------------------------------------------
        Rectangle {  // update available
            visible: root.has && root.iso.status === "outdated"
            Layout.fillWidth: true
            implicitHeight: upd.implicitHeight + 28
            radius: 12
            color: Theme.warnsoft
            border.color: Theme.warnline
            ColumnLayout {
                id: upd
                anchors.fill: parent
                anchors.margins: 14
                spacing: 12
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    UiText {
                        text: root.has && root.iso.localVersion !== "" ? qsTr("Version %1").arg(root.iso.localVersion)
                                                                       : qsTr("Ancienne version")
                        font.weight: Font.DemiBold
                    }
                    UiText { text: "→"; color: Theme.muted }
                    UiText { text: qsTr("%1 disponible").arg(root.has ? root.iso.latestVersion : ""); font.weight: Font.Bold; color: Theme.warn }
                }
                AppButton {
                    Layout.fillWidth: true
                    implicitHeight: 42
                    kind: "primary"
                    iconName: "download"
                    visible: !root.downloading
                    enabled: root.has && root.iso.canUpdate
                    text: root.has && root.iso.latestSizeBytes > 0
                          ? qsTr("Mettre à jour (%1)").arg(Fmt.size(root.iso.latestSizeBytes))
                          : qsTr("Mettre à jour")
                    onClicked: session.updateIso(session.selectedIndex)
                }
                // no direct link (Windows 10/11): the publisher's page
                AppButton {
                    Layout.fillWidth: true
                    implicitHeight: 42
                    iconName: "external"
                    visible: !root.downloading && root.has && !root.iso.canUpdate && root.iso.manualVerifyUrl !== ""
                    text: qsTr("Télécharger sur le site officiel")
                    onClicked: session.openHomepage(session.selectedIndex)
                }
                // download in progress for this ISO
                ColumnLayout {
                    Layout.fillWidth: true
                    visible: root.downloading
                    spacing: 8
                    RowLayout {
                        Layout.fillWidth: true
                        UiText {
                            Layout.fillWidth: true
                            font.weight: Font.DemiBold
                            text: {
                                switch (root.dlState) {
                                case "queued": return qsTr("En attente de téléchargement")
                                case "paused": return qsTr("Téléchargement en pause · %1 %").arg(Math.round(root.iso.downloadProgress * 100))
                                case "waiting": return qsTr("Connexion perdue, reprise automatique…")
                                case "failed": return qsTr("Le téléchargement a échoué")
                                }
                                return qsTr("Téléchargement… %1 %").arg(Math.round(root.iso.downloadProgress * 100))
                            }
                        }
                        IconButton {
                            size: 30
                            visible: root.dlState !== "failed"
                            iconName: root.dlState === "paused" ? "play" : "pause"
                            label: root.dlState === "paused" ? qsTr("Reprendre") : qsTr("Mettre en pause")
                            onClicked: root.dlState === "paused" ? downloads.resume(root.iso.downloadId)
                                                                 : downloads.pause(root.iso.downloadId)
                        }
                        IconButton {
                            size: 30
                            iconName: "close"
                            label: qsTr("Annuler le téléchargement")
                            onClicked: downloads.cancel(root.iso.downloadId)
                        }
                    }
                    StripedBar {
                        Layout.fillWidth: true
                        value: root.has ? root.iso.downloadProgress : 0
                        running: root.dlState === "running"
                    }
                }
                UiText {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    px: 12
                    color: Theme.muted
                    lineHeight: 1.25
                    text: qsTr("Une fois terminé, on te proposera de supprimer l'ancienne version pour libérer %1.")
                          .arg(root.has ? Fmt.size(root.iso.sizeBytes) : "")
                }
            }
        }
        StatusBox {  // up to date
            visible: root.has && root.iso.status === "ok"
            tone: "ok"
            iconName: "check"
            text: qsTr("À jour, version %1").arg(root.has ? root.iso.localVersion : "")
        }
        Rectangle {  // an older copy: the latest version is already on the drive
            visible: root.has && root.iso.status === "superseded"
            Layout.fillWidth: true
            implicitHeight: sup.implicitHeight + 28
            radius: 12
            color: Theme.surface2
            border.color: Theme.border
            ColumnLayout {
                id: sup
                anchors.fill: parent
                anchors.margins: 14
                spacing: 10
                UiText {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: qsTr("La version %1 est déjà sur ta clé : celle-ci (%2) ne sert plus.")
                          .arg(root.has ? root.iso.latestVersion : "").arg(root.has ? root.iso.localVersion : "")
                }
                AppButton {
                    kind: "dangerOutline"
                    iconName: "trash"
                    text: qsTr("Supprimer cette ancienne version (%1)").arg(root.has ? Fmt.size(root.iso.sizeBytes) : "")
                    onClicked: root.deleteRequested(session.selectedIndex)
                }
            }
        }
        Rectangle {  // manual check
            visible: root.has && root.iso.status === "manual"
            Layout.fillWidth: true
            implicitHeight: man.implicitHeight + 28
            radius: 12
            color: Theme.surface2
            border.color: Theme.border
            ColumnLayout {
                id: man
                anchors.fill: parent
                anchors.margins: 14
                spacing: 10
                UiText {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    px: 13
                    color: Theme.muted
                    lineHeight: 1.25
                    text: qsTr("Cet éditeur ne permet pas de vérifier la version automatiquement. Tu peux comparer sur son site.")
                }
                AppButton {
                    Layout.fillWidth: true
                    iconName: "external"
                    text: qsTr("Ouvrir le site officiel")
                    visible: root.has && root.iso.homepage !== ""
                    onClicked: session.openHomepage(session.selectedIndex)
                }
            }
        }
        StatusBox {
            visible: root.has && root.iso.status === "unknown"
            tone: "neutral"
            iconName: "help"
            text: root.has && root.iso.distroId
                  ? qsTr("On n'a pas pu lire la version dans le nom du fichier.")
                  : qsTr("Fichier non reconnu : il reste utilisable au démarrage.")
        }
        Rectangle {  // check failed
            visible: root.has && root.iso.status === "error"
            Layout.fillWidth: true
            implicitHeight: err.implicitHeight + 28
            radius: 12
            color: Theme.dangersoft
            border.color: Theme.dangerline
            ColumnLayout {
                id: err
                anchors.fill: parent
                anchors.margins: 14
                spacing: 10
                UiText {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    color: Theme.danger
                    font.weight: Font.DemiBold
                    text: qsTr("La vérification a échoué")
                }
                UiText {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    px: 12
                    color: Theme.muted
                    text: root.has ? root.iso.errorMsg : ""
                    visible: text !== ""
                }
                AppButton { iconName: "refresh"; text: qsTr("Réessayer"); onClicked: session.check() }
            }
        }
        StatusBox {
            visible: root.has && root.iso.status === "checking"
            tone: "accent"
            busy: true
            text: qsTr("Vérification de la version…")
        }

        // --- facts --------------------------------------------------------------
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: 16
            rowSpacing: 10

            UiText { text: qsTr("Ajoutée le"); px: 13; color: Theme.muted }
            UiText { Layout.fillWidth: true; px: 13; text: root.has ? Fmt.date(root.iso.addedAt) : "" }

            UiText { text: qsTr("Vérifiée"); px: 13; color: Theme.muted }
            UiText {
                Layout.fillWidth: true
                px: 13
                text: !root.has ? "" : root.iso.status === "checking" ? qsTr("En cours…")
                    : root.checkedAt > 0 ? Fmt.capitalize(Fmt.when(root.checkedAt)) : "—"
            }

            UiText { text: qsTr("Intégrité"); px: 13; color: Theme.muted }
            Integrity { Layout.fillWidth: true }

            UiText { text: qsTr("Dossier"); px: 13; color: Theme.muted }
            UiText {
                Layout.fillWidth: true
                mono: true
                px: 12
                elide: Text.ElideMiddle
                text: root.has ? (root.iso.folder === "/" ? "/" : root.iso.folder + "/") : ""
            }
        }

        // --- more options ---------------------------------------------------------
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
        AbstractButton {
            id: more
            Layout.fillWidth: true
            implicitHeight: 28
            hoverEnabled: true
            focusPolicy: Qt.StrongFocus
            Accessible.role: Accessible.Button
            Accessible.name: qsTr("Plus d'options")
            Accessible.checked: root.moreOpen
            onClicked: root.moreOpen = !root.moreOpen
            background: Rectangle { radius: 6; color: "transparent"; border.width: more.visualFocus ? 2 : 0; border.color: Theme.focus }
            contentItem: RowLayout {
                UiText { Layout.fillWidth: true; text: qsTr("Plus d'options"); font.weight: Font.DemiBold }
                Icon {
                    name: "chevronDown"; size: 16; color: Theme.muted
                    rotation: root.moreOpen ? 180 : 0
                    Behavior on rotation { NumberAnimation { duration: Theme.fast } }
                }
            }
        }
        ColumnLayout {
            visible: root.moreOpen
            Layout.fillWidth: true
            spacing: 8
            UiText {
                Layout.fillWidth: true
                mono: true
                px: 12
                color: Theme.muted
                wrapMode: Text.WrapAnywhere
                elide: Text.ElideNone
                text: root.has ? root.iso.filename : ""
            }
            AppButton {
                implicitHeight: 32
                iconName: "list"
                text: qsTr("Choisir une autre version")
                enabled: root.has && root.iso.distroId !== "" && root.iso.status !== "manual"
                onClicked: root.versionsRequested(root.iso.distroId, root.iso.path)
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: 8
            AppButton {
                implicitHeight: 32
                iconName: "folder"
                text: qsTr("Ouvrir le dossier")
                onClicked: session.openFolder(session.selectedIndex)
            }
            AppButton {
                implicitHeight: 32
                kind: "dangerOutline"
                iconName: "trash"
                text: qsTr("Supprimer de la clé")
                enabled: root.has && !root.downloading
                onClicked: root.deleteRequested(session.selectedIndex)
            }
        }
    }

    UiText {
        visible: !root.has
        anchors.centerIn: parent
        text: qsTr("Choisis une ISO pour voir ses détails.")
        color: Theme.muted
    }

    // --- pieces ---------------------------------------------------------------------
    component StatusBox: Rectangle {
        id: box
        property string tone: "ok"
        property string iconName: ""
        property string text: ""
        property bool busy: false
        readonly property color fg: tone === "ok" ? Theme.ok : tone === "accent" ? Theme.accent : Theme.muted
        Layout.fillWidth: true
        implicitHeight: Math.max(44, boxText.implicitHeight + 24)
        radius: 12
        color: tone === "ok" ? Theme.oksoft : tone === "accent" ? Theme.accentsoft : Theme.surface2
        border.color: tone === "ok" ? Theme.okline : tone === "accent" ? Theme.accentline : Theme.border
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 14
            anchors.rightMargin: 14
            spacing: 10
            Spinner { visible: box.busy; size: 16; color: box.fg }
            Icon { visible: !box.busy && box.iconName !== ""; name: box.iconName; color: box.fg }
            UiText {
                id: boxText
                Layout.fillWidth: true
                text: box.text
                color: box.fg
                font.weight: Font.DemiBold
                wrapMode: Text.WordWrap
            }
        }
    }

    component Integrity: RowLayout {
        id: integ
        readonly property string state: root.has ? root.iso.integrity : "unknown"
        // Windows: one hash per language of the current release, not one for this file
        readonly property bool release: root.has && root.iso.checksum === "" && (root.iso.checksumAlts || []).length > 0
        // no published hash: compared with what the app received when downloading it
        readonly property bool copy: root.has && root.iso.integrityBasis === "copy"
        spacing: 4
        // verified
        Icon { visible: integ.state === "ok"; name: "check"; size: 14; color: Theme.ok }
        UiText {
            visible: integ.state === "ok"
            px: 13; color: Theme.ok; font.weight: Font.DemiBold
            text: integ.copy ? qsTr("Copie intacte (%1)").arg("SHA-256") : qsTr("Fichier intact (%1)").arg(root.algo)
        }
        Icon { visible: integ.state === "bad"; name: "warning"; size: 14; color: Theme.danger }
        UiText {
            visible: integ.state === "bad"
            px: 13; color: Theme.danger; font.weight: Font.DemiBold
            text: integ.copy ? qsTr("La copie sur la clé diffère du fichier téléchargé (%1)").arg("SHA-256")
                : integ.release ? qsTr("Ne correspond à aucune ISO publiée pour la version actuelle (%1)").arg(root.algo)
                                : qsTr("Fichier abîmé ou modifié (%1)").arg(root.algo)
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }
        // in progress
        Spinner { visible: integ.state === "checking"; size: 13 }
        UiText {
            visible: integ.state === "checking"
            px: 13; color: Theme.accent
            text: qsTr("Calcul de l'empreinte… %1 %").arg(Math.round((root.has ? root.iso.integrityProgress : 0) * 100))
        }
        UiText {
            visible: integ.state === "error"
            px: 13; color: Theme.danger
            text: qsTr("Lecture du fichier impossible")
        }
        // will be verified by itself (queued behind the others)
        UiText {
            visible: integ.state === "unknown" && root.has && root.iso.canVerify === true
            px: 13
            color: Theme.muted
            text: qsTr("Vérification automatique en attente…")
        }
        AbstractButton {
            id: verify
            visible: integ.state === "unknown" && root.has && root.iso.canVerify === true
            hoverEnabled: true
            focusPolicy: Qt.StrongFocus
            Accessible.role: Accessible.Button
            Accessible.name: text
            text: qsTr("Maintenant")
            onClicked: session.verifyIntegrity(session.selectedIndex)
            background: null
            contentItem: UiText {
                text: verify.text
                px: 13
                color: Theme.accent
                font.weight: Font.DemiBold
                font.underline: verify.hovered || verify.visualFocus
            }
        }
        UiText {
            visible: integ.state === "unknown" && !(root.has && root.iso.canVerify === true)
            px: 13
            color: Theme.muted
            text: root.has && root.iso.status === "outdated" ? qsTr("Non vérifiable pour cette version")
                                                             : qsTr("Pas d'empreinte publiée")
        }
        IconButton {
            size: 24
            iconSize: 15
            iconName: "help"
            label: integ.copy
                   ? qsTr("L'éditeur ne publie pas d'empreinte pour ce fichier : on compare ce qui est sur la clé avec ce qui a été reçu au téléchargement. Ça détecte une copie abîmée, sans prouver que le fichier est authentique.")
                   : integ.state === "unknown" && root.has && root.iso.status === "outdated"
                   ? qsTr("L'éditeur publie l'empreinte de sa dernière version seulement : on ne peut comparer que si ta clé a cette version.")
                   : integ.release
                   ? qsTr("Microsoft publie l'empreinte de son ISO actuelle dans chaque langue : on cherche celle de ton fichier parmi elles. Une ISO plus ancienne n'y figure pas.")
                   : qsTr("On compare une empreinte du fichier avec celle publiée par l'éditeur : si elles sont identiques, le fichier n'a pas été abîmé ni modifié.")
        }
        Item { Layout.fillWidth: true }
    }
}
