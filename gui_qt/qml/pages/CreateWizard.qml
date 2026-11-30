import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

// V2-CreerCle: 1. La clé → 2. Réglages → 3. Vérification → 4. Installation
// → « Ta clé est prête ». Full window, over the shell. Bound to `creator`.
Rectangle {
    id: root
    color: Theme.bg
    signal openDrive()
    signal openAdd()

    readonly property int step: creator.step
    readonly property var cur: creator.current
    readonly property bool installing: step === 4 && creator.result === ""

    function contentText(r) {
        if (!r || r.files === undefined) return ""
        if (r.files < 0) return qsTr("Contenu inconnu (clé non montée)")
        if (r.files === 0) return qsTr("Vide")
        if (r.files === 1) return qsTr("Contient 1 élément (%1)").arg(Fmt.size(r.usedBytes))
        return qsTr("Contient %1 éléments (%2)").arg(r.files).arg(Fmt.size(r.usedBytes))
    }
    function sizeText(r) { return r ? (Fmt.nominal(r.nominalGb) || Fmt.size(r.sizeBytes || 0)) : "" }
    function displayName(r) { return r && r.name ? r.name : qsTr("Clé USB") }
    function afterLabel() {
        if (creator.after === "profile") {
            var p = creator.profileList.find(function (x) { return x.profileId === creator.profile })
            return p ? qsTr("Remplir avec le profil « %1 »").arg(p.name) : qsTr("Remplir avec un profil")
        }
        return creator.after === "pick" ? qsTr("Choisir des ISO") : qsTr("Rien pour l'instant")
    }

    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: (w) => w.accepted = false }
    Keys.onEscapePressed: if (!root.installing) creator.close()

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // --- header ---------------------------------------------------------------
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 64
            color: Theme.bg
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border }
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 28
                anchors.rightMargin: 28
                spacing: 12
                Logo { size: 32 }
                UiText { Layout.fillWidth: true; text: qsTr("Créer une clé Ventoy"); px: 15; font.weight: Font.Bold }
                AppButton {
                    kind: "secondary"
                    iconName: "close"
                    implicitHeight: 36
                    visible: root.step < 5
                    enabled: !root.installing
                    text: qsTr("Annuler")
                    onClicked: creator.close()
                }
            }
        }

        Flickable {
            id: flick
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentHeight: main.implicitHeight + 64
            boundsBehavior: Flickable.StopAtBounds
            clip: true
            ScrollBar.vertical: ScrollBar {}

            ColumnLayout {
                id: main
                width: Math.min(760, flick.width - 48)
                x: (flick.width - width) / 2
                y: 32
                spacing: 22

                // --- step bar ------------------------------------------------------
                RowLayout {
                    visible: root.step <= 4
                    spacing: 8
                    Accessible.role: Accessible.List
                    Accessible.name: qsTr("Étapes")
                    Repeater {
                        model: [qsTr("La clé"), qsTr("Réglages"), qsTr("Vérification"), qsTr("Installation")]
                        delegate: RowLayout {
                            required property int index
                            required property string modelData
                            readonly property int n: index + 1
                            readonly property bool done: root.step > n
                            readonly property bool on: root.step === n
                            spacing: 8
                            Accessible.role: Accessible.ListItem
                            Accessible.name: modelData + (on ? " — " + qsTr("étape en cours") : done ? " — " + qsTr("terminée") : "")
                            Rectangle {
                                width: 28; height: 28; radius: 14
                                color: parent.done ? Theme.oksoft : parent.on ? Theme.accentbg : Theme.surface2
                                UiText {
                                    anchors.centerIn: parent
                                    visible: !parent.parent.done
                                    text: parent.parent.n
                                    px: 13
                                    font.weight: Font.Bold
                                    color: parent.parent.on ? Theme.onaccent : Theme.muted
                                }
                                Icon { anchors.centerIn: parent; visible: parent.parent.done; name: "check"; size: 14; color: Theme.ok }
                            }
                            UiText {
                                text: parent.modelData
                                font.weight: parent.on ? Font.Bold : Font.Medium
                                color: parent.on || parent.done ? Theme.text : Theme.muted
                            }
                            Rectangle { visible: parent.n < 4; width: 32; height: 2; radius: 1; color: Theme.border }
                        }
                    }
                }

                // --- 1. the drive --------------------------------------------------
                Section {
                    visible: root.step === 1
                    title: qsTr("Quelle clé USB veux-tu utiliser ?")
                    subtitle: qsTr("Branche-la si ce n'est pas déjà fait, elle apparaîtra ici toute seule.")
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        Accessible.role: Accessible.List
                        Accessible.name: qsTr("Clés USB détectées")
                        Repeater {
                            model: creator.usbDrives
                            delegate: Choice {
                                required property var model
                                Layout.fillWidth: true
                                on: creator.device === model.device
                                iconName: "usb"
                                title: root.displayName(model)
                                titleNote: root.sizeText(model)
                                sub: root.contentText(model)
                                mono: model.device
                                badge: model.big ? qsTr("Disque externe") : ""
                                onClicked: creator.pick(model.device)
                            }
                        }
                        RowLayout {
                            visible: creator.usbDrives.count === 0
                            Layout.fillWidth: true
                            Layout.topMargin: 6
                            Layout.bottomMargin: 6
                            spacing: 12
                            Rectangle {
                                width: 40; height: 40; radius: 20
                                color: Theme.accentsoft
                                SequentialAnimation on opacity {
                                    running: Theme.animations && creator.usbDrives.count === 0 && root.visible
                                    loops: Animation.Infinite
                                    NumberAnimation { to: 0.45; duration: 900; easing.type: Easing.InOutQuad }
                                    NumberAnimation { to: 1; duration: 900; easing.type: Easing.InOutQuad }
                                }
                                Icon { anchors.centerIn: parent; name: "usb"; size: 20; color: Theme.accent }
                            }
                            UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.muted; text: qsTr("En attente d'une clé USB…") }
                        }
                    }
                    Notice {
                        visible: root.cur.big === true
                        kind: "warn"
                        text: qsTr("Plus de 256 Go : c'est sans doute un disque externe, pas une clé. Vérifie bien que c'est le bon avant de continuer.")
                    }
                    UiText {
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        px: 13
                        color: Theme.muted
                        text: qsTr("Les clés qui ont déjà Ventoy n'apparaissent pas ici. Pour mettre Ventoy à jour sur une clé existante, passe par Ma clé : tes ISO sont conservées.")
                    }
                }

                // --- 2. settings ----------------------------------------------------
                Section {
                    visible: root.step === 2
                    title: qsTr("Quelques réglages")
                    subtitle: qsTr("Les réglages par défaut conviennent à presque tout le monde.")
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        UiText { text: qsTr("Nom de la clé"); font.weight: Font.DemiBold }
                        TextField {
                            id: nameField
                            Layout.fillWidth: true
                            implicitHeight: 42
                            leftPadding: 12
                            text: creator.label
                            maximumLength: 15
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fs(14)
                            selectionColor: Theme.accentsoft
                            selectedTextColor: Theme.text
                            Accessible.name: qsTr("Nom de la clé")
                            onTextEdited: creator.label = text
                            background: Rectangle {
                                radius: 10
                                color: Theme.surface
                                border.width: nameField.activeFocus ? 2 : 1
                                border.color: nameField.activeFocus ? Theme.focus : Theme.border
                            }
                        }
                        UiText { text: qsTr("C'est ce nom qui s'affichera quand tu brancheras la clé (15 caractères au plus)."); px: 12; color: Theme.muted }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        Accessible.role: Accessible.Grouping
                        Accessible.name: qsTr("Une fois la clé prête")
                        UiText { text: qsTr("Une fois la clé prête"); font.weight: Font.DemiBold }
                        Choice {
                            Layout.fillWidth: true
                            on: creator.after === "none"
                            title: qsTr("Rien pour l'instant")
                            sub: qsTr("Je copierai mes ISO moi-même")
                            onClicked: creator.after = "none"
                        }
                        Repeater {
                            model: creator.profileList
                            delegate: Choice {
                                required property var modelData
                                Layout.fillWidth: true
                                on: creator.after === "profile" && creator.profile === modelData.profileId
                                title: qsTr("Remplir avec le profil « %1 »").arg(modelData.name)
                                sub: qsTr("%1 ISO · %2, téléchargées et copiées automatiquement").arg(modelData.count).arg(Fmt.size(modelData.sizeBytes))
                                onClicked: { creator.profile = modelData.profileId; creator.after = "profile" }
                            }
                        }
                        Choice {
                            Layout.fillWidth: true
                            on: creator.after === "pick"
                            title: qsTr("Choisir des ISO")
                            sub: qsTr("On t'emmène dans « Ajouter des ISO »")
                            onClicked: creator.after = "pick"
                        }
                    }
                    Notice {
                        kind: creator.ventoy.state === "ready" ? "ok" : creator.ventoy.state === "error" ? "danger" : "info"
                        busy: creator.ventoy.state === "checking" || creator.ventoy.state === "downloading"
                        text: creator.ventoy.state === "ready"
                              ? (creator.ventoy.latest ? qsTr("Ventoy %1 (dernière version) est prêt, fichier vérifié (SHA-256).")
                                                       : qsTr("Ventoy %1 est prêt (la dernière version n'a pas pu être vérifiée : hors ligne ?).")).arg(creator.ventoy.version)
                              : creator.ventoy.state === "downloading"
                              ? qsTr("Téléchargement de Ventoy… %1 %").arg(Math.round(creator.ventoy.progress * 100))
                              : creator.ventoy.state === "error"
                              ? qsTr("Impossible de récupérer Ventoy. Vérifie ta connexion.")
                              : qsTr("On prépare Ventoy…")
                        action: creator.ventoy.state === "error" ? qsTr("Réessayer") : ""
                        onActionClicked: creator.retryVentoy()
                    }
                    // advanced options, folded
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 14
                        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
                        AbstractButton {
                            id: advToggle
                            Layout.fillWidth: true
                            checkable: true
                            implicitHeight: 32
                            focusPolicy: Qt.StrongFocus
                            Accessible.name: qsTr("Options avancées")
                            contentItem: RowLayout {
                                UiText { Layout.fillWidth: true; text: qsTr("Options avancées"); font.weight: Font.DemiBold }
                                Icon { name: advToggle.checked ? "chevronDown" : "chevronRight"; size: 16; color: Theme.muted }
                            }
                            background: Rectangle { radius: 8; color: "transparent"; border.width: advToggle.visualFocus ? 2 : 0; border.color: Theme.focus }
                        }
                        ColumnLayout {
                            visible: advToggle.checked
                            Layout.fillWidth: true
                            spacing: 16
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    UiText { text: qsTr("Type de partition"); font.weight: Font.DemiBold }
                                    UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; px: 12; color: Theme.muted
                                             text: qsTr("MBR conseillé : marche sur presque tous les PC, même anciens. GPT pour les clés de plus de 2 To.") }
                                }
                                Segmented {
                                    accessibleName: qsTr("Type de partition")
                                    value: creator.gpt ? "gpt" : "mbr"
                                    options: [{ value: "mbr", label: "MBR" }, { value: "gpt", label: "GPT" }]
                                    onPicked: (v) => creator.gpt = (v === "gpt")
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    UiText { text: qsTr("Compatibilité Secure Boot"); font.weight: Font.DemiBold }
                                    UiText { px: 12; color: Theme.muted; text: qsTr("Activé par défaut") }
                                }
                                Toggle {
                                    checked: creator.secureBoot
                                    accessibleName: qsTr("Compatibilité Secure Boot")
                                    onToggled: creator.secureBoot = checked
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 12
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    UiText { text: qsTr("Espace réservé en fin de clé"); font.weight: Font.DemiBold }
                                    UiText { px: 12; color: Theme.muted; text: qsTr("Pour garder une partition à part (fichiers perso)") }
                                }
                                SpinBox {
                                    id: reserve
                                    from: 0
                                    to: Math.max(0, Math.floor((root.cur.sizeBytes || 0) / 1073741824) - 2)
                                    value: creator.reserveGb
                                    editable: true
                                    Accessible.name: qsTr("Espace réservé en Go")
                                    onValueModified: creator.reserveGb = value
                                }
                                UiText { text: qsTr("Go"); color: Theme.muted }
                            }
                        }
                    }
                }

                // --- 3. check -------------------------------------------------------
                Section {
                    visible: root.step === 3
                    title: qsTr("On vérifie avant d'effacer")
                    subtitle: qsTr("Relis bien : on ne pourra pas revenir en arrière.")
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2
                        columnSpacing: 24
                        rowSpacing: 10
                        UiText { text: qsTr("Clé"); color: Theme.muted }
                        ColumnLayout {
                            spacing: 1
                            UiText { text: root.displayName(root.cur) + " · " + root.sizeText(root.cur); font.weight: Font.DemiBold }
                            UiText { text: root.cur.device || ""; mono: true; px: 12; color: Theme.muted }
                        }
                        UiText { text: qsTr("Nom"); color: Theme.muted }
                        UiText { text: creator.label || "Ventoy"; font.weight: Font.DemiBold }
                        UiText { text: "Ventoy"; color: Theme.muted }
                        UiText {
                            font.weight: Font.DemiBold
                            text: [creator.ventoy.version, creator.gpt ? "GPT" : "MBR",
                                   creator.secureBoot ? "Secure Boot" : qsTr("sans Secure Boot")]
                                  .concat(creator.reserveGb > 0 ? [qsTr("%1 Go réservés").arg(creator.reserveGb)] : []).join(" · ")
                        }
                        UiText { text: qsTr("Ensuite"); color: Theme.muted }
                        UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: root.afterLabel(); font.weight: Font.DemiBold }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: warnCol.implicitHeight + 28
                        radius: 14
                        color: Theme.dangersoft
                        border.color: Theme.dangerline
                        ColumnLayout {
                            id: warnCol
                            anchors.fill: parent
                            anchors.margins: 14
                            spacing: 10
                            RowLayout {
                                spacing: 10
                                Icon { name: "warning"; size: 20; color: Theme.danger }
                                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; font.weight: Font.Bold; color: Theme.danger
                                         text: qsTr("Tout le contenu de %1 sera effacé").arg(root.displayName(root.cur)) }
                            }
                            UiText {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: (root.cur.files > 0 ? root.contentText(root.cur) + ". " : "") + qsTr("Copie ce que tu veux garder avant de continuer.")
                            }
                            CheckBox {
                                id: ack
                                checked: creator.ack
                                text: qsTr("J'ai compris, je veux effacer cette clé")
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fs(14)
                                font.weight: Font.DemiBold
                                onToggled: creator.ack = checked
                                Accessible.name: text
                                contentItem: UiText { leftPadding: ack.indicator.width + 10; text: ack.text; font.weight: Font.DemiBold; verticalAlignment: Text.AlignVCenter }
                                indicator: Rectangle {
                                    x: ack.leftPadding
                                    y: (ack.height - height) / 2
                                    width: 22; height: 22; radius: 6
                                    color: ack.checked ? Theme.danger : Theme.surface
                                    border.width: ack.visualFocus ? 2 : 1.5
                                    border.color: ack.visualFocus ? Theme.focus : (ack.checked ? Theme.danger : Theme.dangerline)
                                    Icon { anchors.centerIn: parent; visible: ack.checked; name: "check"; size: 15; color: "#ffffff" }
                                }
                            }
                        }
                    }
                }

                // --- 4. installation ------------------------------------------------
                Section {
                    visible: root.step === 4
                    title: creator.result === "failed" ? qsTr("L'installation n'a pas abouti")
                         : creator.result === "waiting" ? qsTr("Presque fini…")
                         : qsTr("Installation en cours…")
                    subtitle: creator.result === "failed" ? ""
                            : creator.result === "waiting" ? qsTr("Ventoy est installé, on attend que la clé réapparaisse.")
                            : qsTr("Ne débranche pas la clé. Ça prend en général moins d'une minute. Ton mot de passe peut t'être demandé.")
                    StripedBar {
                        Layout.fillWidth: true
                        visible: creator.result !== "failed"
                        value: ["unmount", "partition", "write", "verify", "done"].indexOf(creator.phase) / 4 + 0.08
                        running: creator.result === ""
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 10
                        Repeater {
                            model: [
                                { key: "unmount", label: qsTr("Démontage de la clé") },
                                { key: "partition", label: qsTr("Création des partitions") },
                                { key: "write", label: qsTr("Copie de Ventoy") },
                                { key: "verify", label: qsTr("Vérification finale") }
                            ]
                            delegate: RowLayout {
                                required property var modelData
                                required property int index
                                readonly property int curIdx: ["unmount", "partition", "write", "verify", "done"].indexOf(creator.phase)
                                readonly property bool done: curIdx > index
                                readonly property bool on: curIdx === index
                                readonly property bool bad: on && creator.result === "failed"
                                spacing: 10
                                Item {
                                    width: 20; height: 20
                                    Icon { anchors.centerIn: parent; visible: parent.parent.done; name: "check"; size: 16; color: Theme.ok }
                                    Icon { anchors.centerIn: parent; visible: parent.parent.bad; name: "close"; size: 16; color: Theme.danger }
                                    Spinner { anchors.centerIn: parent; visible: parent.parent.on && !parent.parent.bad; size: 16 }
                                    Rectangle { anchors.centerIn: parent; visible: !parent.parent.done && !parent.parent.on; width: 8; height: 8; radius: 4; color: Theme.border }
                                }
                                UiText {
                                    text: parent.modelData.label
                                    color: parent.done || parent.on ? Theme.text : Theme.muted
                                    font.weight: parent.on ? Font.DemiBold : Font.Normal
                                }
                            }
                        }
                    }
                    Notice {
                        visible: creator.result === "failed"
                        kind: "danger"
                        text: creator.error === "verify" ? qsTr("Le fichier Ventoy n'a pas pu être vérifié (hors ligne, ou archive modifiée). Rien n'a été effacé.")
                            : creator.error === "auth" ? qsTr("Le mot de passe administrateur n'a pas été donné. Rien n'a été effacé.")
                            : creator.error === "busy" ? qsTr("La clé est utilisée par un autre programme. Ferme les fenêtres qui l'affichent, puis réessaie.")
                            : qsTr("Ventoy a signalé une erreur. Le journal technique ci-dessous dit pourquoi.")
                        action: qsTr("Réessayer")
                        onActionClicked: creator.start()
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        AbstractButton {
                            id: logToggle
                            checkable: true
                            checked: creator.result === "failed"
                            implicitHeight: 28
                            focusPolicy: Qt.StrongFocus
                            Accessible.name: qsTr("Afficher le journal technique")
                            contentItem: RowLayout {
                                spacing: 6
                                Icon { name: logToggle.checked ? "chevronDown" : "chevronRight"; size: 14; color: Theme.muted }
                                UiText { text: logToggle.checked ? qsTr("Masquer le journal technique") : qsTr("Afficher le journal technique"); px: 13; color: Theme.muted; font.weight: Font.DemiBold }
                            }
                            background: Rectangle { radius: 6; color: "transparent"; border.width: logToggle.visualFocus ? 2 : 0; border.color: Theme.focus }
                        }
                        Rectangle {
                            visible: logToggle.checked
                            Layout.fillWidth: true
                            implicitHeight: Math.min(logText.implicitHeight + 24, 240)
                            radius: 10
                            color: Theme.grub
                            Flickable {
                                id: logFlick
                                anchors.fill: parent
                                anchors.margins: 12
                                contentHeight: logText.implicitHeight
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                onContentHeightChanged: contentY = Math.max(0, contentHeight - height)
                                TextEdit {
                                    id: logText
                                    width: logFlick.width
                                    readOnly: true
                                    selectByMouse: true
                                    wrapMode: TextEdit.WrapAnywhere
                                    text: creator.log
                                    color: "#d7dde6"
                                    font.family: Theme.monoFamily
                                    font.pixelSize: Theme.fs(12)
                                }
                            }
                        }
                    }
                }

                // --- done -------------------------------------------------------------
                Section {
                    visible: root.step === 5
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 14
                        Rectangle {
                            Layout.alignment: Qt.AlignHCenter
                            width: 64; height: 64; radius: 32
                            color: Theme.oksoft
                            Icon { anchors.centerIn: parent; name: "check"; size: 30; color: Theme.ok }
                        }
                        UiText { Layout.alignment: Qt.AlignHCenter; text: qsTr("Ta clé est prête !"); px: 24; font.weight: Font.Bold }
                        UiText {
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            wrapMode: Text.WordWrap
                            color: Theme.muted
                            text: qsTr("« %1 » sur %2 est installée et vide.").arg(creator.label || "Ventoy").arg(root.displayName(root.cur)) + " "
                                  + (creator.result === "replug" ? qsTr("Débranche-la et rebranche-la pour qu'elle apparaisse ici.")
                                     : creator.after === "profile" ? qsTr("Les ISO du profil sont en cours de téléchargement, tu peux suivre ça dans la barre de gauche.")
                                     : creator.after === "pick" ? qsTr("Choisis maintenant les systèmes à mettre dessus.")
                                     : qsTr("Copie tes ISO dessus quand tu veux."))
                        }
                        RowLayout {
                            Layout.alignment: Qt.AlignHCenter
                            Layout.topMargin: 6
                            spacing: 10
                            AppButton {
                                kind: creator.after === "pick" ? "secondary" : "primary"
                                large: true
                                text: qsTr("Ouvrir Ma clé")
                                onClicked: { creator.close(); root.openDrive() }
                            }
                            AppButton {
                                kind: creator.after === "pick" ? "primary" : "secondary"
                                large: true
                                iconName: "plus"
                                text: qsTr("Ajouter des ISO")
                                onClicked: { creator.close(); root.openAdd() }
                            }
                        }
                    }
                }

                // --- navigation -------------------------------------------------------
                RowLayout {
                    Layout.fillWidth: true
                    visible: root.step <= 3
                    spacing: 10
                    AppButton {
                        visible: root.step > 1
                        kind: "ghost"
                        iconName: "chevronLeft"
                        text: qsTr("Retour")
                        onClicked: creator.back()
                    }
                    Item { Layout.fillWidth: true }
                    AppButton {
                        large: true
                        kind: root.step === 3 ? "danger" : "primary"
                        iconName: root.step === 3 ? "trash" : ""
                        enabled: creator.canNext
                        text: root.step === 3 ? qsTr("Effacer et installer") : qsTr("Continuer")
                        onClicked: creator.next()
                    }
                }
            }
        }
    }

    // --- local building blocks ---------------------------------------------------
    component Section: Rectangle {
        id: sec
        property string title: ""
        property string subtitle: ""
        default property alias body: secCol.data
        Layout.fillWidth: true
        implicitHeight: secCol.implicitHeight + 56
        radius: 18
        color: Theme.surface
        border.color: Theme.border
        ColumnLayout {
            id: secCol
            x: 28
            y: 28
            width: parent.width - 56
            spacing: 18
            ColumnLayout {
                visible: sec.title !== ""
                Layout.fillWidth: true
                spacing: 4
                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: sec.title; px: 22; font.weight: Font.Bold; Accessible.role: Accessible.Heading }
                UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; visible: text !== ""; text: sec.subtitle; color: Theme.muted }
            }
        }
    }

    component Choice: AbstractButton {
        id: ch
        property bool on: false
        property string iconName: ""
        property string title: ""
        property string titleNote: ""
        property string sub: ""
        property string mono: ""
        property string badge: ""
        implicitHeight: chRow.implicitHeight + 28
        leftPadding: 16
        rightPadding: 14
        topPadding: 14
        bottomPadding: 14
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        checkable: true
        checked: on
        Accessible.role: Accessible.RadioButton
        Accessible.name: title + (titleNote ? ", " + titleNote : "") + (sub ? ". " + sub : "") + (badge ? ". " + badge : "")
        background: Rectangle {
            radius: 14
            color: ch.on ? Theme.accentsoft : (ch.hovered ? Theme.hover : Theme.surface)
            border.width: ch.visualFocus ? 2 : 1
            border.color: ch.visualFocus ? Theme.focus : (ch.on ? Theme.accent : Theme.border)
        }
        contentItem: RowLayout {
            id: chRow
            spacing: 14
            Rectangle {
                width: 20; height: 20; radius: 10
                color: "transparent"
                border.width: 2
                border.color: ch.on ? Theme.accent : Theme.border
                Rectangle { anchors.centerIn: parent; width: 10; height: 10; radius: 5; color: ch.on ? Theme.accent : "transparent" }
            }
            Rectangle {
                visible: ch.iconName !== ""
                width: 40; height: 40; radius: 10
                color: Theme.surface2
                Icon { anchors.centerIn: parent; name: ch.iconName; size: 20; color: Theme.muted }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                UiText {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    textFormat: Text.StyledText
                    text: ch.title + (ch.titleNote ? " <font color='" + Theme.muted + "'>· " + ch.titleNote + "</font>" : "")
                    px: ch.iconName ? 15 : 14
                    font.weight: Font.DemiBold
                }
                RowLayout {
                    spacing: 6
                    visible: ch.sub !== "" || ch.mono !== ""
                    UiText { visible: ch.sub !== ""; text: ch.sub + (ch.mono ? " ·" : ""); px: 13; color: Theme.muted }
                    UiText { visible: ch.mono !== ""; text: ch.mono; mono: true; px: 12; color: Theme.muted }
                }
            }
            Rectangle {
                visible: ch.badge !== ""
                implicitHeight: 26
                implicitWidth: badgeRow.implicitWidth + 18
                radius: 13
                color: Theme.warnsoft
                RowLayout {
                    id: badgeRow
                    anchors.centerIn: parent
                    spacing: 6
                    Icon { name: "warning"; size: 14; color: Theme.warn }
                    UiText { text: ch.badge; px: 12; font.weight: Font.DemiBold; color: Theme.warn }
                }
            }
        }
    }

    component Notice: Rectangle {
        id: no
        property string kind: "info"   // info | ok | warn | danger
        property string text: ""
        property string action: ""
        property bool busy: false
        signal actionClicked()
        Layout.fillWidth: true
        implicitHeight: noRow.implicitHeight + 24
        radius: 12
        color: kind === "ok" ? Theme.oksoft : kind === "warn" ? Theme.warnsoft : kind === "danger" ? Theme.dangersoft : Theme.surface2
        border.color: kind === "ok" ? Theme.okline : kind === "warn" ? Theme.warnline : kind === "danger" ? Theme.dangerline : Theme.border
        Accessible.role: Accessible.StaticText
        Accessible.name: text
        RowLayout {
            id: noRow
            anchors.fill: parent
            anchors.margins: 12
            anchors.leftMargin: 14
            spacing: 10
            Spinner { visible: no.busy; size: 16 }
            Icon {
                visible: !no.busy
                name: no.kind === "ok" ? "check" : no.kind === "info" ? "info" : "warning"
                size: 18
                color: no.kind === "ok" ? Theme.ok : no.kind === "warn" ? Theme.warn : no.kind === "danger" ? Theme.danger : Theme.accent
            }
            UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: no.text }
            AppButton { visible: no.action !== ""; implicitHeight: 32; text: no.action; onClicked: no.actionClicked() }
        }
    }
}
