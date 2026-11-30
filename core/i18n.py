"""
Translation of the few messages core/ builds itself (Ventoy installation
errors shown to the user). French is the source language; t() returns the
English text when the interface is in English, and the French text when
no translation exists.

The Qt interface calls set_language() at start-up and whenever the
language changes (gui_qt/app.py); its own texts live in gui_qt/i18n.py.
"""

_current_lang = "fr"

SUPPORTED_LANGUAGES = {"fr": "Français", "en": "English"}


def set_language(lang: str) -> None:
    global _current_lang
    if lang in SUPPORTED_LANGUAGES:
        _current_lang = lang


def get_language() -> str:
    return _current_lang


def t(text: str, **kwargs) -> str:
    """Translates `text` (French) into the active language, then fills its
    {placeholders} from kwargs."""
    if _current_lang != "fr":
        text = _TRANSLATIONS.get(_current_lang, {}).get(text, text)
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError):
            return text
    return text


_TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        "Système non supporté.": "Unsupported system.",
        "Délai d'attente dépassé.": "Timed out.",
        "Disque invalide : ": "Invalid disk: ",
        "Impossible de démonter {devices} (occupé).\n"
        "Fermez tout gestionnaire de fichiers ou toute fenêtre qui a la clé USB ouverte, "
        "puis réessayez.":
            "Could not unmount {devices} (busy).\n"
            "Close any file manager or window that has the USB drive open, then try again.",
        "Impossible d'obtenir les droits root.\nExécutez manuellement :\n  sudo {script} {flag} {device}":
            "Could not obtain root privileges.\nRun manually:\n  sudo {script} {flag} {device}",
        "\n\n⚠  Écriture sur le disque refusée par Windows (ErrCode 5).\n"
        "Cause la plus fréquente : « Dispositif d'accès contrôlé aux dossiers » de Windows Defender.\n"
        "Sécurité Windows → Protection contre les virus → Gérer la protection contre les ransomwares "
        "→ Autoriser une application, puis ajoutez :\n":
            "\n\n⚠  Windows refused to write to the disk (ErrCode 5).\n"
            "Most common cause: Windows Defender's \"Controlled folder access\".\n"
            "Windows Security → Virus & threat protection → Manage ransomware protection "
            "→ Allow an app, then add:\n",
    },
}
