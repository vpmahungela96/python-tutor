"""Colour themes: VS Code's six default themes.

    Dark Modern, Light Modern   (VS Code's defaults since 2023)
    Dark+, Light+
    Dark (Visual Studio), Light (Visual Studio)

Every colour the app draws comes from here: the code editor and syntax
colours, plus a Qt palette for the window, panels, inputs and buttons. So
switching theme updates everything.

    theme.apply("system" | "dark_modern" | "light_plus" | ...)
    theme.color("keyword") -> QColor
    theme.hex("keyword")   -> "#569cd6"
    theme.changed          -> signal emitted after a switch

"system" follows Windows, using Dark Modern or Light Modern, like VS Code does.

The values come from VS Code's theme files (dark_vs, dark_plus, dark_modern,
light_vs, light_plus, light_modern). The Modern and + themes share the + code
colours. The two Visual Studio themes colour less: no purple for if/for/return,
and plain text for function, class and variable names.
"""

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

# ----- code colours ----------------------------------------------------------

_DARK_PLUS_SYNTAX = {
    "control": "#c586c0",     # if, for, while, return, import, try ...
    "keyword": "#569cd6",     # def, class, and, not, in, True, None, f-string prefix and { }
    "operator": "#d4d4d4",    # = + - * / < > ...
    "function": "#dcdcaa",    # print(...), def name, decorators
    "class": "#4ec9b0",       # int, str, Exception, class names, modules
    "variable": "#9cdcfe",    # names, parameters, self
    "string": "#ce9178", "escape": "#d7ba7d", "comment": "#6a9955", "number": "#b5cea8",
}
_DARK_VS_SYNTAX = dict(_DARK_PLUS_SYNTAX, control="#569cd6",
                       function="#d4d4d4", **{"class": "#d4d4d4"}, variable="#d4d4d4")

_LIGHT_PLUS_SYNTAX = {
    "control": "#af00db", "keyword": "#0000ff", "operator": "#000000",
    "function": "#795e26", "class": "#267f99", "variable": "#001080",
    "string": "#a31515", "escape": "#ee0000", "comment": "#008000", "number": "#098658",
}
_LIGHT_VS_SYNTAX = dict(_LIGHT_PLUS_SYNTAX, control="#0000ff",
                        function="#000000", **{"class": "#000000"}, variable="#000000")

# ----- window and editor colours ---------------------------------------------
# window      sideBar.background (panels around the editor)
# window_fg   foreground
# editor_*    editor.background / editor.foreground
# line_border editor.lineHighlightBorder (VS Code outlines the current line)
# selection   editor.selectionBackground
# gutter_fg   editorLineNumber.foreground / .activeForeground
# input_*     input.background / input.border / input.foreground
# accent      button.background / button.hoverBackground (main buttons)
# link        textLink.foreground
# tooltip_*   editorHoverWidget.background (tooltip_border kept for reference)
# muted       descriptionForeground
# code_block  textCodeBlock.background (code in lessons), output_block: example output

_DARK_PLUS_UI = {
    "window": "#252526", "window_fg": "#cccccc",
    "editor_bg": "#1e1e1e", "editor_fg": "#d4d4d4", "line_border": "#282828",
    "selection": "#264f78", "selection_fg": "#ffffff",
    "gutter_fg": "#858585", "gutter_fg_current": "#c6c6c6",
    "input_bg": "#3c3c3c", "input_border": "#3c3c3c", "input_fg": "#cccccc",
    "accent": "#0e639c", "accent_hover": "#1177bb", "link": "#3794ff", "placeholder": "#a6a6a6",
    "tooltip_bg": "#252526", "tooltip_border": "#454545", "muted": "#9d9d9d",
    "code_block": "#161616", "output_block": "#2d2d2d",
}
_DARK_MODERN_UI = {
    "window": "#181818", "window_fg": "#cccccc",
    "editor_bg": "#1f1f1f", "editor_fg": "#cccccc", "line_border": "#282828",
    "selection": "#264f78", "selection_fg": "#ffffff",
    "gutter_fg": "#6e7681", "gutter_fg_current": "#cccccc",
    "input_bg": "#313131", "input_border": "#3c3c3c", "input_fg": "#cccccc",
    "accent": "#0078d4", "accent_hover": "#026ec1", "link": "#4daafc", "placeholder": "#989898",
    "tooltip_bg": "#202020", "tooltip_border": "#454545", "muted": "#9d9d9d",
    "code_block": "#2b2b2b", "output_block": "#3c3c3c",
}
_LIGHT_PLUS_UI = {
    "window": "#f3f3f3", "window_fg": "#616161",
    "editor_bg": "#ffffff", "editor_fg": "#000000", "line_border": "#eeeeee",
    "selection": "#add6ff", "selection_fg": "#000000",
    "gutter_fg": "#237893", "gutter_fg_current": "#0b216f",
    "input_bg": "#ffffff", "input_border": "#cecece", "input_fg": "#616161",
    "accent": "#007acc", "accent_hover": "#0062a3", "link": "#006ab1", "placeholder": "#767676",
    "tooltip_bg": "#f3f3f3", "tooltip_border": "#c8c8c8", "muted": "#717171",
    "code_block": "#f1f1f1", "output_block": "#e8e8e8",
}
_LIGHT_MODERN_UI = {
    "window": "#f8f8f8", "window_fg": "#3b3b3b",
    "editor_bg": "#ffffff", "editor_fg": "#3b3b3b", "line_border": "#eeeeee",
    "selection": "#add6ff", "selection_fg": "#000000",
    "gutter_fg": "#6e7681", "gutter_fg_current": "#171184",
    "input_bg": "#ffffff", "input_border": "#cecece", "input_fg": "#3b3b3b",
    "accent": "#005fb8", "accent_hover": "#0258a8", "link": "#005fb8", "placeholder": "#767676",
    "tooltip_bg": "#f8f8f8", "tooltip_border": "#e5e5e5", "muted": "#6e7681",
    "code_block": "#f8f8f8", "output_block": "#e5e5e5",
}

# ----- the app's own colours (output panel, home screen) ---------------------
# Taken from VS Code's terminal, test and validation colours.

_DARK_APP = {
    "out_output": "#cccccc", "out_error": "#f14c4c", "out_input": "#3b8eea", "out_info": "#9d9d9d",
    "out_success": "#73c991", "out_fail": "#f14c4c", "out_explain": "#d670d6",
    "done": "#73c991", "locked": "#6e6e6e",
    "warning_fg": "#f48771", "warning_bg": "#5a1d1d", "error_line": "#5a1d1d",
}
_LIGHT_APP = {
    "out_output": "#333333", "out_error": "#cd3131", "out_input": "#0451a5", "out_info": "#717171",
    "out_success": "#388a34", "out_fail": "#e51400", "out_explain": "#bc05bc",
    "done": "#388a34", "locked": "#a0a0a0",
    "warning_fg": "#a1260d", "warning_bg": "#f2dede", "error_line": "#f2dede",
}


def _build(ui: dict, syntax: dict, app: dict) -> dict:
    colors = {**app, **ui, **syntax}
    colors["gutter_bg"] = ui["editor_bg"]
    colors["progress_bg"] = ui["input_bg"]
    colors["progress_border"] = ui["input_border"]
    return colors


# id -> (name shown in menus, dark?, colours)
THEMES = {
    "dark_modern": ("Dark Modern", True, _build(_DARK_MODERN_UI, _DARK_PLUS_SYNTAX, _DARK_APP)),
    "light_modern": ("Light Modern", False, _build(_LIGHT_MODERN_UI, _LIGHT_PLUS_SYNTAX, _LIGHT_APP)),
    "dark_plus": ("Dark+", True, _build(_DARK_PLUS_UI, _DARK_PLUS_SYNTAX, _DARK_APP)),
    "light_plus": ("Light+", False, _build(_LIGHT_PLUS_UI, _LIGHT_PLUS_SYNTAX, _LIGHT_APP)),
    "dark_vs": ("Dark (Visual Studio)", True, _build(_DARK_PLUS_UI, _DARK_VS_SYNTAX, _DARK_APP)),
    "light_vs": ("Light (Visual Studio)", False, _build(_LIGHT_PLUS_UI, _LIGHT_VS_SYNTAX, _LIGHT_APP)),
}
MODES = ("system",) + tuple(THEMES)
OLD_NAMES = {"dark": "dark_modern", "light": "light_modern"}   # settings saved by older versions


def normalize(mode: str) -> str:
    mode = OLD_NAMES.get(mode, mode)
    return mode if mode in MODES else "system"


def _palette(c: dict) -> QPalette:
    p = QPalette()
    q = QColor
    p.setColor(QPalette.Window, q(c["window"]))
    p.setColor(QPalette.WindowText, q(c["window_fg"]))
    p.setColor(QPalette.Base, q(c["editor_bg"]))
    p.setColor(QPalette.AlternateBase, q(c["window"]))
    p.setColor(QPalette.Text, q(c["editor_fg"]))
    p.setColor(QPalette.Button, q(c["input_bg"]))
    p.setColor(QPalette.ButtonText, q(c["input_fg"]))
    p.setColor(QPalette.BrightText, q("#ffffff"))
    p.setColor(QPalette.Highlight, q(c["selection"]))
    p.setColor(QPalette.HighlightedText, q(c["selection_fg"]))
    p.setColor(QPalette.ToolTipBase, q(c["tooltip_bg"]))
    p.setColor(QPalette.ToolTipText, q(c["window_fg"]))
    p.setColor(QPalette.Link, q(c["link"]))
    p.setColor(QPalette.LinkVisited, q(c["link"]))
    p.setColor(QPalette.PlaceholderText, q(c["placeholder"]))
    # Shades Fusion uses for borders and bevels.
    p.setColor(QPalette.Light, q(c["input_border"]).lighter(120))
    p.setColor(QPalette.Midlight, q(c["input_border"]))
    p.setColor(QPalette.Mid, q(c["input_border"]))
    p.setColor(QPalette.Dark, q(c["input_border"]).darker(130))
    p.setColor(QPalette.Shadow, q("#000000"))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, q(c["locked"]))
    p.setColor(QPalette.Disabled, QPalette.Button, q(c["window"]))
    return p


class Theme(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.mode = "system"
        self.name = "light_modern"
        self.is_dark = False
        self.colors = THEMES[self.name][2]
        self._listening = False

    def apply(self, mode: str) -> None:
        mode = normalize(mode)
        self.mode = mode
        hints = QGuiApplication.styleHints()
        if not self._listening:
            hints.colorSchemeChanged.connect(lambda _scheme: self._refresh())
            self._listening = True
        if mode == "system":
            hints.unsetColorScheme()   # follow Windows
        else:
            # Also makes Windows draw a matching dark or light title bar.
            hints.setColorScheme(Qt.ColorScheme.Dark if THEMES[mode][1] else Qt.ColorScheme.Light)
        self._refresh(force=True)

    def _refresh(self, force: bool = False) -> None:
        if self.mode == "system":
            dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
            name = "dark_modern" if dark else "light_modern"
        else:
            name = self.mode
        if name == self.name and not force:
            return
        changed = name != self.name
        self.name = name
        _, self.is_dark, self.colors = THEMES[name]
        app = QApplication.instance()
        if app is not None:
            app.setPalette(_palette(self.colors))
        if changed or force:
            self.changed.emit()
        # Widgets with their own style sheet keep their old palette when the
        # theme changes at runtime. Re-apply their sheets once Qt has
        # delivered the new palette.
        QTimer.singleShot(0, self._repolish)

    @staticmethod
    def _repolish() -> None:
        app = QApplication.instance()
        if app is None:
            return
        for widget in app.allWidgets():
            sheet = widget.styleSheet()
            if sheet:
                widget.setStyleSheet("")
                widget.setStyleSheet(sheet)

    def color(self, name: str) -> QColor:
        return QColor(self.colors[name])

    def hex(self, name: str) -> str:
        return self.colors[name]


theme = Theme()
