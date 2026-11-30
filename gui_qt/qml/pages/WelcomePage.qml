import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

// V2-Accueil: first launch, no drive plugged in.
Rectangle {
    id: root
    color: Theme.bg
    signal createDrive()
    signal browse()
    signal chooseDrive()

    // logo + name, top left
    RowLayout {
        x: 28; y: 24
        spacing: 10
        Logo { size: 32 }
        UiText { text: "VentoyIsoUpdater"; px: 15; font.weight: Font.Bold }
    }

    Flickable {
        anchors.fill: parent
        contentHeight: Math.max(height, main.implicitHeight + 120)
        boundsBehavior: Flickable.StopAtBounds
        clip: true

        ColumnLayout {
            id: main
            width: Math.min(parent.width - 64, 840)
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.max(80, (parent.height - implicitHeight) / 2 + 20)
            spacing: 28

            // illustration (SVG of the mockup, drawn with theme colours)
            Item {
                id: art
                Layout.alignment: Qt.AlignHCenter
                implicitWidth: 180; implicitHeight: 140
                opacity: 0
                Component.onCompleted: opacity = 1
                Behavior on opacity { NumberAnimation { duration: Theme.slow } }
                Rectangle { x: 20; y: 100; width: 140; height: 8; radius: 4; color: Theme.surface2 }
                Rectangle { x: 62; y: 22; width: 56; height: 24; radius: 4; color: Theme.surface; border.color: Theme.border; border.width: 2 }
                Rectangle { x: 74; y: 29; width: 8; height: 8; radius: 1.5; color: Theme.border }
                Rectangle { x: 98; y: 29; width: 8; height: 8; radius: 1.5; color: Theme.border }
                Rectangle { x: 52; y: 44; width: 76; height: 60; radius: 14; color: Theme.accentbg }
                Rectangle { x: 66; y: 58; width: 48; height: 6; radius: 3; color: Theme.onaccent; opacity: 0.5 }
                Rectangle { x: 66; y: 70; width: 32; height: 6; radius: 3; color: Theme.onaccent; opacity: 0.35 }
                Rectangle { x: 134; y: 30; width: 12; height: 12; radius: 6; color: Theme.warn; opacity: 0.8 }
                Rectangle { x: 30; y: 54; width: 8; height: 8; radius: 4; color: Theme.accent; opacity: 0.6 }
                Rectangle { x: 147; y: 75; width: 6; height: 6; radius: 3; color: Theme.accent; opacity: 0.5 }
            }

            ColumnLayout {
                Layout.alignment: Qt.AlignHCenter
                Layout.maximumWidth: 620
                spacing: 10
                UiText {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    text: qsTr("Une seule clé USB pour démarrer tous tes systèmes")
                    px: 32
                    font.weight: Font.Bold
                    font.letterSpacing: -0.64
                    Accessible.role: Accessible.Heading
                    Accessible.name: text
                    Accessible.ignored: false
                }
                UiText {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    text: qsTr("VentoyIsoUpdater remplit ta clé avec les systèmes que tu veux (Linux, Windows, outils de dépannage) et les garde à jour tout seul.")
                    px: 16
                    color: Theme.muted
                    lineHeight: 1.35
                }
            }

            Flow {
                id: choices
                Layout.fillWidth: true
                Layout.maximumWidth: 816
                Layout.alignment: Qt.AlignHCenter
                spacing: 16
                readonly property int cardWidth: width >= 816 ? 400 : Math.min(400, width)
                readonly property real cardHeight: Math.max(haveCard.implicitHeight, createCard.implicitHeight)
                leftPadding: Math.max(0, (width - (width >= 816 ? 816 : cardWidth)) / 2)

                ChoiceCard {
                    id: haveCard
                    width: choices.cardWidth
                    height: choices.cardHeight
                    primary: true
                    iconName: "usb"
                    title: qsTr("J'ai déjà une clé Ventoy")
                    body: qsTr("Branche-la : on vérifie ce qu'il y a dessus et ce qui peut être mis à jour.")
                    waiting: true
                    actionText: qsTr("Choisir une clé")
                    onActivated: root.chooseDrive()
                }
                ChoiceCard {
                    id: createCard
                    width: choices.cardWidth
                    height: choices.cardHeight
                    iconName: "plusCircle"
                    title: qsTr("Créer une clé Ventoy")
                    body: qsTr("On prépare une clé USB en 3 étapes. Attention, son contenu actuel sera effacé.")
                    actionText: qsTr("Commencer")
                    onActivated: root.createDrive()
                }
            }

            Row {
                Layout.alignment: Qt.AlignHCenter
                spacing: 20
                LinkText { text: qsTr("Parcourir les ISO sans clé"); onActivated: root.browse() }
                LinkText {
                    text: qsTr("C'est quoi Ventoy ?")
                    onActivated: Qt.openUrlExternally(settings.language === "en"
                        ? "https://www.ventoy.net/en/index.html" : "https://www.ventoy.net/fr/index.html")
                }
            }
        }
    }

    component LinkText: AbstractButton {
        id: link
        signal activated()
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.role: Accessible.Link
        Accessible.name: text
        onClicked: activated()
        background: null
        contentItem: UiText {
            text: link.text
            color: Theme.accent
            font.weight: Font.DemiBold
            font.underline: link.hovered || link.visualFocus
        }
    }

    component ChoiceCard: AbstractButton {
        id: card
        property bool primary: false
        property string iconName: ""
        property string title: ""
        property string body: ""
        property bool waiting: false
        property string actionText: ""
        signal activated()

        implicitHeight: cardCol.implicitHeight + 48
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.role: Accessible.Button
        Accessible.name: title
        Accessible.description: body
        onClicked: activated()
        transform: Translate { y: card.hovered ? -2 : 0; Behavior on y { NumberAnimation { duration: Theme.normal } } }

        background: Rectangle {
            radius: Theme.radiusLarge
            color: Theme.surface
            border.width: card.visualFocus ? 2 : 1
            border.color: card.visualFocus ? Theme.focus
                        : (card.primary || card.hovered) ? Theme.accentline : Theme.border
            Behavior on border.color { ColorAnimation { duration: Theme.fast } }
        }
        contentItem: Item {
            ColumnLayout {
                id: cardCol
                anchors.fill: parent
                anchors.margins: 24
                spacing: 14
                Rectangle {
                    width: 48; height: 48; radius: 14
                    color: card.primary ? Theme.accentsoft : Theme.surface2
                    Icon { anchors.centerIn: parent; name: card.iconName; size: 24; color: card.primary ? Theme.accent : Theme.muted }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    UiText { Layout.fillWidth: true; text: card.title; px: 18; font.weight: Font.Bold }
                    UiText {
                        Layout.fillWidth: true
                        text: card.body
                        color: Theme.muted
                        wrapMode: Text.WordWrap
                        lineHeight: 1.25
                    }
                }
                RowLayout {
                    visible: card.waiting
                    spacing: 10
                    Item {
                        width: 10; height: 10
                        Rectangle {  // pulse ring (CSS box-shadow pulse of the mockup)
                            id: ring
                            property real s: 10
                            anchors.centerIn: parent
                            width: s; height: s; radius: s / 2
                            color: "transparent"
                            border.color: Theme.accentbg
                            border.width: 2
                            opacity: 0
                            visible: Theme.animations
                            SequentialAnimation on s {
                                running: Theme.animations && card.waiting
                                loops: Animation.Infinite
                                NumberAnimation { from: 10; to: 38; duration: 1540; easing.type: Easing.OutCubic }
                                PauseAnimation { duration: 660 }
                            }
                            SequentialAnimation on opacity {
                                running: Theme.animations && card.waiting
                                loops: Animation.Infinite
                                NumberAnimation { from: 0.6; to: 0; duration: 1540; easing.type: Easing.OutCubic }
                                PauseAnimation { duration: 660 }
                            }
                        }
                        Rectangle { anchors.fill: parent; radius: 5; color: Theme.accentbg }
                    }
                    UiText { text: qsTr("En attente d'une clé…"); px: 13; color: Theme.accent; font.weight: Font.DemiBold }
                }
                Item { Layout.fillHeight: true }
                Rectangle {
                    implicitHeight: 44
                    implicitWidth: actionLabel.implicitWidth + 36
                    radius: 12
                    color: card.primary ? Theme.accentbg : Theme.surface2
                    UiText {
                        id: actionLabel
                        anchors.centerIn: parent
                        text: card.actionText
                        px: 15
                        font.weight: Font.DemiBold
                        color: card.primary ? Theme.onaccent : Theme.text
                    }
                }
            }
        }
    }
}
