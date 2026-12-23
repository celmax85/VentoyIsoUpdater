import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"

// V2-Personnaliser: "Menu de démarrage" (GRUB theme editor, bound to
// `themeEditor`) and "L'application" (settings).
Item {
    id: root
    property string tab: "boot"
    property bool showZones: true
    property bool showCode: false
    signal openShortcuts()

    readonly property var d: themeEditor.detail
    readonly property bool wide: width > 940 * Theme.textFactor

    function statusText(e) {
        if (e.status === "complete") return qsTr("Complet")
        if (e.status === "missing") return e.missing === 1 ? qsTr("1 manquant") : qsTr("%1 manquants").arg(e.missing)
        return qsTr("Facultatif")
    }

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

            PageHeader {
                Layout.fillWidth: true
                title: qsTr("Personnaliser")
                subtitle: qsTr("L'apparence du menu au démarrage de la clé, et les réglages de l'appli.")
                Segmented {
                    accessibleName: qsTr("Sections")
                    itemHeight: 36
                    value: root.tab
                    options: [
                        { value: "boot", label: qsTr("Menu de démarrage") },
                        { value: "app", label: qsTr("L'application") }
                    ]
                    onPicked: (v) => root.tab = v
                }
            }

            // ================= Menu de démarrage =================================
            // no drive / no theme
            Card {
                visible: root.tab === "boot" && (!themeEditor.hasDrive || !themeEditor.hasTheme)
                Layout.fillWidth: true
                Layout.maximumWidth: 760
                padding: 24
                implicitHeight: emptyCol.implicitHeight + 48
                ColumnLayout {
                    id: emptyCol
                    width: parent.width
                    spacing: 12
                    Icon { name: "image"; size: 28; color: Theme.accent }
                    UiText {
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        px: 17
                        font.weight: Font.Bold
                        text: !themeEditor.hasDrive ? qsTr("Branche une clé Ventoy pour modifier son menu de démarrage.")
                                                    : qsTr("Cette clé n'a pas encore de thème")
                    }
                    UiText {
                        visible: themeEditor.hasDrive
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        color: Theme.muted
                        text: qsTr("Sans thème, Ventoy affiche son menu de base. Choisis un des thèmes prêts à l'emploi ou pars de zéro, prends le thème d'exemple de Ventoy, ou importe un thème que tu as trouvé (.zip).")
                    }
                    Flow {
                        visible: themeEditor.hasDrive
                        Layout.fillWidth: true
                        spacing: 10
                        AppButton {
                            kind: "primary"
                            iconName: "brush"
                            enabled: themeEditor.busy === ""
                            text: qsTr("Choisir un thème")
                            onClicked: gallery.open()
                        }
                        AppButton {
                            iconName: themeEditor.busy === "creating" ? "" : "plus"
                            enabled: themeEditor.busy === ""
                            text: themeEditor.busy === "creating" ? qsTr("Création…") : qsTr("Thème d'exemple de Ventoy")
                            onClicked: themeEditor.createTheme()
                        }
                        AppButton {
                            iconName: "upload"
                            text: qsTr("Importer un thème (.zip)")
                            onClicked: importDialog.open()
                        }
                    }
                }
            }

            // toolbar (wraps on narrow windows)
            Flow {
                visible: root.tab === "boot" && themeEditor.hasTheme
                Layout.fillWidth: true
                spacing: 10
                RowLayout {
                    height: 32
                    spacing: 10
                    Icon { name: "folder"; size: 16; color: Theme.muted }
                    UiText { text: themeEditor.themeDir; mono: true; px: 12 }
                }
                Rectangle {
                    visible: themeEditor.changeCount > 0
                    implicitHeight: 22
                    implicitWidth: chg.implicitWidth + 16
                    radius: 11
                    color: Theme.warnsoft
                    UiText {
                        id: chg
                        anchors.centerIn: parent
                        px: 12
                        font.weight: Font.DemiBold
                        color: Theme.warn
                        text: themeEditor.changeCount === 1 ? qsTr("1 modification") : qsTr("%1 modifications").arg(themeEditor.changeCount)
                    }
                }
                AppButton {
                    visible: themeEditor.changeCount > 0
                    kind: "ghost"
                    implicitHeight: 32
                    text: qsTr("Annuler les modifications")
                    onClicked: themeEditor.revert()
                }
                AppButton { implicitHeight: 32; iconName: "brush"; text: qsTr("Changer de thème"); enabled: themeEditor.busy === ""; onClicked: gallery.open() }
                AppButton { implicitHeight: 32; iconName: "upload"; text: qsTr("Importer un thème (.zip)"); onClicked: importDialog.open() }
                AppButton { implicitHeight: 32; iconName: "share"; text: qsTr("Exporter"); onClicked: exportDialog.open() }
                AppButton {
                    implicitHeight: 32
                    kind: themeEditor.changeCount > 0 ? "primary" : "secondary"
                    iconName: themeEditor.busy === "saving" ? "" : "download"
                    enabled: themeEditor.changeCount > 0 && themeEditor.busy === ""
                    text: themeEditor.busy === "saving" ? qsTr("Enregistrement…") : qsTr("Enregistrer sur la clé")
                    onClicked: themeEditor.save()
                }
            }

            GridLayout {
                visible: root.tab === "boot" && themeEditor.hasTheme
                Layout.fillWidth: true
                columns: root.wide ? 2 : 1
                columnSpacing: 20
                rowSpacing: 20

                // ---- preview + elements ----
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.preferredWidth: 400
                    Layout.alignment: Qt.AlignTop
                    spacing: 12
                    Accessible.role: Accessible.Grouping
                    Accessible.name: qsTr("Aperçu du menu de démarrage")
                    Flow {
                        Layout.fillWidth: true
                        spacing: 8
                        Segmented {
                            accessibleName: qsTr("Résolution de l'aperçu")
                            itemHeight: 30
                            value: themeEditor.resolution
                            options: [
                                { value: "1920x1080", label: "1920 × 1080" },
                                { value: "1366x768", label: "1366 × 768" },
                                { value: "1024x768", label: "1024 × 768" }
                            ]
                            onPicked: (v) => themeEditor.resolution = v
                        }
                        UiText { text: qsTr("Tester"); px: 12; color: Theme.muted; height: 32; verticalAlignment: Text.AlignVCenter }
                        IconButton { size: 32; iconName: "chevronUp"; label: qsTr("Flèche haut"); onClicked: themeEditor.moveSelection(-1) }
                        IconButton { size: 32; iconName: "chevronDown"; label: qsTr("Flèche bas"); onClicked: themeEditor.moveSelection(1) }
                        CheckBox {
                            id: zonesBox
                            checked: root.showZones
                            onToggled: root.showZones = checked
                            text: qsTr("Zones cliquables")
                            Accessible.name: text
                            contentItem: UiText { leftPadding: zonesBox.indicator.width + 8; text: zonesBox.text; px: 13; color: Theme.muted; verticalAlignment: Text.AlignVCenter }
                        }
                    }
                    Rectangle {
                        id: screen
                        Layout.fillWidth: true
                        readonly property real ratio: {
                            var p = themeEditor.resolution.split("x")
                            return Number(p[1]) / Number(p[0])
                        }
                        Layout.preferredHeight: width * ratio
                        radius: 14
                        color: Theme.grub
                        clip: true
                        Image {
                            id: preview
                            anchors.fill: parent
                            source: "image://themepreview/" + themeEditor.previewRev
                            asynchronous: true
                            cache: false
                            retainWhileLoading: true
                            fillMode: Image.Stretch
                            smooth: true
                            Accessible.role: Accessible.Graphic
                            Accessible.name: qsTr("Aperçu du menu de démarrage")
                        }
                        Repeater {
                            model: themeEditor.zones
                            delegate: AbstractButton {
                                required property var modelData
                                readonly property bool on: themeEditor.current === modelData.id
                                x: modelData.x * screen.width
                                y: modelData.y * screen.height
                                width: modelData.w * screen.width
                                height: modelData.h * screen.height
                                hoverEnabled: true
                                focusPolicy: Qt.StrongFocus
                                Accessible.role: Accessible.Button
                                Accessible.name: qsTr("Modifier : %1").arg(modelData.label)
                                onClicked: themeEditor.select(modelData.id)
                                ToolTip.visible: hovered
                                ToolTip.text: modelData.label
                                ToolTip.delay: 400
                                background: Rectangle {
                                    color: parent.on ? Qt.rgba(0.18, 0.83, 0.75, 0.12) : (parent.hovered ? Qt.rgba(1, 1, 1, 0.08) : "transparent")
                                    border.width: parent.on || parent.visualFocus ? 2 : (root.showZones || parent.hovered ? 1 : 0)
                                    border.color: parent.visualFocus ? "#fbbf24" : parent.on ? "#2dd4bf" : Qt.rgba(1, 1, 1, 0.45)
                                    radius: 4
                                }
                            }
                        }
                    }
                    GridLayout {
                        id: elGrid
                        Layout.fillWidth: true
                        columns: Math.max(1, Math.floor((width + 8) / (178 * Theme.textFactor)))
                        columnSpacing: 8
                        rowSpacing: 8
                        Accessible.role: Accessible.PageTabList
                        Accessible.name: qsTr("Éléments du thème")
                        Repeater {
                            model: themeEditor.elements
                            delegate: AbstractButton {
                                id: el
                                required property var modelData
                                readonly property bool on: themeEditor.current === modelData.id
                                Layout.fillWidth: true
                                Layout.preferredWidth: (elGrid.width - (elGrid.columns - 1) * 8) / elGrid.columns
                                implicitHeight: 54
                                hoverEnabled: true
                                focusPolicy: Qt.StrongFocus
                                Accessible.role: Accessible.PageTab
                                Accessible.name: modelData.label + ", " + root.statusText(modelData)
                                onClicked: themeEditor.select(modelData.id)
                                background: Rectangle {
                                    radius: 12
                                    color: el.on ? Theme.accentsoft : (el.hovered ? Theme.hover : Theme.surface)
                                    border.width: el.visualFocus || el.on ? 2 : 1
                                    border.color: el.visualFocus ? Theme.focus : (el.on ? Theme.accent : Theme.border)
                                }
                                contentItem: RowLayout {
                                    spacing: 10
                                    Rectangle {
                                        Layout.leftMargin: 10
                                        width: 30; height: 30; radius: 8
                                        color: el.on ? Theme.accentbg : Theme.surface2
                                        Icon { anchors.centerIn: parent; name: el.modelData.icon; size: 16; color: el.on ? Theme.onaccent : Theme.muted }
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 1
                                        UiText { Layout.fillWidth: true; text: el.modelData.label; px: 13; font.weight: Font.DemiBold; elide: Text.ElideRight }
                                        UiText {
                                            text: root.statusText(el.modelData)
                                            px: 12
                                            color: el.modelData.status === "complete" ? Theme.ok
                                                 : el.modelData.status === "missing" ? Theme.warn : Theme.faint
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // ---- inspector ----
                Rectangle {
                    Layout.alignment: Qt.AlignTop
                    Layout.fillWidth: !root.wide
                    Layout.preferredWidth: root.wide ? (root.width > 1200 ? 340 : 300) : -1
                    Layout.maximumWidth: root.wide ? Layout.preferredWidth : 100000
                    implicitHeight: insp.implicitHeight + 40
                    radius: 16
                    color: Theme.surface
                    border.color: Theme.border
                    Accessible.role: Accessible.Pane
                    Accessible.name: qsTr("Réglages de l'élément")
                    ColumnLayout {
                        id: insp
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: 20
                        spacing: 16

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            UiText { text: root.d.label || ""; px: 17; font.weight: Font.Bold }
                            UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; px: 13; color: Theme.muted; text: root.d.desc || "" }
                            UiText { text: root.d.key || ""; mono: true; px: 11; color: Theme.faint }
                        }

                        // 9 pieces
                        ColumnLayout {
                            visible: root.d.nine === true
                            Layout.fillWidth: true
                            spacing: 8
                            UiText {
                                textFormat: Text.StyledText
                                px: 13
                                font.weight: Font.DemiBold
                                text: qsTr("Les 9 morceaux") + " <font color='" + Theme.muted + "'>· " + (root.d.okCount || 0) + " / 9</font>"
                            }
                            GridLayout {
                                columns: 3
                                columnSpacing: 4
                                rowSpacing: 4
                                Repeater {
                                    model: root.d.nine ? root.d.files : []
                                    delegate: Rectangle {
                                        required property var modelData
                                        required property int index
                                        Layout.preferredWidth: index % 3 === 1 ? 64 : 44
                                        Layout.preferredHeight: Math.floor(index / 3) === 1 ? 52 : 40
                                        radius: 6
                                        color: modelData.ok ? Theme.oksoft : Theme.surface2
                                        border.width: 1
                                        border.color: modelData.ok ? Theme.okline : Theme.border
                                        Accessible.name: modelData.name + " : " + (modelData.ok ? qsTr("présent") : qsTr("manquant"))
                                        UiText { anchors.centerIn: parent; text: modelData.short; mono: true; px: 11; color: modelData.ok ? Theme.ok : Theme.faint }
                                        ToolTip.visible: tileHover.hovered
                                        ToolTip.text: modelData.name
                                        HoverHandler { id: tileHover }
                                    }
                                }
                            }
                            AppButton {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                implicitHeight: 32
                                iconName: "grid"
                                text: qsTr("Découper une image en 9")
                                ToolTip.visible: hovered
                                ToolTip.text: qsTr("Choisis une seule image : on la découpe en 4 coins, 4 bords et un centre")
                                onClicked: sliceDialog.open()
                            }
                        }

                        // file list (not 9 pieces)
                        ColumnLayout {
                            visible: !root.d.nine && (root.d.files || []).length > 0
                            Layout.fillWidth: true
                            spacing: 2
                            Repeater {
                                model: root.d.nine ? [] : (root.d.files || [])
                                delegate: RowLayout {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    spacing: 8
                                    Icon { name: modelData.ok ? "check" : "warning"; size: 14; color: modelData.ok ? Theme.ok : Theme.warn }
                                    UiText { Layout.fillWidth: true; text: modelData.name; mono: true; px: 12; elide: Text.ElideMiddle }
                                    UiText { text: modelData.ok ? qsTr("présent") : qsTr("manquant"); px: 12; color: modelData.ok ? Theme.muted : Theme.warn }
                                }
                            }
                        }

                        // what the theme expects but lacks: a plain set in one click
                        Rectangle {
                            visible: root.d.canDefault === true
                            Layout.fillWidth: true
                            implicitHeight: defCol.implicitHeight + 24
                            radius: 12
                            color: Theme.warnsoft
                            border.color: Theme.warnline
                            ColumnLayout {
                                id: defCol
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.margins: 12
                                spacing: 8
                                UiText {
                                    Layout.fillWidth: true
                                    wrapMode: Text.WordWrap
                                    px: 13
                                    text: (root.d.missing || 0) > 0
                                          ? ((root.d.missing === 1 ? qsTr("1 image manquante") : qsTr("%1 images manquantes").arg(root.d.missing))
                                             + qsTr(" : Ventoy affichera cet élément sans image."))
                                          : qsTr("Cet élément n'a pas encore d'image.")
                                }
                                AppButton {
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                    implicitHeight: 32
                                    iconName: "plus"
                                    text: qsTr("Installer un jeu par défaut")
                                    ToolTip.visible: hovered
                                    ToolTip.text: qsTr("Des images sobres, à remplacer quand tu veux. Rien n'est écrit sur la clé avant « Enregistrer ».")
                                    onClicked: themeEditor.installDefaults()
                                }
                            }
                        }

                        // drop zone
                        Rectangle {
                            visible: root.d.id !== "title" && root.d.id !== "hotkeys" && root.d.id !== "scrollbar" && root.d.id !== "countdown"
                            Layout.fillWidth: true
                            implicitHeight: dropCol.implicitHeight + 28
                            radius: 12
                            color: drop.containsDrag ? Theme.accentsoft : "transparent"
                            border.width: 1.5
                            border.color: drop.containsDrag ? Theme.accent : Theme.border
                            ColumnLayout {
                                id: dropCol
                                anchors.centerIn: parent
                                width: parent.width - 24
                                spacing: 2
                                Icon { Layout.alignment: Qt.AlignHCenter; name: "upload"; size: 18; color: Theme.muted }
                                UiText {
                                    Layout.alignment: Qt.AlignHCenter
                                    font.weight: Font.DemiBold
                                    px: 13
                                    text: root.d.accepts === "ttf" ? qsTr("Glisse une police .ttf ici") : qsTr("Glisse tes images ici")
                                }
                                UiText { Layout.alignment: Qt.AlignHCenter; px: 12; color: Theme.muted; text: qsTr("ou clique pour parcourir") }
                                UiText {
                                    Layout.fillWidth: true
                                    horizontalAlignment: Text.AlignHCenter
                                    wrapMode: Text.WordWrap
                                    px: 11
                                    color: Theme.faint
                                    text: root.d.accepts === "ttf"
                                          ? (themeEditor.canConvertFonts ? qsTr("Convertie en .pf2 aux tailles utilisées par le thème")
                                                                         : qsTr("grub-mkfont est introuvable : installe le paquet grub2-common ou grub-common"))
                                          : qsTr("PNG · on les renomme et on les range pour toi")
                                }
                            }
                            DropArea {
                                id: drop
                                anchors.fill: parent
                                onDropped: (ev) => { if (ev.hasUrls) themeEditor.dropFiles(ev.urls) }
                            }
                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: filesDialog.open()
                            }
                        }

                        // settings
                        ColumnLayout {
                            visible: (root.d.props || []).length > 0
                            Layout.fillWidth: true
                            spacing: 10
                            Repeater {
                                model: root.d.props || []
                                delegate: RowLayout {
                                    id: prow
                                    required property var modelData
                                    Layout.fillWidth: true
                                    spacing: 8
                                    UiText { Layout.fillWidth: true; text: prow.modelData.label; px: 13; elide: Text.ElideRight }
                                    Rectangle {
                                        visible: prow.modelData.kind === "color"
                                        width: 22; height: 22; radius: 6
                                        color: prow.modelData.hex || "transparent"
                                        border.color: Theme.border
                                    }
                                    TextField {
                                        id: valueField
                                        Layout.preferredWidth: prow.modelData.kind === "int" ? 70 : 140
                                        implicitHeight: 32
                                        leftPadding: 8
                                        text: prow.modelData.value
                                        color: Theme.text
                                        font.family: prow.modelData.kind === "color" || prow.modelData.kind === "pos" || prow.modelData.kind === "int"
                                                     ? Theme.monoFamily : Theme.fontFamily
                                        font.pixelSize: Theme.fs(12)
                                        placeholderText: prow.modelData.kind === "color" ? "#rrggbb" : ""
                                        placeholderTextColor: Theme.faint
                                        selectByMouse: true
                                        validator: prow.modelData.kind === "int" ? intValidator : null
                                        Accessible.name: prow.modelData.label
                                        onEditingFinished: if (text !== prow.modelData.value) themeEditor.setValue(prow.modelData.key, text)
                                        background: Rectangle {
                                            radius: 8
                                            color: Theme.surface
                                            border.width: valueField.activeFocus ? 2 : 1
                                            border.color: valueField.activeFocus ? Theme.focus : Theme.border
                                        }
                                    }
                                }
                            }
                        }

                        // theme.txt excerpt
                        ColumnLayout {
                            visible: (root.d.code || "") !== ""
                            Layout.fillWidth: true
                            spacing: 8
                            AbstractButton {
                                id: codeToggle
                                implicitHeight: 28
                                checkable: true
                                checked: root.showCode
                                onToggled: root.showCode = checked
                                focusPolicy: Qt.StrongFocus
                                Accessible.name: qsTr("Voir dans theme.txt")
                                contentItem: RowLayout {
                                    spacing: 6
                                    Icon { name: root.showCode ? "chevronDown" : "chevronRight"; size: 14; color: Theme.muted }
                                    Icon { name: "code"; size: 14; color: Theme.muted }
                                    UiText { text: qsTr("Voir dans theme.txt"); px: 13; color: Theme.muted; font.weight: Font.DemiBold }
                                }
                                background: Rectangle { radius: 6; color: "transparent"; border.width: codeToggle.visualFocus ? 2 : 0; border.color: Theme.focus }
                            }
                            Rectangle {
                                visible: root.showCode
                                Layout.fillWidth: true
                                implicitHeight: codeText.implicitHeight + 20
                                radius: 10
                                color: Theme.grub
                                TextEdit {
                                    id: codeText
                                    x: 10; y: 10
                                    width: parent.width - 20
                                    readOnly: true
                                    selectByMouse: true
                                    wrapMode: TextEdit.WrapAnywhere
                                    text: root.d.code || ""
                                    color: "#d7dde6"
                                    font.family: Theme.monoFamily
                                    font.pixelSize: Theme.fs(11)
                                }
                            }
                        }
                    }
                }
            }

            // ================= L'application =====================================
            SettingsCard {
                visible: root.tab === "app"
                title: qsTr("Affichage")
                SettingRow {
                    Layout.fillWidth: true
                    iconName: "monitor"
                    title: qsTr("Apparence")
                    hint: qsTr("Suit le mode clair ou sombre de ton système")
                    Segmented {
                        accessibleName: qsTr("Apparence")
                        value: settings.appearance
                        options: [
                            { value: "system", label: qsTr("Système") },
                            { value: "light", label: qsTr("Clair") },
                            { value: "dark", label: qsTr("Sombre") }
                        ]
                        onPicked: (v) => settings.appearance = v
                    }
                }
                SettingRow {
                    Layout.fillWidth: true
                    iconName: "brush"
                    title: qsTr("Couleurs")
                    hint: settings.palette === "catppuccin" ? qsTr("Catppuccin : Latte en mode clair") : qsTr("Les couleurs d'origine de l'appli")
                    Segmented {
                        accessibleName: qsTr("Couleurs")
                        value: settings.palette
                        options: [
                            { value: "default", label: qsTr("Défaut") },
                            { value: "catppuccin", label: "Catppuccin" }
                        ]
                        onPicked: (v) => settings.palette = v
                    }
                }
                SettingRow {
                    Layout.fillWidth: true
                    visible: settings.palette === "catppuccin"
                    iconName: "moon"
                    title: qsTr("Variante sombre")
                    hint: qsTr("Utilisée en mode sombre")
                    Segmented {
                        accessibleName: qsTr("Variante sombre")
                        value: settings.catppuccinFlavor
                        options: [
                            { value: "frappe", label: "Frappé" },
                            { value: "macchiato", label: "Macchiato" },
                            { value: "mocha", label: "Mocha" }
                        ]
                        onPicked: (v) => settings.catppuccinFlavor = v
                    }
                }
                SettingRow {
                    Layout.fillWidth: true
                    visible: settings.palette === "catppuccin"
                    iconName: "spark"
                    title: qsTr("Couleur d'accent")
                    hint: qsTr("Boutons, liens et sélection")
                    Row {
                        spacing: 6
                        Accessible.role: Accessible.Grouping
                        Accessible.name: qsTr("Couleur d'accent")
                        Repeater {
                            model: [
                                { value: "mauve", label: qsTr("Mauve") }, { value: "blue", label: qsTr("Bleu") },
                                { value: "teal", label: qsTr("Turquoise") }, { value: "green", label: qsTr("Vert") },
                                { value: "peach", label: qsTr("Pêche") }, { value: "pink", label: qsTr("Rose") },
                                { value: "lavender", label: qsTr("Lavande") }
                            ]
                            delegate: AbstractButton {
                                id: sw
                                required property var modelData
                                readonly property bool on: settings.catppuccinAccent === modelData.value
                                width: 28; height: 28
                                hoverEnabled: true
                                focusPolicy: Qt.StrongFocus
                                checkable: true
                                checked: on
                                Accessible.role: Accessible.RadioButton
                                Accessible.name: modelData.label
                                ToolTip.visible: hovered
                                ToolTip.text: modelData.label
                                onClicked: settings.catppuccinAccent = modelData.value
                                background: Rectangle {
                                    radius: 14
                                    color: settings.accentSwatches[sw.modelData.value][Theme.dark ? 1 : 0]
                                    border.width: sw.on || sw.visualFocus ? 3 : 1
                                    border.color: sw.visualFocus ? Theme.focus : sw.on ? Theme.text : Theme.border
                                }
                                contentItem: Item {}
                            }
                        }
                    }
                }
                SettingRow {
                    Layout.fillWidth: true
                    iconName: "text"
                    title: qsTr("Taille du texte")
                    hint: qsTr("Agrandir tout le texte de l'appli")
                    Segmented {
                        accessibleName: qsTr("Taille du texte")
                        value: settings.textScale
                        options: [
                            { value: "normal", label: qsTr("Normal") },
                            { value: "large", label: qsTr("Grand") },
                            { value: "xlarge", label: qsTr("Très grand") }
                        ]
                        onPicked: (v) => settings.textScale = v
                    }
                }
                SettingRow {
                    Layout.fillWidth: true
                    iconName: "pulse"
                    title: qsTr("Animations")
                    hint: settings.systemReducedMotion
                          ? qsTr("Coupées : ton système demande moins d'animations")
                          : qsTr("Désactivées automatiquement si ton système le demande")
                    Toggle {
                        accessibleName: qsTr("Animations")
                        checked: settings.animations
                        enabled: !settings.systemReducedMotion
                        onToggled: settings.animations = checked
                    }
                }
                SettingRow {
                    Layout.fillWidth: true
                    last: true
                    iconName: "globe"
                    title: qsTr("Langue")
                    hint: qsTr("Français ou anglais")
                    Segmented {
                        accessibleName: qsTr("Langue")
                        value: settings.language
                        options: [
                            { value: "fr", label: "Français" },
                            { value: "en", label: "English" }
                        ]
                        onPicked: (v) => settings.language = v
                    }
                }
            }

            SettingsCard {
                visible: root.tab === "app"
                title: qsTr("Sons")
                SettingRow {
                    Layout.fillWidth: true
                    iconName: "volume"
                    title: qsTr("Fin de téléchargement")
                    hint: qsTr("Un son court quand une ISO est prête")
                    Toggle { accessibleName: qsTr("Son de fin de téléchargement"); checked: settings.soundDone; onToggled: { settings.soundDone = checked; if (checked) sounds.preview("done") } }
                }
                SettingRow {
                    Layout.fillWidth: true
                    last: true
                    iconName: "warning"
                    title: qsTr("Erreur")
                    hint: qsTr("Un son discret en cas de problème")
                    Toggle { accessibleName: qsTr("Son d'erreur"); checked: settings.soundError; onToggled: { settings.soundError = checked; if (checked) sounds.preview("error") } }
                }
            }

            SettingsCard {
                visible: root.tab === "app"
                title: qsTr("Téléchargements")
                SettingRow {
                    Layout.fillWidth: true
                    iconName: "gauge"
                    title: qsTr("Limiter le débit")
                    hint: qsTr("Pour ne pas ralentir le reste de la maison")
                    Segmented {
                        accessibleName: qsTr("Limiter le débit")
                        value: String(Math.round(downloads.rateLimit / 1048576))
                        options: [
                            { value: "0", label: qsTr("Sans limite") },
                            { value: "20", label: qsTr("%1 Mo/s").arg(20) },
                            { value: "10", label: qsTr("%1 Mo/s").arg(10) },
                            { value: "5", label: qsTr("%1 Mo/s").arg(5) }
                        ]
                        onPicked: (v) => downloads.rateLimit = Number(v) * 1048576
                    }
                }
                SettingRow {
                    Layout.fillWidth: true
                    iconName: "refresh"
                    title: qsTr("Reprise automatique")
                    hint: qsTr("Reprend tout seul après une coupure réseau ou si la clé est débranchée")
                    Toggle { accessibleName: qsTr("Reprise automatique"); checked: settings.autoResume; onToggled: settings.autoResume = checked }
                }
                SettingRow {
                    Layout.fillWidth: true
                    iconName: "info"
                    title: qsTr("Notification à la fin")
                    hint: qsTr("Te prévient même si l'appli est réduite")
                    Toggle { accessibleName: qsTr("Notification système"); checked: settings.notifications; onToggled: settings.notifications = checked }
                }
                SettingRow {
                    Layout.fillWidth: true
                    last: true
                    iconName: "download"
                    title: qsTr("Icône dans la barre système")
                    hint: qsTr("Pendant les téléchargements, l'appli continue en arrière-plan")
                    Toggle { accessibleName: qsTr("Icône dans la barre système"); checked: settings.trayIcon; onToggled: settings.trayIcon = checked }
                }
            }

            SettingsCard {
                visible: root.tab === "app"
                title: qsTr("Clavier")
                Repeater {
                    model: [
                        { label: qsTr("Rechercher"), keys: ["Ctrl", "K"] },
                        { label: qsTr("Vérifier les mises à jour"), keys: ["Ctrl", "R"] },
                        { label: qsTr("Ajouter des ISO"), keys: ["Ctrl", "N"] },
                        { label: qsTr("Changer de clé"), keys: ["Ctrl", qsTr("1 à 9")] }
                    ]
                    delegate: RowLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.topMargin: 4
                        Layout.bottomMargin: 4
                        UiText { Layout.fillWidth: true; text: parent.modelData.label }
                        Repeater { model: parent.modelData.keys; delegate: Kbd { required property string modelData; text: modelData } }
                    }
                }
                AppButton {
                    Layout.topMargin: 6
                    kind: "ghost"
                    implicitHeight: 32
                    text: qsTr("Tous les raccourcis") + "  ?"
                    onClicked: root.openShortcuts()
                }
            }
        }
    }

    IntValidator { id: intValidator; bottom: 0; top: 4096 }

    FileDialog {
        id: importDialog
        title: qsTr("Importer un thème (.zip)")
        nameFilters: [qsTr("Thème GRUB (*.zip)")]
        onAccepted: themeEditor.importZip(selectedFile.toString())
    }
    FileDialog {
        id: exportDialog
        title: qsTr("Exporter le thème")
        fileMode: FileDialog.SaveFile
        defaultSuffix: "zip"
        nameFilters: [qsTr("Thème GRUB (*.zip)")]
        onAccepted: themeEditor.exportZip(selectedFile.toString())
    }
    FileDialog {
        id: sliceDialog
        title: qsTr("Image à découper en 9")
        nameFilters: [qsTr("Images PNG (*.png)")]
        onAccepted: themeEditor.sliceImage(selectedFile.toString(), 0)
    }
    FileDialog {
        id: filesDialog
        title: root.d.accepts === "ttf" ? qsTr("Police à convertir") : qsTr("Images du thème")
        fileMode: FileDialog.OpenFiles
        nameFilters: root.d.accepts === "ttf" ? [qsTr("Polices (*.ttf *.otf)")] : [qsTr("Images PNG (*.png)")]
        onAccepted: themeEditor.dropFiles(selectedFiles.map(function (u) { return u.toString() }))
    }

    // A titled card of setting rows
    component SettingsCard: ColumnLayout {
        id: sc
        property string title: ""
        default property alias rows: scBody.data
        Layout.fillWidth: true
        Layout.maximumWidth: 760
        spacing: 8
        UiText { text: sc.title; px: 13; font.weight: Font.Bold; color: Theme.muted; Accessible.role: Accessible.Heading }
        Card {
            Layout.fillWidth: true
            padding: 20
            implicitHeight: scBody.implicitHeight + 2 * padding
            ColumnLayout {
                id: scBody
                width: parent.width
                spacing: 0
            }
        }
    }

    ThemeGalleryDialog { id: gallery; parent: Overlay.overlay }
}
