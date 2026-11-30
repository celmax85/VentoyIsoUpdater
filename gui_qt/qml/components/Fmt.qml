pragma Singleton
import QtQuick

// Formatting of sizes, dates and durations in the current language
// ("6,2 Go" / "6.2 GB"). Sizes use 1024-based units, like core.format_size.
QtObject {
    readonly property bool en: settings ? settings.language === "en" : false
    readonly property var locale: Qt.locale(en ? "en_US" : "fr_FR")
    property real now: Date.now()      // refreshed every 30 s for relative times

    property Timer _tick: Timer {
        interval: 30000; running: true; repeat: true
        onTriggered: now = Date.now()
    }

    function num(v, decimals) { return Number(v).toLocaleString(locale, "f", decimals) }

    function size(bytes) {
        bytes = Number(bytes) || 0
        var gb = bytes / 1073741824
        if (gb >= 1000) return num(gb / 1024, 1) + (en ? " TB" : " To")
        if (gb >= 1) return num(gb, gb >= 100 ? 0 : 1) + (en ? " GB" : " Go")
        var mb = bytes / 1048576
        return num(Math.max(1, Math.round(mb)), 0) + (en ? " MB" : " Mo")
    }

    function rate(bytesPerSecond) {
        var mb = (Number(bytesPerSecond) || 0) / 1048576
        return num(mb, mb >= 10 ? 0 : 1) + (en ? " MB/s" : " Mo/s")
    }

    function duration(seconds) {
        seconds = Math.max(0, Math.round(Number(seconds) || 0))
        if (seconds < 60) return seconds + " s"
        var m = Math.round(seconds / 60)
        if (m < 60) return m + " min"
        return Math.floor(m / 60) + " h " + (m % 60 < 10 ? "0" : "") + (m % 60)
    }

    function date(ms) {
        if (!ms) return "—"
        return new Date(ms).toLocaleDateString(locale, en ? "MMMM d, yyyy" : "d MMMM yyyy")
    }

    function time(ms) { return new Date(ms).toLocaleTimeString(locale, "HH:mm") }

    function sameDay(a, b) {
        return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate()
    }

    // "à l'instant", "il y a 5 min", "aujourd'hui à 14:18", "hier à 9:02", "12 mars 2026"
    function relative(ms) {
        if (!ms) return ""
        var diff = (now - ms) / 1000
        if (diff < 60) return qsTr("à l'instant")
        if (diff < 3600) return qsTr("il y a %1 min").arg(Math.floor(diff / 60))
        return when(ms)
    }

    function when(ms) {
        if (!ms) return "—"
        var d = new Date(ms), today = new Date(now)
        var yesterday = new Date(now - 86400000)
        if (sameDay(d, today)) return qsTr("aujourd'hui à %1").arg(time(ms))
        if (sameDay(d, yesterday)) return qsTr("hier à %1").arg(time(ms))
        return date(ms)
    }

    // "64 Go", "1 To": the size printed on the packaging
    function nominal(gb) {
        if (!(gb > 0)) return ""
        return gb >= 1000 ? (gb / 1000) + (en ? " TB" : " To") : gb + (en ? " GB" : " Go")
    }

    // Name of a drive row of DriveManager: the user's name, else "Clé SanDisk 64 Go"
    function driveName(d) {
        if (!d) return ""
        if (d.name) return d.name
        var size = nominal(d.nominalGb)
        return [qsTr("Clé"), d.brand || "", size].join(" ").replace(/ +/g, " ").trim()
    }

    function capitalize(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s }
}
