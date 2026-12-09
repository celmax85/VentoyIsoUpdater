import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Window
import "components"
import "pages"

ApplicationWindow {
    id: win
    width: 1280
    height: 800
    minimumWidth: 720
    minimumHeight: 560
    visible: true
    title: "VentoyIsoUpdater"
    color: Theme.bg
    font.family: Theme.fontFamily
    font.pixelSize: Theme.fs(14)

    // Narrow window -> icons-only sidebar, whatever the saved preference.
    readonly property bool narrow: width < 960
    property string customizeTab: "boot"     // tab of Personnaliser, kept between visits
    readonly property bool sidebarCollapsed: settings.sidebarCollapsed || narrow

    function navigate(page) {
        if (shell.welcome) shell.leaveWelcome(page)
        else shell.page = page
    }

    // --- keyboard shortcuts (SPEC: Accessibilité) -------------------------
    Shortcut { sequence: "Ctrl+K"; onActivated: palette.open() }
    Shortcut { sequence: "Ctrl+N"; onActivated: win.navigate("add") }
    Shortcut { sequence: "Ctrl+R"; onActivated: { win.navigate("drive"); session.check() } }
    Shortcut { sequence: "F5"; onActivated: drives.rescan() }
    // Ctrl 1..9: switch drive (V2-Moments)
    Repeater {
        model: 9
        delegate: Item {
            required property int index
            Shortcut {
                sequence: "Ctrl+" + (index + 1)
                enabled: index < drives.count
                onActivated: { drives.select(index); win.navigate("drive") }
            }
        }
    }
    Shortcut { sequence: "Ctrl+B"; enabled: !win.narrow; onActivated: settings.toggleSidebar() }
    Shortcut { sequence: "?"; context: Qt.ApplicationShortcut; onActivated: shortcuts.open() }

    // --- welcome (no drive yet) ---------------------------------------------
    WelcomePage {
        anchors.fill: parent
        visible: shell.welcome
        onBrowse: shell.leaveWelcome("add")
        onChooseDrive: drives.rescan()
        onCreateDrive: creator.start()
    }

    // --- shell ----------------------------------------------------------------
    RowLayout {
        anchors.fill: parent
        spacing: 0
        visible: !shell.welcome && !shell.starting

        Sidebar {
            id: sidebar
            Layout.fillHeight: true
            Layout.preferredWidth: implicitWidth
            collapsed: win.sidebarCollapsed
            canToggle: !win.narrow
            page: shell.page
            onNavigate: (p) => win.navigate(p)
            onToggleCollapsed: settings.toggleSidebar()
            onOpenSearch: palette.open()
            onOpenAbout: about.open()
            onOpenShortcuts: shortcuts.open()
            onOpenHelp: Qt.openUrlExternally("https://github.com/celmax85/VentoyIsoUpdater#readme")
            onPickDrive: (anchorItem) => {
                var p = anchorItem.mapToItem(Overlay.overlay, 0, anchorItem.height + 6)
                picker.x = win.sidebarCollapsed ? sidebar.width + 8 : p.x
                picker.y = win.sidebarCollapsed ? p.y - anchorItem.height - 6 : p.y
                picker.open()
            }
            onCreateDrive: creator.start()
            onOpenDownloads: (anchorItem) => {
                var p = anchorItem.mapToItem(Overlay.overlay, 0, 0)
                dlPanel.x = sidebar.width + 8
                dlPanel.y = Math.max(8, Math.min(p.y + anchorItem.height - dlPanel.height,
                                                 win.height - dlPanel.height - 8))
                dlPanel.open()
            }
        }

        Item {
            id: content
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true

            Loader {
                id: pageLoader
                width: parent.width
                height: parent.height
                sourceComponent: shell.page === "add" ? addPage
                               : shell.page === "customize" ? customizePage
                               : shell.page === "profiles" ? profilesPage
                               : drivePage
                onLoaded: if (Theme.animations) enterAnim.restart()
            }
            ParallelAnimation {
                id: enterAnim
                NumberAnimation { target: pageLoader; property: "opacity"; from: 0; to: 1; duration: Theme.slow; easing.type: Easing.OutCubic }
                NumberAnimation { target: pageLoader; property: "y"; from: 6; to: 0; duration: Theme.slow; easing.type: Easing.OutCubic }
            }
        }
    }

    Component {
        id: drivePage
        DrivePage {
            onDeleteRequested: (i) => confirmDelete.ask(i)
            onVersionsRequested: (id, path) => versionsDialog.show(id, path)
            onOpenDownloads: { dlPanel.x = sidebar.width + 8; dlPanel.y = win.height - dlPanel.height - 16; dlPanel.open() }
            onAddIsos: win.navigate("add")
            onCreateDrive: creator.start()
        }
    }
    Component {
        id: addPage
        AddPage {
            onOpenVersions: (id) => versionsDialog.show(id, "")
            onOpenDetails: (id) => distroDetail.show(id)
            onOpenSelection: (id) => selectionDialog.show(id)
            onProfileCreated: toast.show("info", qsTr("Profil créé : tu le retrouves dans la barre latérale."))
        }
    }
    Component {
        id: customizePage
        CustomizePage {
            tab: win.customizeTab
            onTabChanged: win.customizeTab = tab
            onOpenShortcuts: shortcuts.open()
        }
    }
    Component {
        id: profilesPage
        ProfilesPage {
            onPickVersion: (id) => versionsDialog.pick(id, "profile")
            onApplyToOtherDrive: {
                var id = profiles.currentId
                creator.start()
                creator.after = "profile"
                creator.profile = id
            }
        }
    }

    // --- "Créer une clé" wizard (full window) ----------------------------------
    Loader {
        anchors.fill: parent
        z: 50
        active: creator.isOpen
        sourceComponent: CreateWizard {
            focus: true
            onOpenDrive: { if (shell.welcome) shell.leaveWelcome("drive"); else win.navigate("drive") }
            onOpenAdd: { if (shell.welcome) shell.leaveWelcome("add"); else win.navigate("add") }
        }
    }

    // --- overlays ---------------------------------------------------------------
    SearchPalette {
        id: palette
        parent: Overlay.overlay
        onCommand: (cmd) => win.runCommand(cmd)
    }
    // commands of the Ctrl K palette that only the window can carry out
    function runCommand(cmd) {
        if (cmd === "page:customize-app") {
            win.customizeTab = "app"
            if (pageLoader.item && pageLoader.item.tab !== undefined) pageLoader.item.tab = "app"
            win.navigate("customize")
        } else if (cmd.indexOf("page:") === 0) {
            win.navigate(cmd.slice(5))
        } else if (cmd === "create") {
            creator.start()
        } else if (cmd === "rename") {
            rename.open()
        } else if (cmd === "downloads") {
            dlPanel.x = sidebar.width + 8; dlPanel.y = win.height - dlPanel.height - 16; dlPanel.open()
        } else if (cmd === "shortcuts") {
            shortcuts.open()
        } else if (cmd === "about") {
            about.open()
        }
    }
    DrivePicker {
        id: picker
        parent: Overlay.overlay
        onCreateDrive: creator.start()
        onRenameDrive: rename.open()
    }
    RenameDialog { id: rename; parent: Overlay.overlay }
    DownloadsPanel { id: dlPanel; parent: Overlay.overlay }
    ConfirmDeleteDialog { id: confirmDelete; parent: Overlay.overlay }
    CleanupDialog { parent: Overlay.overlay }
    SpaceDialog { parent: Overlay.overlay }
    VersionsDialog { id: versionsDialog; parent: Overlay.overlay }
    DistroDetailDialog { id: distroDetail; parent: Overlay.overlay }
    SelectionDialog {
        id: selectionDialog
        parent: Overlay.overlay
        onPickVersion: (id) => versionsDialog.pick(id, "selection")
        onProfileCreated: toast.show("info", qsTr("Profil créé : tu le retrouves dans la barre latérale."))
    }
    Toast { id: toast; parent: Overlay.overlay }
    Connections {
        target: addIsos
        function onMessage(kind, text) {
            if (text === "nodrive") toast.show(kind, qsTr("Branche une clé Ventoy pour y ajouter des ISO."))
            else if (text.indexOf("unavailable:") === 0)
                toast.show(kind, qsTr("Impossible de trouver la dernière version de %1. Vérifie ta connexion.").arg(text.slice(12)))
        }
    }
    Connections {
        target: session
        function onMessage(kind, text) {
            if (text.indexOf("layout:") === 0) {
                var n = text.split(":")
                toast.show(kind, n[2] !== "0"
                           ? qsTr("%1 fichiers rangés, %2 n'ont pas pu être déplacés.").arg(n[1]).arg(n[2])
                           : qsTr("Clé mise à jour : %1 fichiers rangés, %2 dossiers inutiles supprimés.")
                             .arg(n[1]).arg(n[3] || "0"))
            } else toast.show(kind, qsTr("Impossible de supprimer %1.").arg(text))
        }
    }
    Connections {
        target: profiles
        function onMessage(kind, key) {
            var texts = {
                "import": qsTr("Ce fichier n'est pas un profil .ventoyprofile valide."),
                "export": qsTr("Impossible d'exporter le profil.")
            }
            if (key.indexOf("imported:") === 0) toast.show(kind, qsTr("Profil importé : %1").arg(key.slice(9)))
            else if (key.indexOf("exported:") === 0) toast.show(kind, qsTr("Profil exporté : %1").arg(key.slice(9)))
            else if (key.indexOf("unavailable:") === 0) toast.show(kind, qsTr("%1 : cette version n'est pas disponible au téléchargement.").arg(key.slice(12)))
            else toast.show(kind, texts[key] || key)
        }
    }
    Connections {
        target: themeEditor
        function onMessage(kind, key) {
            var texts = {
                "saved": qsTr("Thème enregistré sur la clé. L'ancienne version de chaque fichier remplacé est gardée en .bak."),
                "imported": qsTr("Thème importé. Vérifie l'aperçu puis enregistre-le sur la clé."),
                "preset": qsTr("Thème appliqué dans l'éditeur. Ajuste-le si tu veux, puis enregistre-le sur la clé."),
                "save": qsTr("Impossible d'enregistrer le thème sur la clé."),
                "zip": qsTr("Ce fichier n'est pas un thème GRUB valide (pas de theme.txt, ou chemins dangereux)."),
                "export": qsTr("Impossible d'exporter le thème."),
                "image": qsTr("Impossible de lire cette image."),
                "png": qsTr("Seules les images PNG sont acceptées ici."),
                "noimage": qsTr("Cet élément n'utilise pas d'image."),
                "ttf": qsTr("Glisse une police .ttf ou .otf."),
                "mkfont": qsTr("Conversion impossible : grub-mkfont est introuvable ou a échoué."),
                "create": qsTr("Impossible de créer le thème de départ (hors ligne ?).")
            }
            if (key.indexOf("exported:") === 0) toast.show(kind, qsTr("Thème exporté (%1 fichiers).").arg(key.slice(9)))
            else if (key.indexOf("defaults:") === 0)
                toast.show(kind, qsTr("%1 images par défaut ajoutées. Vérifie l'aperçu puis enregistre sur la clé.").arg(key.slice(9)))
            else toast.show(kind, texts[key] || key)
        }
    }
    AboutDialog { id: about; parent: Overlay.overlay }

    Popup {
        id: shortcuts
        parent: Overlay.overlay
        modal: true
        focus: true
        width: 380
        padding: 20
        x: Math.round((parent.width - width) / 2)
        y: Math.round((parent.height - height) / 2)
        Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, Theme.dark ? 0.5 : 0.28) }
        background: Rectangle { radius: 16; color: Theme.surface; border.color: Theme.border }
        contentItem: ColumnLayout {
            spacing: 12
            Accessible.role: Accessible.Dialog
            Accessible.name: qsTr("Raccourcis clavier")
            UiText { text: qsTr("Raccourcis clavier"); px: 16; font.weight: Font.Bold }
            Repeater {
                model: [
                    { keys: "Ctrl K", label: qsTr("Rechercher") },
                    { keys: "Ctrl R", label: qsTr("Vérifier les mises à jour") },
                    { keys: "Ctrl N", label: qsTr("Ajouter des ISO") },
                    { keys: "Ctrl 1 – 9", label: qsTr("Changer de clé") },
                    { keys: "Ctrl B", label: qsTr("Réduire la barre latérale") },
                    { keys: "F5", label: qsTr("Rechercher les clés") },
                    { keys: "?", label: qsTr("Liste des raccourcis") }
                ]
                delegate: RowLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    UiText { Layout.fillWidth: true; text: modelData.label; color: Theme.muted }
                    Kbd { text: modelData.keys }
                }
            }
        }
    }
}
