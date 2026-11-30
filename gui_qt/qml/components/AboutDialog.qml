import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// "À propos" of V2-Moments.
Popup {
    id: root
    modal: true
    focus: true
    width: 340
    padding: 24
    x: Math.round((parent.width - width) / 2)
    y: Math.round((parent.height - height) / 2)
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, Theme.dark ? 0.5 : 0.28) }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.normal } }
    exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: Theme.fast } }

    background: Rectangle { radius: 16; color: Theme.surface; border.color: Theme.border }

    contentItem: ColumnLayout {
        spacing: 10
        Accessible.role: Accessible.Dialog
        Accessible.name: qsTr("À propos")
        Logo { size: 72; Layout.alignment: Qt.AlignHCenter }
        UiText { Layout.alignment: Qt.AlignHCenter; text: "VentoyIsoUpdater"; px: 18; font.weight: Font.Bold }
        UiText {
            Layout.alignment: Qt.AlignHCenter
            text: qsTr("Version %1 · Licence libre").arg(appVersion)
            px: 13
            color: Theme.muted
        }
        UiText {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: qsTr("Garde tes clés Ventoy à jour, simplement.")
            px: 13
            color: Theme.muted
            lineHeight: 1.25
        }
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: 6
            spacing: 8
            AppButton {
                implicitHeight: 32
                text: "GitHub"
                iconName: "external"
                onClicked: Qt.openUrlExternally("https://github.com/celmax85/VentoyIsoUpdater")
            }
            AppButton {
                implicitHeight: 32
                kind: "ghost"
                text: qsTr("Signaler un souci")
                onClicked: Qt.openUrlExternally("https://github.com/celmax85/VentoyIsoUpdater/issues")
            }
        }
    }
}
