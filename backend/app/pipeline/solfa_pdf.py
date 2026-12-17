"""Tonic sol-fa as a printable sheet.

The sol-fa text keeps each voice on one long line under a ``.solfa`` name. That
suits a program, but a phone has no app for the file and a singer cannot read
a line forty bars wide. Here the bars are set out the way a printed sol-fa
sheet has them - a few bars to a row, the voices stacked, every beat under the
one above - and saved as a PDF, which opens on any phone or computer and
prints as it looks.
"""
from __future__ import annotations

from pathlib import Path

# Debian's fonts-dejavu-core (installed in the Docker image). Unlike the fonts
# built into PDF, these have the Twi letters that turn up in song titles.
_FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
_FONTS = {
    ("mono", ""): _FONT_DIR / "DejaVuSansMono.ttf",
    ("mono", "B"): _FONT_DIR / "DejaVuSansMono-Bold.ttf",
    ("title", "B"): _FONT_DIR / "DejaVuSans-Bold.ttf",
}
_FALLBACK = {"mono": "Courier", "title": "Helvetica"}

_MARGIN = 42.0      # points
_BODY_SIZE = 12.0
_LINE = 17.0        # distance between voices in a row
_ROW_GAP = 15.0     # extra space between rows
_LEGEND = "|  bar      :  beat      .  part of a beat      -  hold      R  rest      '  octave up      ,  octave down"


def _bars(text: str) -> list[list[str]]:
    """One voice's line as bars of beat cells."""
    return [
        [beat.strip() for beat in bar.split(":")]
        for bar in text.split("|") if bar.strip()
    ]


def layout_rows(voices: dict[str, str], width: int) -> list[tuple[int, list[str]]]:
    """Set the voices out in rows of bars, every beat aligned down the row.

    ``voices`` maps a short label (or ``""`` for a lone voice) to that voice's
    sol-fa line. Returns ``(number of the row's first bar, one line per
    voice)`` for each row; a row holds as many bars as fit in ``width``
    characters, and at least one.
    """
    grid = {label: _bars(text) for label, text in voices.items()}
    count = max((len(bars) for bars in grid.values()), default=0)
    if count == 0:
        return []

    def cell(bars: list[list[str]], bar: int, beat: int) -> str:
        return bars[bar][beat] if bar < len(bars) and beat < len(bars[bar]) else ""

    # Per bar, the width each beat needs so that it lines up in every voice.
    columns: list[list[int]] = []
    for bar in range(count):
        beats = max(len(bars[bar]) if bar < len(bars) else 0 for bars in grid.values())
        columns.append([
            max(1, *(len(cell(bars, bar, beat)) for bars in grid.values()))
            for beat in range(beats)
        ])

    labelled = any(grid)
    prefix = max(len(label) for label in grid) + 1 if labelled else 0
    # A pickup bar is numbered 0, so that bar 1 is the first full bar.
    first_number = 0 if count > 1 and len(columns[0]) < len(columns[1]) else 1

    rows: list[tuple[int, list[str]]] = []
    start = 0
    while start < count:
        end, used = start, prefix + 1
        while end < count:
            bar_width = sum(columns[end]) + 3 * (len(columns[end]) - 1) + 3
            if end > start and used + bar_width > width:
                break
            used += bar_width
            end += 1
        lines = []
        for label, bars in grid.items():
            cells = [
                " : ".join(cell(bars, bar, beat).ljust(columns[bar][beat]) for beat in range(len(columns[bar])))
                for bar in range(start, end)
            ]
            lead = label.ljust(prefix) if labelled else ""
            lines.append(f"{lead}| " + " | ".join(cells) + " |")
        rows.append((first_number + start, lines))
        start = end
    return rows


def write_solfa_pdf(
    path: Path, title: str, doh: str, voices: dict[str, str], part: str | None = None
) -> None:
    """Write ``voices`` to ``path`` as a sol-fa sheet headed ``title``.

    ``part`` names the single voice a part sheet is for; the full score passes
    one-letter labels in ``voices`` instead.
    """
    from fpdf import FPDF

    class Sheet(FPDF):
        def footer(self) -> None:
            self.set_y(-36)
            self.set_font(families["mono"], size=9)
            self.set_text_color(110, 110, 110)
            self.cell(0, 10, str(self.page_no()), align="C")

    pdf = Sheet(format="A4", unit="pt")
    pdf.set_auto_page_break(False)
    pdf.set_margins(_MARGIN, _MARGIN)

    # The real fonts where they are installed, PDF's built-in ones (Latin-1
    # only) anywhere else, such as a developer's laptop.
    embedded = all(font.exists() for font in _FONTS.values())
    families = dict(_FALLBACK)
    if embedded:
        for (family, style), font in _FONTS.items():
            pdf.add_font(family, style, str(font))
        families = {"mono": "mono", "title": "title"}

    def safe(text: str) -> str:
        return text if embedded else text.encode("latin-1", "replace").decode("latin-1")

    pdf.set_title(safe(title))
    pdf.add_page()
    bottom = pdf.h - 54

    pdf.set_text_color(20, 20, 20)
    pdf.set_font(families["title"], "B", 20)
    pdf.multi_cell(0, 26, safe(title), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(families["mono"], "B", 12)
    heading = f"Doh is {doh}" if part is None else f"{part}   -   Doh is {doh}"
    pdf.cell(0, 20, safe(heading), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(families["mono"], size=8)
    pdf.set_text_color(110, 110, 110)
    pdf.cell(0, 14, _LEGEND, new_x="LMARGIN", new_y="NEXT")
    y = pdf.get_y() + 22

    pdf.set_font(families["mono"], size=_BODY_SIZE)
    width = int((pdf.w - 2 * _MARGIN) / pdf.get_string_width("0"))
    for number, lines in layout_rows(voices, width):
        if y + _LINE * len(lines) > bottom:
            pdf.add_page()
            y = _MARGIN + 16
        pdf.set_font(families["mono"], size=8)
        pdf.set_text_color(110, 110, 110)
        pdf.text(_MARGIN, y - 13, str(number))
        pdf.set_font(families["mono"], size=_BODY_SIZE)
        pdf.set_text_color(20, 20, 20)
        for line in lines:
            pdf.text(_MARGIN, y, line)
            y += _LINE
        y += _ROW_GAP
    pdf.output(str(path))
