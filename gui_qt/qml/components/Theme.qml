pragma Singleton
import QtQuick

// Design tokens of docs/refonte-ui/SPEC.md (copied from the mockups).
// `dark` follows the system when the appearance is "system".
QtObject {
    id: theme

    readonly property string appearance: settings ? settings.appearance : "system"
    readonly property bool systemDark: Application.styleHints.colorScheme === Qt.ColorScheme.Dark
    readonly property bool dark: appearance === "dark" || (appearance === "system" && systemDark)

    function pick(light, darkValue) { return dark ? darkValue : light }

    // --- colours -----------------------------------------------------------
    readonly property color bg:          pick("#f6f7f9", "#111317")
    readonly property color side:        pick("#eef0f3", "#16191e")
    readonly property color surface:     pick("#ffffff", "#1b1f25")
    readonly property color surface2:    pick("#f2f4f7", "#222730")
    readonly property color border:      pick("#dde1e7", "#2a2f38")
    readonly property color text:        pick("#15181d", "#e7e9ed")
    readonly property color muted:       pick("#59626e", "#9ba3ae")
    readonly property color faint:       pick("#5f6874", "#8f97a2")
    readonly property color accent:      pick("#0f766e", "#2dd4bf")
    readonly property color accentbg:    pick("#0f766e", "#14b8a6")
    readonly property color onaccent:    pick("#ffffff", "#04201d")
    readonly property color accentsoft:  pick("#e0f2ef", "#12302d")
    readonly property color accentline:  pick("#9fd8cf", "#1f5a53")
    readonly property color ok:          pick("#16723d", "#5fd08a")
    readonly property color oksoft:      pick("#e4f4ea", "#16271c")
    readonly property color okline:      pick("#b5dfc4", "#24432f")
    readonly property color warn:        pick("#9a5300", "#f0a24b")
    readonly property color warnsoft:    pick("#fdf0dc", "#2a2016")
    readonly property color warnline:    pick("#f1cf9b", "#4a3519")
    readonly property color danger:      pick("#b42318", "#ff8a80")
    readonly property color dangersoft:  pick("#fdeceb", "#2a1616")
    readonly property color dangerline:  pick("#f3b8b3", "#5a2622")
    readonly property color hover:       pick("#e9ecf0", "#232831")
    readonly property color grub:        "#0c1220"
    readonly property color shadow:      pick(Qt.rgba(16/255, 24/255, 40/255, 0.06), "transparent")
    readonly property color focus:       accent

    // --- type --------------------------------------------------------------
    readonly property string fontFamily: "Inter"
    readonly property string monoFamily: "JetBrains Mono"
    readonly property real textFactor: settings ? settings.textFactor : 1.0
    function fs(px) { return Math.round(px * textFactor) }

    // --- shape -------------------------------------------------------------
    readonly property int radiusButton: 10
    readonly property int radiusSmall: 8
    readonly property int radiusCard: 14
    readonly property int radiusLarge: 18

    // --- motion ------------------------------------------------------------
    readonly property bool animations: settings ? settings.animationsEnabled : true
    function dur(ms) { return animations ? ms : 0 }
    readonly property int fast: dur(150)
    readonly property int normal: dur(200)
    readonly property int slow: dur(250)

    function hex(c) { return String(c).slice(-6) }
}
