import QtQuick

// Débutant / Intermédiaire / Avancé (V2-Ajouter)
Rectangle {
    id: root
    property string level: ""
    readonly property var spec: ({
        "beginner": [qsTr("Débutant"), Theme.ok, Theme.oksoft],
        "intermediate": [qsTr("Intermédiaire"), Theme.warn, Theme.warnsoft],
        "advanced": [qsTr("Avancé"), Theme.danger, Theme.dangersoft]
    })
    readonly property var cur: spec[level] || null
    visible: cur !== null
    implicitHeight: 24
    implicitWidth: label.implicitWidth + 18
    radius: 12
    color: cur ? cur[2] : "transparent"
    Accessible.role: Accessible.StaticText
    Accessible.name: cur ? qsTr("Niveau : %1").arg(cur[0]) : ""
    UiText {
        id: label
        anchors.centerIn: parent
        text: root.cur ? root.cur[0] : ""
        px: 12
        font.weight: Font.DemiBold
        color: root.cur ? root.cur[1] : Theme.muted
    }
}
