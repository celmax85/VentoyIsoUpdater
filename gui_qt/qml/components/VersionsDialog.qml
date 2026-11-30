import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Every version a source publishes ("Choisir une autre version", "Autre
// version" of the cards). Bound to addIsos.versions. In "pick" mode (from a
// selection being adjusted) a click chooses the version instead of
// downloading it.
ModalPopup {
    id: root
    width: Math.min(560, parent ? parent.width - 48 : 560)
    property bool stableOnly: true
    property bool pickMode: false

    function show(distroId, replaces) {
        pickMode = false
        addIsos.loadVersions(distroId, replaces || "")
        open()
    }
    // target: "selection" (row of the selection being adjusted) or "profile"
    function pick(distroId, target) {
        pickMode = true
        addIsos.pickVersionFor(distroId, target || "selection")
        open()
    }

    contentItem: ColumnLayout {
        spacing: 12
        Accessible.role: Accessible.Dialog
        Accessible.name: title.text
        RowLayout {
            Layout.fillWidth: true
            UiText {
                id: title
                Layout.fillWidth: true
                text: root.pickMode ? qsTr("Quelle version de %1 ?").arg(addIsos.versionsName)
                                    : qsTr("Versions de %1").arg(addIsos.versionsName)
                px: 17
                font.weight: Font.Bold
            }
            IconButton { iconName: "close"; label: qsTr("Fermer"); onClicked: root.close() }
        }
        RowLayout {
            spacing: 10
            Toggle {
                id: stable
                checked: root.stableOnly
                accessibleName: qsTr("Versions stables uniquement")
                onToggled: root.stableOnly = checked
            }
            UiText { text: qsTr("Versions stables uniquement"); color: Theme.muted }
        }
        RowLayout {
            visible: addIsos.versionsState === "loading"
            spacing: 10
            Spinner { size: 16 }
            UiText { text: qsTr("On demande la liste à l'éditeur…"); color: Theme.muted }
        }
        UiText {
            visible: addIsos.versionsState === "done" && list.count === 0
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            color: Theme.muted
            text: qsTr("Aucune version trouvée : l'éditeur ne publie pas sa liste, ou la connexion a échoué.")
        }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(contentHeight, 380)
            clip: true
            spacing: 4
            model: addIsos.versions
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            delegate: Rectangle {
                id: v
                required property int index
                required property var model
                readonly property bool shown: !root.stableOnly || model.stable
                width: ListView.view.width
                height: shown ? row.implicitHeight + 16 : 0
                visible: shown
                radius: 10
                color: index % 2 === 0 ? Theme.surface2 : "transparent"
                RowLayout {
                    id: row
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.leftMargin: 12
                    anchors.rightMargin: 8
                    spacing: 10
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        RowLayout {
                            spacing: 8
                            UiText { text: v.model.version + (v.model.label ? " · " + v.model.label : ""); font.weight: Font.DemiBold }
                            UiText { visible: v.model.isLatest; text: qsTr("dernière"); px: 12; color: Theme.ok; font.weight: Font.DemiBold }
                            UiText { visible: !v.model.stable; text: qsTr("non stable"); px: 12; color: Theme.warn; font.weight: Font.DemiBold }
                        }
                        UiText {
                            Layout.fillWidth: true
                            mono: true
                            px: 11
                            color: Theme.muted
                            elide: Text.ElideMiddle
                            text: v.model.filename + (v.model.sizeBytes > 0 ? "  ·  " + Fmt.size(v.model.sizeBytes) : "")
                        }
                    }
                    UiText { visible: v.model.onDrive && !root.pickMode; text: qsTr("Sur la clé"); px: 13; color: Theme.ok; font.weight: Font.DemiBold }
                    AppButton {
                        visible: root.pickMode
                        implicitHeight: 30
                        kind: "secondary"
                        text: qsTr("Choisir")
                        accessibleName: qsTr("Choisir la version %1").arg(v.model.version)
                        onClicked: { addIsos.pickVersion(v.index); root.close() }
                    }
                    AppButton {
                        visible: !v.model.onDrive && !root.pickMode
                        implicitHeight: 30
                        kind: v.model.state === "" ? "secondary" : "ghost"
                        iconName: v.model.state === "" ? "download" : "check"
                        enabled: v.model.state === "" && addIsos.hasDrive
                        text: v.model.state === "" ? qsTr("Télécharger") : qsTr("Dans la file")
                        onClicked: addIsos.addVersion(v.index)
                    }
                }
            }
        }
    }
}
