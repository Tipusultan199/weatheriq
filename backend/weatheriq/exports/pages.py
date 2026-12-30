"""PDF reports on US Letter pages: headings, text, tables, key figures and vector charts."""

from __future__ import annotations

import io
import math
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Flowable,
    Frame,
    HRFlowable,
    KeepTogether,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from ..config import SYNTHETIC_NOTE
from . import style as st

WIDTH, HEIGHT = letter[0] - 1.5 * inch, letter[1] - 1.5 * inch
C = colors.HexColor


def _style(name: str, size: float, lead: float, color: str = st.INK, **over) -> ParagraphStyle:
    return ParagraphStyle(
        name, fontName=over.pop("font", "Helvetica"), fontSize=size, leading=lead, textColor=C(color), **over
    )


STYLES = {
    "title": _style("title", 24, 29, st.NAVY, font="Helvetica-Bold", spaceAfter=4),
    "sub": _style("sub", 11.5, 16, st.INK2, spaceAfter=10),
    "h1": _style("h1", 16, 20, st.NAVY, font="Helvetica-Bold", spaceBefore=2, spaceAfter=6),
    "h2": _style("h2", 11, 14, st.NAVY, font="Helvetica-Bold", spaceBefore=10, spaceAfter=4),
    "p": _style("p", 9.5, 13.6, spaceAfter=6),
    "lead": _style("lead", 11, 15.5, spaceAfter=8),
    "li": _style("li", 9.5, 13.4, leftIndent=11, bulletIndent=1, spaceAfter=3),
    "small": _style("small", 7.8, 10.6, st.INK2, spaceAfter=4),
    "cell": _style("cell", 8.3, 10.6),
    "cellr": _style("cellr", 8.3, 10.6, alignment=TA_RIGHT),
    "head": _style("head", 8.3, 10.6, st.WHITE, font="Helvetica-Bold", alignment=TA_LEFT),
    "headr": _style("headr", 8.3, 10.6, st.WHITE, font="Helvetica-Bold", alignment=TA_RIGHT),
    "cellc": _style("cellc", 8.3, 10.6, alignment=TA_CENTER),
    "headc": _style("headc", 8.3, 10.6, st.WHITE, font="Helvetica-Bold", alignment=TA_CENTER),
}
TONES = {"good": st.GOOD, "bad": st.BAD, "warn": st.WARN, "neutral": st.INK2}


def rich(text: str) -> str:
    """Plain text to markup; **bold** is allowed."""
    parts = escape(str(text)).split("**")
    return "".join(f"<b>{p}</b>" if i % 2 else p for i, p in enumerate(parts))


class Mark(Flowable):
    """Entry of the PDF outline, so a reader can jump between chapters."""

    width = height = 0

    def __init__(self, title: str, level: int = 0) -> None:
        super().__init__()
        self.title, self.level = title, level

    def wrap(self, *_):
        return 0, 0

    def draw(self) -> None:
        key = f"m{id(self)}"
        self.canv.bookmarkHorizontal(key, 0, 14)
        self.canv.addOutlineEntry(self.title, key, self.level, False)


def logo(canvas, x: float, y: float, size: float) -> None:
    canvas.saveState()
    canvas.setLineWidth(size * 0.1)
    canvas.setLineCap(1)
    canvas.setLineJoin(1)
    at = lambda px, py: (x + px / 100 * size, y + size - py / 100 * size)
    canvas.setStrokeColor(C(st.NAVY))
    p = canvas.beginPath()
    p.moveTo(*at(4, 46))
    p.lineTo(*at(50, 8))
    p.lineTo(*at(96, 46))
    canvas.drawPath(p)
    canvas.setStrokeColor(C(st.TEAL))
    for level in (62, 84):
        p = canvas.beginPath()
        for k in range(25):
            point = at(4 + 92 * k / 24, level + 6 * math.sin(k / 24 * 4 * math.pi))
            p.moveTo(*point) if k == 0 else p.lineTo(*point)
        canvas.drawPath(p)
    canvas.restoreState()


class Report:
    def __init__(
        self, title: str, sub: str, *, footer: str = SYNTHETIC_NOTE, running: str | None = None, subject: str = ""
    ) -> None:
        self.title, self.footer, self.running, self.subject = title, footer, running or title, subject
        self.story: list = [
            Spacer(1, 34),
            Mark(title),
            Paragraph(rich(title), STYLES["title"]),
            Paragraph(rich(sub), STYLES["sub"]),
        ]

    # text -----------------------------------------------------------------------------------------
    def h1(self, text: str, new_page: bool = False) -> None:
        if new_page:
            self.story.append(CondPageBreak(HEIGHT - 14))  # no second break when the page before was exactly full
        else:
            self.story += [Spacer(1, 10), CondPageBreak(1.9 * inch)]
        self.story += [Mark(text), Paragraph(rich(text), STYLES["h1"])]

    def h2(self, text: str) -> None:
        self.story += [CondPageBreak(1.3 * inch), Paragraph(rich(text), STYLES["h2"])]

    def p(self, *texts: str, style: str = "p") -> None:
        self.story += [Paragraph(rich(t), STYLES[style]) for t in texts]

    def bullets(self, items: list[str]) -> None:
        self.story += [Paragraph(rich(t), STYLES["li"], bulletText="•") for t in items]
        self.space(3)

    def small(self, text: str) -> None:
        self.p(text, style="small")

    def space(self, points: float = 8) -> None:
        self.story.append(Spacer(1, points))

    def rule(self) -> None:
        self.story.append(HRFlowable(width="100%", thickness=0.6, color=C(st.LINE), spaceBefore=4, spaceAfter=8))

    # figures --------------------------------------------------------------------------------------
    def figure(self, title: str, drawing, note: str | None = None) -> None:
        parts = [Paragraph(rich(title), STYLES["h2"]), drawing]
        if note:
            parts += [Spacer(1, 3), Paragraph(rich(note), STYLES["small"])]
        self.story.append(KeepTogether(parts))

    def side(self, left: list, right: list, share: float = 0.5, gap: float = 16) -> None:
        """Two columns. Items are drawings, or (style, text), or lists made by `cell`."""
        make = lambda items: [
            (
                i
                if not isinstance(i, tuple)
                else Paragraph(rich(i[1]), STYLES[i[0]], bulletText="•" if i[0] == "li" else None)
            )
            for i in items
        ]
        a, b = (WIDTH - gap) * share, (WIDTH - gap) * (1 - share)
        t = Table([[make(left), "", make(right)]], colWidths=[a, gap, b])
        t.setStyle(
            TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ])
        )
        self.story.append(t)

    def kpis(self, items: list[tuple[str, str, list[tuple[str, str]]]]) -> None:
        """Items are (label, value, [(text, tone)])."""
        n, gap = len(items), 7
        size = 17 if n <= 4 else 14
        cells, widths = [], []
        for i, (label, value, notes) in enumerate(items):
            cells.append([
                Paragraph(rich(label), _style("k1", 8, 10.5, st.INK2)),
                Paragraph(rich(value), _style("k2", size, size * 1.3, st.NAVY, font="Helvetica-Bold")),
                *[
                    Paragraph(
                        rich(t),
                        _style(
                            "k3",
                            7.8,
                            10.4,
                            TONES[tone],
                            font="Helvetica-Bold" if tone in ("good", "bad") else "Helvetica",
                        ),
                    )
                    for t, tone in notes
                ],
            ])
            widths.append((WIDTH - gap * (n - 1)) / n)
            if i < n - 1:
                cells.append("")
                widths.append(gap)
        t = Table([cells], colWidths=widths)
        look = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 9),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("ROUNDEDCORNERS", [4, 4, 4, 4]),
        ]
        look += [("BACKGROUND", (2 * i, 0), (2 * i, 0), C(st.SOFT)) for i in range(n)]
        t.setStyle(TableStyle(look))
        self.story += [t, Spacer(1, 8)]

    def callout(self, title: str, text: str, tone: str = "brand") -> None:
        back, front = {"brand": (st.BRAND_SOFT, st.BRAND), "warn": (st.WARN_SOFT, st.WARN), "soft": (st.SOFT, st.NAVY)}[
            tone
        ]
        t = Table(
            [[[
                Paragraph(rich(title), _style("c1", 10.5, 14, front, font="Helvetica-Bold", spaceAfter=2)),
                Paragraph(rich(text), STYLES["p"]),
            ]]],
            colWidths=[WIDTH],
        )
        t.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), C(back)),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("ROUNDEDCORNERS", [5, 5, 5, 5]),
            ])
        )
        self.story += [Spacer(1, 3), t, Spacer(1, 8)]

    def make_table(
        self,
        rows: list[list],
        widths: list[float],
        *,
        right: tuple[int, ...] = (),
        center: tuple[int, ...] = (),
        fills: dict[tuple[int, int], str] | None = None,
        bold: tuple[int, ...] = (0,),
        tones: dict[tuple[int, int], str] | None = None,
        total: bool = False,
        size: float = 8.3,
    ) -> Table:
        """First row is the header. Widths are shares of the page width. `fills` are background colors by (row, column)."""
        body = []
        for i, row in enumerate(rows):
            line = []
            for j, value in enumerate(row):
                side = "r" if j in right else "c" if j in center else ""
                look = STYLES[("head" if i == 0 else "cell") + side]
                tone = (tones or {}).get((i, j))
                if tone or size != 8.3 or (i and (j in bold or (total and i == len(rows) - 1))):
                    look = ParagraphStyle(
                        "x",
                        parent=look,
                        fontSize=size,
                        leading=size * 1.28,
                        textColor=C(TONES[tone]) if tone else look.textColor,
                        fontName=(
                            "Helvetica-Bold"
                            if i == 0 or tone or j in bold or (total and i == len(rows) - 1)
                            else "Helvetica"
                        ),
                    )
                line.append(Paragraph(rich("" if value is None else value), look))
            body.append(line)
        whole = sum(widths)
        t = Table(body, colWidths=[WIDTH * w / whole for w in widths], repeatRows=1)
        look = [
            ("BACKGROUND", (0, 0), (-1, 0), C(st.NAVY)),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LINEBELOW", (0, 1), (-1, -1), 0.5, C(st.LINE)),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 3.2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.8),
        ]
        look += [("BACKGROUND", (j, i), (j, i), C(color)) for (i, j), color in (fills or {}).items()]
        if total:
            look += [("LINEABOVE", (0, -1), (-1, -1), 0.8, C(st.INK2)), ("BACKGROUND", (0, -1), (-1, -1), C(st.SOFT))]
        t.setStyle(TableStyle(look))
        return t

    def table(
        self,
        rows: list[list],
        widths: list[float],
        *,
        title: str | None = None,
        note: str | None = None,
        keep: bool = True,
        **over,
    ) -> None:
        t = self.make_table(rows, widths, **over)
        parts = (
            ([Paragraph(rich(title), STYLES["h2"])] if title else [])
            + [t, Spacer(1, 4)]
            + ([Paragraph(rich(note), STYLES["small"])] if note else [])
        )
        self.story += [KeepTogether(parts)] if keep else parts
        self.space(4)

    # file -----------------------------------------------------------------------------------------
    def _page(self, canvas, doc) -> None:
        canvas.saveState()
        if doc.page == 1:
            logo(canvas, 0.75 * inch, letter[1] - 0.98 * inch, 26)
        else:
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(C(st.INK3))
            canvas.drawString(0.75 * inch, letter[1] - 0.5 * inch, self.running)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(C(st.INK2))
        canvas.drawString(0.75 * inch, 0.48 * inch, self.footer)
        canvas.drawRightString(letter[0] - 0.75 * inch, 0.48 * inch, f"Page {doc.page}")
        canvas.restoreState()

    def save(self) -> bytes:
        out = io.BytesIO()
        doc = BaseDocTemplate(
            out,
            pagesize=letter,
            leftMargin=0.75 * inch,
            rightMargin=0.75 * inch,
            topMargin=0.72 * inch,
            bottomMargin=0.78 * inch,
            title=self.title,
            author="WeatherIQ",
            subject=self.subject or SYNTHETIC_NOTE,
            creator="WeatherIQ",
            invariant=1,
        )
        frame = Frame(
            doc.leftMargin,
            doc.bottomMargin,
            doc.width,
            doc.height,
            leftPadding=0,
            rightPadding=0,
            topPadding=0,
            bottomPadding=0,
        )
        doc.addPageTemplates([PageTemplate("page", [frame], onPage=self._page)])
        doc.build(self.story)
        return out.getvalue()
