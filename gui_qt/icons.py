"""
Line icons of the V2 mockups, served to QML through an image provider.

The SVG bodies below are copied from docs/refonte-ui/maquettes/ (24x24
viewBox, rounded 1.75 px stroke, `currentColor`). QML asks for
`image://icon/<name>/<rrggbb>` and gets the icon rendered in that colour,
at the requested pixel size (crisp on HiDPI, no tinting shader needed).
"""

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtQuick import QQuickImageProvider
from PySide6.QtSvg import QSvgRenderer

ICONS: dict[str, str] = {
    # navigation / chrome
    "usb": '<path d="M9 2h6v5H9z"/><path d="M7 7h10v8a5 5 0 0 1-10 0z"/><path d="M10.5 4.5h0.01"/><path d="M13.5 4.5h0.01"/>',
    "plus": '<path d="M12 5v14"/><path d="M5 12h14"/>',
    "plusCircle": '<circle cx="12" cy="12" r="9"/><path d="M12 8v8"/><path d="M8 12h8"/>',
    "brush": '<path d="M14 4l6 6-8 8H6v-6z"/><path d="M12 6l6 6"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
    "sidebar": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
    "chevronDown": '<path d="M7 10l5 5 5-5"/>',
    "chevronUp": '<path d="M7 14l5-5 5 5"/>',
    "chevronLeft": '<path d="M14 7l-5 5 5 5"/>',
    "chevronRight": '<path d="M10 7l5 5-5 5"/>',
    "keyboard": '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10h0.01"/><path d="M11 10h0.01"/><path d="M15 10h0.01"/><path d="M8 14h8"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .8-1 1.5v.2"/><path d="M12 17h0.01"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><path d="M12 8h0.01"/>',
    "profiles": '<path d="M8 6h12"/><path d="M8 12h12"/><path d="M8 18h12"/><path d="M4 6h0.01"/><path d="M4 12h0.01"/><path d="M4 18h0.01"/>',
    # actions
    "pause": '<path d="M9 6v12"/><path d="M15 6v12"/>',
    "play": '<path d="M8 5.5v13l10-6.5z"/>',
    "check": '<path d="M5 12.5l4 4L19 7"/>',
    "close": '<path d="M6 6l12 12"/><path d="M18 6L6 18"/>',
    "refresh": '<path d="M20 12a8 8 0 1 1-2.34-5.66"/><path d="M20 4v5h-5"/>',
    "download": '<path d="M12 4v11"/><path d="M7 10l5 5 5-5"/><path d="M5 20h14"/>',
    "upload": '<path d="M12 4v11"/><path d="M7 9l5-5 5 5"/><path d="M5 20h14"/>',
    "share": '<path d="M12 15V4"/><path d="M8 8l4-4 4 4"/><path d="M5 14v5a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-5"/>',
    "external": '<path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
    "more": '<circle cx="5" cy="12" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="19" cy="12" r="1.2"/>',
    "pencil": '<path d="M4 20h4L19 9l-4-4L4 16v4z"/><path d="M13.5 6.5l4 4"/>',
    "trash": '<path d="M4 7h16"/><path d="M9 7V4.5h6V7"/><path d="M6.5 7l1 12.5h9l1-12.5"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "sliders": '<path d="M4 6h10"/><path d="M18 6h2"/><circle cx="16" cy="6" r="2"/><path d="M4 12h4"/><path d="M12 12h8"/><circle cx="10" cy="12" r="2"/><path d="M4 18h12"/><circle cx="18" cy="18" r="2"/>',
    "list": '<path d="M8 6h12"/><path d="M8 12h12"/><path d="M8 18h12"/><path d="M4 6h0.01"/><path d="M4 12h0.01"/><path d="M4 18h0.01"/>',
    "text": '<path d="M5 6h14"/><path d="M12 6v13"/>',
    "code": '<path d="M9 8l-4 4 4 4"/><path d="M15 8l4 4-4 4"/>',
    # status
    "warning": '<path d="M12 4l9 16H3z"/><path d="M12 10v4"/><path d="M12 17h0.01"/>',
    "spark": '<path d="M12 4v4"/><path d="M12 16v4"/><path d="M4 12h4"/><path d="M16 12h4"/><path d="M7 7l2 2"/><path d="M15 15l2 2"/><path d="M17 7l-2 2"/><path d="M9 15l-2 2"/>',
    "gauge": '<path d="M4 16a8 8 0 1 1 16 0"/><path d="M12 16l4-5"/>',
    # needs (Ajouter des ISO)
    "wrench": '<path d="M14.5 5.5a4 4 0 0 0 4.9 4.9L20 11l-9 9-3-3 9-9z"/>',
    "linux": '<path d="M12 3c-3 0-4 3-4 6 0 2-3 5-3 8 0 2 3 4 7 4s7-2 7-4c0-3-3-6-3-8 0-3-1-6-4-6z"/><path d="M10 8h0.01"/><path d="M14 8h0.01"/>',
    "window": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/>',
    "server": '<rect x="4" y="4" width="16" height="7" rx="2"/><rect x="4" y="13" width="16" height="7" rx="2"/><path d="M8 7.5h0.01"/><path d="M8 16.5h0.01"/>',
    "shield": '<path d="M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z"/>',
    "gamepad": '<rect x="2" y="7" width="20" height="10" rx="4"/><path d="M7 10v4"/><path d="M5 12h4"/><path d="M15 11h0.01"/><path d="M18 13h0.01"/>',
    # customise
    "image": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-9 9"/>',
    "layers": '<path d="M12 4l9 5-9 5-9-5z"/><path d="M3 14l9 5 9-5"/>',
    "grid": '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
    "monitor": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8"/><path d="M12 16v4"/>',
    "pulse": '<path d="M4 12h3l3-7 4 14 3-7h3"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a14 14 0 0 1 0 18"/><path d="M12 3a14 14 0 0 0 0 18"/>',
    "volume": '<path d="M4 10v4h4l5 4V6L8 10z"/><path d="M16 9a4 4 0 0 1 0 6"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 3v2"/><path d="M12 19v2"/><path d="M3 12h2"/><path d="M19 12h2"/><path d="M5.6 5.6l1.4 1.4"/><path d="M17 17l1.4 1.4"/><path d="M18.4 5.6L17 7"/><path d="M7 17l-1.4 1.4"/>',
    "moon": '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>',
}


def svg_markup(name: str, color: str = "15181d", stroke: float = 1.75) -> bytes:
    """Full SVG document for icon `name`, stroked in `#color`."""
    body = ICONS.get(name)
    if body is None:
        raise KeyError(name)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        f'fill="none" stroke="#{color}" stroke-width="{stroke}" '
        f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    ).encode("utf-8")


def parse_icon_id(icon_id: str) -> tuple[str, str]:
    """`"usb/0f766e"` -> ("usb", "0f766e"). Unknown colour -> dark text colour."""
    name, _, color = icon_id.partition("/")
    color = color.lstrip("#").split("?")[0]
    if len(color) not in (3, 6) or any(c not in "0123456789abcdefABCDEF" for c in color):
        color = "15181d"
    return name, color


class IconProvider(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, icon_id, size, requested_size):  # noqa: N802 (Qt API)
        name, color = parse_icon_id(icon_id)
        w = requested_size.width() if requested_size.width() > 0 else 24
        h = requested_size.height() if requested_size.height() > 0 else w
        image = QImage(QSize(w, h), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        if name in ICONS:
            renderer = QSvgRenderer(QByteArray(svg_markup(name, color)))
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            renderer.render(painter, QRectF(0, 0, w, h))
            painter.end()
        return image
