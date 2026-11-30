import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Sidebar of the mockups (V2-MaCle): logo, drive selector, search, the
// three spaces, profiles, current download, shortcuts / help / about.
// `collapsed` reduces it to icons (button, or automatically on a narrow window).
Rectangle {
    id: root
    property bool collapsed: false
    property bool canToggle: true    // false when the window is too narrow
    property string page: "drive"
    signal navigate(string page)
    signal openSearch()
    signal openAbout()
    signal openShortcuts()
    signal openHelp()
    signal pickDrive(Item anchorItem)
    signal createDrive()
    signal openDownloads(Item anchorItem)
    signal toggleCollapsed()

    readonly property int expandedWidth: 280
    readonly property int collapsedWidth: 72

    implicitWidth: collapsed ? collapsedWidth : expandedWidth
    Behavior on implicitWidth { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }
    color: Theme.side
    clip: true

    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Theme.border }

    readonly property int maxProfiles: 5

    function profileColor(state) {
        return state === "warn" ? Theme.warn : state === "ok" ? Theme.ok : Theme.faint
    }
    // state / counts come from ProfileManager (core.profiles.compare)
    function profileLine(state, missing, outdated, total) {
        if (state === "ok") return qsTr("À jour")
        if (state === "absent") return qsTr("Pas sur cette clé")
        if (state === "warn") {
            var parts = []
            if (missing > 0) parts.push(missing === 1 ? qsTr("1 manquante") : qsTr("%1 manquantes").arg(missing))
            if (outdated > 0) parts.push(outdated === 1 ? qsTr("1 à mettre à jour") : qsTr("%1 à mettre à jour").arg(outdated))
            return parts.join(", ")
        }
        return total === 1 ? qsTr("1 ISO") : qsTr("%1 ISO").arg(total)
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.topMargin: 18
        anchors.bottomMargin: 18
        anchors.leftMargin: 14
        anchors.rightMargin: 15  // 14 + border
        spacing: 18

        // --- logo + collapse -------------------------------------------------
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: root.collapsed ? 0 : 4
            spacing: 10
            visible: !root.collapsed
            Logo { size: 32 }
            UiText {
                Layout.fillWidth: true
                text: "VentoyIsoUpdater"
                px: 15
                font.weight: Font.Bold
                font.letterSpacing: -0.15
            }
            IconButton {
                iconName: "sidebar"
                label: qsTr("Réduire la barre latérale")
                onClicked: root.toggleCollapsed()
            }
        }
        ColumnLayout {
            Layout.alignment: Qt.AlignHCenter
            visible: root.collapsed
            spacing: 10
            Logo { size: 32; Layout.alignment: Qt.AlignHCenter }
            IconButton {
                Layout.alignment: Qt.AlignHCenter
                visible: root.canToggle
                iconName: "sidebar"
                label: qsTr("Agrandir la barre latérale")
                onClicked: root.toggleCollapsed()
            }
        }

        // --- drive selector --------------------------------------------------
        DriveCard {
            id: driveCard
            Layout.fillWidth: true
            collapsed: root.collapsed
            onPickDrive: root.pickDrive(driveCard)
            onCreateDrive: root.createDrive()
        }

        // --- search ------------------------------------------------------------
        AbstractButton {
            id: search
            Layout.fillWidth: true
            implicitHeight: 38
            hoverEnabled: true
            focusPolicy: Qt.StrongFocus
            Accessible.role: Accessible.Button
            Accessible.name: qsTr("Rechercher") + " (Ctrl K)"
            onClicked: root.openSearch()
            background: Rectangle {
                radius: Theme.radiusButton
                color: search.hovered ? Theme.hover : Theme.surface
                border.color: search.visualFocus ? Theme.focus : Theme.border
                border.width: search.visualFocus ? 2 : 1
                Behavior on color { ColorAnimation { duration: Theme.fast } }
            }
            contentItem: Item {
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 12
                    anchors.rightMargin: 10
                    spacing: 10
                    visible: !root.collapsed
                    Icon { name: "search"; size: 16; color: Theme.muted }
                    UiText { Layout.fillWidth: true; text: qsTr("Rechercher"); px: 13; color: Theme.muted }
                    Kbd { text: qsTr("Ctrl K") }
                }
                Icon { anchors.centerIn: parent; visible: root.collapsed; name: "search"; size: 16; color: Theme.muted }
            }
            Tip { text: search.Accessible.name; visible: root.collapsed && search.hovered }
        }

        // --- the three spaces ------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Accessible.role: Accessible.PageTabList
            Accessible.name: qsTr("Navigation principale")
            NavItem {
                Layout.fillWidth: true
                text: qsTr("Ma clé")
                iconName: "usb"
                active: root.page === "drive"
                collapsed: root.collapsed
                badge: drives.hasDrive ? (drives.current.updates || 0) : 0
                badgeLabel: qsTr("%1 mises à jour").arg(badge)
                onClicked: root.navigate("drive")
            }
            NavItem {
                Layout.fillWidth: true
                text: qsTr("Ajouter des ISO")
                iconName: "plus"
                active: root.page === "add"
                collapsed: root.collapsed
                onClicked: root.navigate("add")
            }
            NavItem {
                Layout.fillWidth: true
                text: qsTr("Personnaliser")
                iconName: "brush"
                active: root.page === "customize"
                collapsed: root.collapsed
                onClicked: root.navigate("customize")
            }
            NavItem {  // profiles get a nav icon only when the list can't show
                Layout.fillWidth: true
                visible: root.collapsed
                text: qsTr("Profils")
                iconName: "profiles"
                active: root.page === "profiles"
                collapsed: true
                onClicked: root.navigate("profiles")
            }
        }

        // --- profiles ----------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            visible: !root.collapsed
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 12
                Layout.rightMargin: 12
                Layout.bottomMargin: 6
                UiText {
                    Layout.fillWidth: true
                    text: qsTr("Profils").toUpperCase()
                    px: 12
                    color: Theme.muted
                    font.weight: Font.DemiBold
                    font.letterSpacing: 0.7
                }
                AbstractButton {
                    id: manage
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    Accessible.role: Accessible.Link
                    Accessible.name: qsTr("Gérer") + " " + qsTr("Profils")
                    onClicked: root.navigate("profiles")
                    background: null
                    contentItem: UiText {
                        text: qsTr("Gérer")
                        px: 12
                        color: Theme.accent
                        font.weight: Font.DemiBold
                        font.underline: manage.hovered || manage.visualFocus
                    }
                }
            }
            UiText {
                visible: profiles.count === 0
                Layout.fillWidth: true
                Layout.leftMargin: 12
                Layout.rightMargin: 12
                text: qsTr("Aucun profil pour l'instant")
                px: 12
                color: Theme.faint
            }
            Repeater {
                model: profiles.model
                delegate: AbstractButton {
                    id: prof
                    required property int index
                    required property string profileId
                    required property string name
                    required property string state
                    required property int missing
                    required property int outdated
                    required property int total
                    readonly property string line: root.profileLine(state, missing, outdated, total)
                    visible: index < root.maxProfiles
                    Layout.fillWidth: true
                    implicitHeight: visible ? Math.max(40, profCol.implicitHeight + 8) : 0
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    Accessible.role: Accessible.Button
                    Accessible.name: name + ", " + line
                    onClicked: { profiles.select(profileId); root.navigate("profiles") }
                    background: Rectangle {
                        radius: Theme.radiusButton
                        color: prof.hovered ? Theme.hover : "transparent"
                        border.width: prof.visualFocus ? 2 : 0
                        border.color: Theme.focus
                    }
                    contentItem: Item {
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            spacing: 10
                            Rectangle { width: 8; height: 8; radius: 4; color: root.profileColor(prof.state) }
                            ColumnLayout {
                                id: profCol
                                Layout.fillWidth: true
                                spacing: 0
                                UiText { Layout.fillWidth: true; text: prof.name; px: 13; font.weight: Font.DemiBold }
                                UiText { Layout.fillWidth: true; text: prof.line; px: 12; color: Theme.muted }
                            }
                        }
                    }
                }
            }
            UiText {
                visible: profiles.count > root.maxProfiles
                Layout.leftMargin: 12
                text: qsTr("+ %1 autres").arg(profiles.count - root.maxProfiles)
                px: 12
                color: Theme.muted
            }
        }

        Item { Layout.fillHeight: true }

        // --- bottom: download + help ------------------------------------------
        DownloadCard {
            id: dlCard
            Layout.fillWidth: true
            collapsed: root.collapsed
            onOpenPanel: root.openDownloads(dlCard)
        }
        GridLayout {
            Layout.alignment: root.collapsed ? Qt.AlignHCenter : Qt.AlignLeft
            columns: root.collapsed ? 1 : 3
            columnSpacing: 4
            rowSpacing: 4
            IconButton { size: 36; iconSize: 18; iconName: "keyboard"; label: qsTr("Raccourcis clavier"); onClicked: root.openShortcuts() }
            IconButton { size: 36; iconSize: 18; iconName: "help"; label: qsTr("Aide"); onClicked: root.openHelp() }
            IconButton { size: 36; iconSize: 18; iconName: "info"; label: qsTr("À propos"); onClicked: root.openAbout() }
        }
    }
}
