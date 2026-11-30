import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Ctrl K palette (V2-Moments "Recherche partout"): ISOs on the drive,
// systems to add, profiles, drives, actions and settings. Results come
// from `search` (gui_qt/bridge/search.py); ↑ ↓ to move, Entrée to run.
Popup {
    id: root
    signal command(string cmd)     // what only the window can do (page, dialogs)

    modal: true
    focus: true
    width: Math.min(560, parent ? parent.width - 48 : 560)
    padding: 0
    x: Math.round((parent.width - width) / 2)
    y: Math.round(parent.height * 0.14)
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    onOpened: {
        search.query = ""
        search.refresh()
        list.currentIndex = 0
        field.forceActiveFocus()
    }
    onClosed: field.text = ""

    function sectionTitle(s) {
        return s === "iso" ? qsTr("ISO sur la clé")
             : s === "add" ? qsTr("Ajouter")
             : s === "profile" ? qsTr("Profils")
             : s === "drive" ? qsTr("Clés")
             : s === "action" ? qsTr("Actions")
             : qsTr("Réglages")
    }
    function run(index) {
        if (index < 0 || index >= search.results.length) return
        var cmd = search.activate(index)
        close()
        if (cmd !== "") root.command(cmd)
    }

    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, Theme.dark ? 0.5 : 0.28) }
    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.fast }
        NumberAnimation { property: "y"; from: root.parent.height * 0.14 + 6; to: root.parent.height * 0.14; duration: Theme.normal; easing.type: Easing.OutCubic }
    }
    exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: Theme.fast } }

    background: Rectangle {
        radius: 16
        color: Theme.surface
        border.color: Theme.border
    }
    contentItem: ColumnLayout {
        spacing: 0
        Accessible.role: Accessible.Dialog
        Accessible.name: qsTr("Rechercher")
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: 14
            Layout.leftMargin: 16
            Layout.rightMargin: 16
            spacing: 10
            Icon { name: "search"; color: Theme.muted }
            TextField {
                id: field
                Layout.fillWidth: true
                placeholderText: qsTr("Chercher une ISO, une distribution, une action, un réglage…")
                placeholderTextColor: Theme.faint
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fs(16)
                background: null
                padding: 0
                Accessible.name: qsTr("Rechercher")
                Accessible.description: qsTr("%1 résultats").arg(search.results.length)
                selectionColor: Theme.accentsoft
                selectedTextColor: Theme.text
                onTextChanged: { search.query = text; list.currentIndex = 0 }
                Keys.onDownPressed: list.currentIndex = Math.min(list.currentIndex + 1, list.count - 1)
                Keys.onUpPressed: list.currentIndex = Math.max(list.currentIndex - 1, 0)
                Keys.onReturnPressed: root.run(list.currentIndex)
                Keys.onEnterPressed: root.run(list.currentIndex)
            }
            Kbd { text: qsTr("Échap") }
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(contentHeight + 12, root.parent ? root.parent.height * 0.6 : 420)
            Layout.topMargin: 6
            Layout.bottomMargin: 6
            visible: count > 0
            clip: true
            model: search.results
            boundsBehavior: Flickable.StopAtBounds
            highlightMoveDuration: 0
            ScrollBar.vertical: ScrollBar {}
            Accessible.role: Accessible.List
            Accessible.name: qsTr("Résultats")
            section.property: "section"
            section.delegate: UiText {
                required property string section
                width: ListView.view.width
                leftPadding: 18
                topPadding: 10
                bottomPadding: 4
                text: root.sectionTitle(section).toUpperCase()
                px: 11
                font.weight: Font.Bold
                font.letterSpacing: 0.6
                color: Theme.faint
                Accessible.role: Accessible.Heading
            }
            delegate: AbstractButton {
                id: res
                required property var modelData
                required property int index
                readonly property bool sel: ListView.isCurrentItem
                readonly property string title: modelData.section === "drive" ? Fmt.driveName(modelData) : modelData.title
                readonly property string sub: modelData.section === "add"
                    ? [modelData.subtitle, modelData.sizeBytes > 0 ? Fmt.size(modelData.sizeBytes) : ""].filter(function (x) { return x }).join(" · ")
                    : modelData.subtitle
                width: ListView.view.width
                implicitHeight: sub !== "" ? 50 : 40
                hoverEnabled: true
                focusPolicy: Qt.NoFocus
                Accessible.role: Accessible.ListItem
                Accessible.name: title + (sub ? ", " + sub : "") + (modelData.badge ? ", " + modelData.badge : "")
                Accessible.selected: sel
                onHoveredChanged: if (hovered) list.currentIndex = index
                onClicked: root.run(index)
                background: Rectangle {
                    x: 6
                    width: parent.width - 12
                    radius: 10
                    color: res.sel ? Theme.accentsoft : "transparent"
                    border.width: res.sel && field.activeFocus ? 1 : 0
                    border.color: Theme.accentline
                }
                contentItem: RowLayout {
                    spacing: 12
                    Item {
                        Layout.leftMargin: 18
                        width: 28; height: 28
                        DistroLogo {
                            visible: res.modelData.icon === ""
                            anchors.centerIn: parent
                            logo: res.modelData.logo
                            tint: res.modelData.tint || Theme.faint
                            size: 28
                        }
                        Rectangle {
                            visible: res.modelData.icon !== ""
                            anchors.fill: parent
                            radius: 8
                            color: res.sel ? Theme.surface : Theme.surface2
                            Icon { anchors.centerIn: parent; name: res.modelData.icon; size: 15; color: res.sel ? Theme.accent : Theme.muted }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        UiText { Layout.fillWidth: true; text: res.title; px: 14; font.weight: Font.DemiBold; elide: Text.ElideRight }
                        UiText { visible: res.sub !== ""; Layout.fillWidth: true; text: res.sub; px: 12; color: Theme.muted; elide: Text.ElideRight }
                    }
                    Rectangle {
                        visible: res.modelData.badge !== ""
                        implicitHeight: 24
                        implicitWidth: badgeText.implicitWidth + 18
                        radius: 12
                        color: res.modelData.badgeKind === "warn" ? Theme.warnsoft : Theme.oksoft
                        UiText {
                            id: badgeText
                            anchors.centerIn: parent
                            text: res.modelData.badge
                            px: 12
                            font.weight: Font.DemiBold
                            color: res.modelData.badgeKind === "warn" ? Theme.warn : Theme.ok
                        }
                    }
                    Row {
                        visible: res.modelData.shortcut !== ""
                        spacing: 4
                        Repeater {
                            model: res.modelData.shortcut ? res.modelData.shortcut.split(" ") : []
                            delegate: Kbd { required property string modelData; text: modelData }
                        }
                    }
                    Icon {
                        visible: res.modelData.section === "add"
                        name: res.modelData.badgeKind === "manual" ? "external" : "plus"
                        size: 16
                        color: Theme.accent
                    }
                    Item { width: 10; height: 1 }
                }
            }
        }

        UiText {
            visible: list.count === 0
            Layout.fillWidth: true
            Layout.margins: 18
            wrapMode: Text.WordWrap
            text: qsTr("Rien trouvé pour « %1 ».").arg(field.text)
            color: Theme.muted
            px: 13
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: 10
            Layout.leftMargin: 16
            spacing: 14
            Accessible.ignored: true
            Row { spacing: 4; Kbd { text: "↑" } Kbd { text: "↓" } UiText { leftPadding: 4; text: qsTr("se déplacer"); px: 12; color: Theme.faint } }
            Row { spacing: 4; Kbd { text: qsTr("Entrée") } UiText { leftPadding: 4; text: qsTr("ouvrir"); px: 12; color: Theme.faint } }
            Item { Layout.fillWidth: true }
            UiText { text: qsTr("ISO, distributions, actions et réglages"); px: 12; color: Theme.faint }
        }
    }
}
