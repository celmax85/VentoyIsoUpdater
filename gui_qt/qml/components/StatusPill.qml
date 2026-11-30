import QtQuick

// Status of an ISO: Mise à jour / À jour / À vérifier / Non reconnue / Erreur / Vérification…
Rectangle {
    id: root
    property string status: "unknown"

    readonly property var spec: ({
        "outdated": [qsTr("Mise à jour"), Theme.warn, Theme.warnsoft],
        "ok":       [qsTr("À jour"), Theme.ok, Theme.oksoft],
        "superseded": [qsTr("Ancienne version"), Theme.muted, Theme.surface2],
        "manual":   [qsTr("À vérifier"), Theme.muted, Theme.surface2],
        "unknown":  [qsTr("Non reconnue"), Theme.faint, Theme.surface2],
        "error":    [qsTr("Erreur"), Theme.danger, Theme.dangersoft],
        "checking": [qsTr("Vérification…"), Theme.accent, Theme.accentsoft]
    })
    readonly property var cur: spec[status] || spec["unknown"]

    implicitHeight: 26
    implicitWidth: row.implicitWidth + 20
    radius: 13
    color: cur[2]
    Accessible.role: Accessible.StaticText
    Accessible.name: cur[0]

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 6
        Spinner { visible: root.status === "checking"; size: 11; color: root.cur[1]; anchors.verticalCenter: parent.verticalCenter }
        UiText {
            text: root.cur[0]
            px: 12
            color: root.cur[1]
            font.weight: Font.DemiBold
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
