"""Showing Markdown text (lessons, AI answers) with shaded code blocks."""

from PySide6.QtGui import QTextCursor, QTextFormat

from .highlighter import colour_code_block
from .theme import theme

PYTHON_FENCES = {"python", "py", "python3", "pycon"}


def shade_code_blocks(doc) -> None:
    """Give fenced code blocks a background so code and output stand apart.

    Qt's Markdown import makes each code line its own block, marked with
    the fence's language; consecutive lines with the same language form
    one visual box.
    """
    def lang(block):
        fmt = block.blockFormat()
        if not fmt.hasProperty(QTextFormat.BlockCodeFence):
            return None
        return fmt.property(QTextFormat.BlockCodeLanguage) or ""

    block = doc.begin()
    python_run = []          # lines of the current ```python block, coloured together
    while block.isValid():
        language = lang(block)
        if language is not None and language.lower() in PYTHON_FENCES:
            python_run.append(block)
        if python_run and (language is None or language.lower() not in PYTHON_FENCES
                           or lang(block.next()) != language):
            colour_code_block(python_run)
            python_run = []
        if language is not None:
            fmt = block.blockFormat()
            # ```python blocks vs plain ``` blocks (usually example output)
            fmt.setBackground(theme.color("code_block" if language else "output_block"))
            fmt.setLeftMargin(4)
            if lang(block.previous()) != language:
                fmt.setTopMargin(8)
            if lang(block.next()) != language:
                fmt.setBottomMargin(8)
            QTextCursor(block).setBlockFormat(fmt)
        block = block.next()


def set_markdown(browser, text: str, keep_scroll: bool = True, to_bottom: bool = False) -> None:
    bar = browser.verticalScrollBar()
    position = bar.value()
    browser.setMarkdown(text)
    shade_code_blocks(browser.document())
    if to_bottom:
        bar.setValue(bar.maximum())
    elif keep_scroll:
        bar.setValue(position)
