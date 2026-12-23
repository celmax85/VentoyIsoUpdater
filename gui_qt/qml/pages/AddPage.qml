import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

// V2-Ajouter: what do you want to do -> simple cards, ready-made selections,
// search, and the full catalogue. Everything comes from `addIsos`
// (data/distros.json + the current drive + the download queue).
Item {
    id: page
    property string view: "needs"          // needs | catalog
    onViewChanged: flick.contentY = 0
    signal openVersions(string distroId)
    signal openDetails(string distroId)
    signal openSelection(string selectionId)
    signal profileCreated()
    readonly property bool searching: addIsos.query.trim() !== ""
    // versions are only asked to the publishers while this page is shown
    Component.onCompleted: addIsos.active = true
    Component.onDestruction: addIsos.active = false

    // minimum widths grow with the text size (Personnaliser → Taille du texte)
    function columnsFor(width, minWidth) {
        var m = minWidth * Math.max(1, Theme.textFactor * 0.92)
        return Math.max(1, Math.floor((width + 10) / (m + 10)))
    }
    // equal columns: every cell gets the same width whatever its content
    function cellWidth(grid) { return Math.floor((col.width - (grid.columns - 1) * grid.columnSpacing) / grid.columns) }
    function label(o, key) { return Fmt.en ? o[key + "En"] : o[key + "Fr"] }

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
            spacing: 22

            // --- header + search ----------------------------------------------------
            RowLayout {
                Layout.fillWidth: true
                spacing: 16
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    UiText { text: qsTr("Ajouter des ISO"); px: 26; font.weight: Font.Bold }
                    UiText {
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        color: Theme.muted
                        text: qsTr("Dis-nous ce que tu veux faire, on te propose les bons systèmes.")
                    }
                }
                Rectangle {
                    Layout.preferredWidth: Math.min(340, col.width * 0.42)
                    implicitHeight: 40
                    radius: Theme.radiusButton
                    color: Theme.surface
                    border.width: search.activeFocus ? 2 : 1
                    border.color: search.activeFocus ? Theme.focus : Theme.border
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 6
                        spacing: 8
                        Icon { name: "search"; size: 16; color: Theme.muted }
                        TextField {
                            id: search
                            Layout.fillWidth: true
                            background: null
                            color: Theme.text
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fs(14)
                            placeholderText: qsTr("Rechercher parmi %1 distributions").arg(addIsos.distroCount)
                            placeholderTextColor: Theme.faint
                            selectionColor: Theme.accentsoft
                            selectedTextColor: Theme.text
                            text: addIsos.query
                            Accessible.name: qsTr("Rechercher une distribution")
                            onTextEdited: addIsos.query = text
                            Keys.onEscapePressed: addIsos.query = ""
                        }
                        IconButton {
                            visible: search.text !== ""
                            size: 28
                            iconName: "close"
                            label: qsTr("Effacer la recherche")
                            onClicked: addIsos.query = ""
                        }
                    }
                }
            }

            // --- suggestions / full catalogue ----------------------------------------------
            Segmented {
                visible: !page.searching
                accessibleName: qsTr("Affichage")
                value: page.view
                itemHeight: 34
                options: [
                    { value: "needs", label: qsTr("Suggestions") },
                    { value: "catalog", label: qsTr("Tout le catalogue · %1").arg(addIsos.distroCount) }
                ]
                onPicked: (v) => page.view = v
            }

            // --- no drive ----------------------------------------------------------------
            Rectangle {
                Layout.fillWidth: true
                visible: !addIsos.hasDrive
                implicitHeight: noDrive.implicitHeight + 28
                radius: 14
                color: Theme.accentsoft
                border.color: Theme.accentline
                RowLayout {
                    id: noDrive
                    anchors.fill: parent
                    anchors.margins: 14
                    spacing: 12
                    Icon { name: "usb"; size: 20; color: Theme.accent }
                    UiText {
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        text: qsTr("Tu peux parcourir le catalogue. Branche une clé Ventoy pour y ajouter des ISO.")
                    }
                }
            }

            // --- search results -------------------------------------------------------
            ColumnLayout {
                Layout.fillWidth: true
                visible: page.searching
                spacing: 10
                UiText {
                    text: addIsos.results.count === 0 ? qsTr("Aucune distribution ne correspond à « %1 ».").arg(addIsos.query)
                        : addIsos.results.count === 1 ? qsTr("1 résultat") : qsTr("%1 résultats").arg(addIsos.results.count)
                    px: 16
                    font.weight: Font.Bold
                }
                GridLayout {
                    id: grid1
                    Layout.fillWidth: true
                    columns: page.columnsFor(col.width, 300)
                    columnSpacing: 10
                    rowSpacing: 10
                    Repeater {
                        model: addIsos.results
                        delegate: DistroCard {
                            Layout.preferredWidth: page.cellWidth(grid1)
                            Layout.alignment: Qt.AlignTop
                            onVersionsRequested: (id) => page.openVersions(id)
                            onDetailsRequested: (id) => page.openDetails(id)
                        }
                    }
                }
            }

            // --- needs ---------------------------------------------------------------------
            GridLayout {
                id: grid2
                Layout.fillWidth: true
                visible: !page.searching && page.view === "needs"
                columns: page.columnsFor(col.width, 180)
                columnSpacing: 10
                rowSpacing: 10
                Accessible.role: Accessible.Grouping
                Accessible.name: qsTr("Que veux-tu faire ?")
                Repeater {
                    model: addIsos.needs
                    delegate: AbstractButton {
                        id: need
                        required property var modelData
                        readonly property bool on: addIsos.need === modelData.id
                        Layout.preferredWidth: page.cellWidth(grid2)
                        Layout.fillHeight: true
                        implicitHeight: needCol.implicitHeight + 2 * padding
                        hoverEnabled: true
                        focusPolicy: Qt.StrongFocus
                        checkable: true
                        checked: on
                        Accessible.role: Accessible.RadioButton
                        Accessible.name: page.label(modelData, "label") + ". " + page.label(modelData, "sub")
                        onClicked: addIsos.need = modelData.id
                        padding: 14
                        background: Rectangle {
                            radius: 14
                            color: need.on ? Theme.accentsoft : (need.hovered ? Theme.hover : Theme.surface)
                            border.width: need.visualFocus || need.on ? 2 : 1
                            border.color: need.visualFocus ? Theme.focus : (need.on ? Theme.accent : Theme.border)
                            Behavior on color { ColorAnimation { duration: Theme.fast } }
                        }
                        contentItem: ColumnLayout {
                            id: needCol
                            spacing: 8
                            Rectangle {
                                width: 38; height: 38; radius: 10
                                color: need.on ? Theme.accentbg : Theme.surface2
                                Icon { anchors.centerIn: parent; name: need.modelData.icon; size: 20; color: need.on ? Theme.onaccent : Theme.muted }
                            }
                            UiText { Layout.fillWidth: true; text: page.label(need.modelData, "label"); font.weight: Font.Bold }
                            UiText {
                                Layout.fillWidth: true
                                text: page.label(need.modelData, "sub")
                                px: 12
                                color: Theme.muted
                                wrapMode: Text.WordWrap
                            }
                            Item { Layout.fillHeight: true }
                        }
                    }
                }
            }

            // --- suggestions for the need -------------------------------------------
            ColumnLayout {
                Layout.fillWidth: true
                visible: !page.searching && page.view === "needs"
                spacing: 10
                UiText {
                    px: 16
                    font.weight: Font.Bold
                    text: {
                        var n = addIsos.needs.find(function (x) { return x.id === addIsos.need })
                        return n ? qsTr("%1 : nos suggestions").arg(page.label(n, "label")) : ""
                    }
                }
                GridLayout {
                    id: grid3
                    Layout.fillWidth: true
                    columns: page.columnsFor(col.width, 300)
                    columnSpacing: 10
                    rowSpacing: 10
                    Repeater {
                        model: addIsos.suggestions
                        delegate: DistroCard {
                            Layout.preferredWidth: page.cellWidth(grid3)
                            Layout.fillHeight: true
                            onVersionsRequested: (id) => page.openVersions(id)
                            onDetailsRequested: (id) => page.openDetails(id)
                        }
                    }
                }
            }

            // --- ready-made selections ----------------------------------------------
            ColumnLayout {
                Layout.fillWidth: true
                visible: !page.searching && page.view === "needs"
                spacing: 10
                RowLayout {
                    Layout.fillWidth: true
                    UiText { Layout.fillWidth: true; text: qsTr("Sélections prêtes"); px: 16; font.weight: Font.Bold }
                    AppButton {
                        kind: "ghost"
                        implicitHeight: 30
                        text: qsTr("Créer un profil à partir d'une sélection")
                        onClicked: selMenu.open()
                        Menu {
                            id: selMenu
                            y: parent.height
                            Repeater {
                                model: addIsos.selections
                                delegate: MenuItem {
                                    required property var modelData
                                    text: page.label(modelData, "label")
                                    onTriggered: {
                                        addIsos.profileFromSelection(modelData.id)
                                        page.profileCreated()
                                    }
                                }
                            }
                        }
                    }
                }
                GridLayout {
                    id: grid4
                    Layout.fillWidth: true
                    columns: page.columnsFor(col.width, 240)
                    columnSpacing: 10
                    rowSpacing: 10
                    Repeater {
                        model: addIsos.selections
                        delegate: Rectangle {
                            id: sel
                            required property var modelData
                            Layout.preferredWidth: page.cellWidth(grid4)
                            Layout.fillHeight: true
                            implicitHeight: selRow.implicitHeight + 28
                            radius: 14
                            color: Theme.surface
                            border.color: Theme.border
                            RowLayout {
                                id: selRow
                                anchors.fill: parent
                                anchors.margins: 14
                                spacing: 12
                                Rectangle {
                                    Layout.alignment: Qt.AlignTop
                                    width: 38; height: 38; radius: 10
                                    color: Theme.accentsoft
                                    Icon { anchors.centerIn: parent; name: sel.modelData.icon; size: 20; color: Theme.accent }
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                    spacing: 3
                                    UiText { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: page.label(sel.modelData, "label"); font.weight: Font.Bold }
                                    UiText { Layout.fillWidth: true; text: sel.modelData.names; px: 12; color: Theme.muted; wrapMode: Text.WordWrap }
                                    UiText {
                                        px: 12
                                        font.weight: Font.DemiBold
                                        text: qsTr("%1 ISO · %2").arg(sel.modelData.count).arg(Fmt.size(sel.modelData.sizeBytes))
                                              + (sel.modelData.missing < sel.modelData.count && sel.modelData.missing > 0
                                                 ? " · " + qsTr("%1 à ajouter").arg(sel.modelData.missing) : "")
                                    }
                                    AppButton {
                                        Layout.topMargin: 4
                                        Layout.maximumWidth: parent.width
                                        kind: "ghost"
                                        implicitHeight: 28
                                        iconName: "sliders"
                                        text: qsTr("Choisir les versions")
                                        accessibleName: qsTr("Choisir les ISO et les versions de %1").arg(page.label(sel.modelData, "label"))
                                        onClicked: page.openSelection(sel.modelData.id)
                                    }
                                }
                                IconButton {
                                    Layout.alignment: Qt.AlignTop
                                    size: 34
                                    iconName: sel.modelData.missing === 0 ? "check" : "plusCircle"
                                    iconColor: sel.modelData.missing === 0 ? Theme.ok : Theme.accent
                                    enabled: addIsos.hasDrive && sel.modelData.missing > 0
                                    label: sel.modelData.missing === 0 ? qsTr("Toute la sélection est sur la clé")
                                                                       : qsTr("Ajouter la sélection %1").arg(page.label(sel.modelData, "label"))
                                    onClicked: addIsos.addSelection(sel.modelData.id)
                                }
                            }
                        }
                    }
                }
            }

            // --- full catalogue ------------------------------------------------------------
            ColumnLayout {
                Layout.fillWidth: true
                visible: !page.searching && page.view === "catalog"
                spacing: 14
                Flow {
                    Layout.fillWidth: true
                    spacing: 12
                    Segmented {
                        accessibleName: qsTr("Catégorie")
                        value: addIsos.category
                        itemHeight: 30
                        options: [
                            { value: "", label: qsTr("Tout") },
                            { value: "linux", label: qsTr("Linux") },
                            { value: "windows", label: qsTr("Windows") },
                            { value: "tools", label: qsTr("Outils") },
                            { value: "server", label: qsTr("Serveur") },
                            { value: "security", label: qsTr("Sécurité") },
                            { value: "gaming", label: qsTr("Jeux") },
                            { value: "bsd", label: qsTr("BSD") }
                        ]
                        onPicked: (v) => addIsos.category = v
                    }
                    Segmented {
                        accessibleName: qsTr("Architecture")
                        value: addIsos.arch
                        itemHeight: 30
                        options: [ { value: "amd64", label: "x86_64" }, { value: "arm64", label: "ARM64" } ]
                        onPicked: (v) => addIsos.arch = v
                    }
                }
                UiText {
                    color: Theme.muted
                    px: 13
                    text: addIsos.catalogModel.count === 0
                          ? qsTr("Aucune distribution de cette catégorie pour cette architecture.")
                          : qsTr("%1 distributions").arg(addIsos.catalogModel.count)
                }
                GridLayout {
                    id: grid5
                    Layout.fillWidth: true
                    columns: page.columnsFor(col.width, 340)
                    columnSpacing: 10
                    rowSpacing: 10
                    Repeater {
                        model: addIsos.catalogModel
                        delegate: DistroCard {
                            Layout.preferredWidth: page.cellWidth(grid5)
                            Layout.fillHeight: true
                            compact: true
                            onVersionsRequested: (id) => page.openVersions(id)
                            onDetailsRequested: (id) => page.openDetails(id)
                        }
                    }
                }
            }
        }
    }
}
