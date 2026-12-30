"""PowerPoint decks with a theme, layouts, native charts and speaker notes.

Colors are theme colors and all charts are native, so a deck can be edited and restyled in PowerPoint.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import math
import re
import uuid
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import (
    XL_CHART_TYPE,
    XL_LABEL_POSITION,
    XL_LEGEND_POSITION,
    XL_MARKER_STYLE,
    XL_TICK_LABEL_POSITION,
    XL_TICK_MARK,
)
from pptx.enum.dml import MSO_LINE_DASH_STYLE, MSO_THEME_COLOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt
from reportlab.pdfbase.pdfmetrics import stringWidth

from ..config import SYNTHETIC_NOTE
from . import style as st

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
C = "http://schemas.openxmlformats.org/drawingml/2006/chart"
P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
T = MSO_THEME_COLOR
COLORS = {  # name: theme slot
    "ink": T.TEXT_1,
    "white": T.BACKGROUND_1,
    "navy": T.TEXT_2,
    "soft": T.BACKGROUND_2,
    "teal": T.ACCENT_1,
    "blue": T.ACCENT_2,
    "orange": T.ACCENT_3,
    "purple": T.ACCENT_4,
    "red": T.ACCENT_5,
    "muted": T.ACCENT_6,
}
THEME = {
    "dk1": st.INK,
    "lt1": st.WHITE,
    "dk2": st.NAVY,
    "lt2": st.SOFT,
    "accent1": st.TEAL,
    "accent2": st.BLUE,
    "accent3": st.ORANGE,
    "accent4": st.PURPLE,
    "accent5": st.RED,
    "accent6": st.MUTED,
    "hlink": st.BRAND,
    "folHlink": st.INK2,
}
SERIES = ["teal", "blue", "orange", "purple", "red"]
WIDE, HIGH, LEFT, INNER = 13.333, 7.5, 0.6, 12.13


def rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color.lstrip("#"))


def paint(color, name: str) -> None:
    """Theme color by name, or a fixed color given as #RRGGBB."""
    if name.startswith("#"):
        color.rgb = rgb(name)
    else:
        color.theme_color = COLORS[name]


class Deck:
    def __init__(self, title: str, footer: str = SYNTHETIC_NOTE) -> None:
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(WIDE), Inches(HIGH)
        core = self.prs.core_properties
        core.title, core.author, core.last_modified_by, core.comments, core.keywords = (
            title,
            "WeatherIQ",
            "WeatherIQ",
            SYNTHETIC_NOTE,
            "",
        )
        self.sections: list[tuple[str, list[int]]] = []
        self._theme()
        self._layouts(footer)

    # theme and layouts ----------------------------------------------------------------------------
    def _theme(self) -> None:
        part = self.prs.slide_master.part.part_related_by(RT.THEME)
        xml = part.blob.decode("utf-8")
        colors = "".join(f'<a:{k}><a:srgbClr val="{v[1:]}"/></a:{k}>' for k, v in THEME.items())
        xml = re.sub(
            r"<a:clrScheme.*?</a:clrScheme>", f'<a:clrScheme name="WeatherIQ">{colors}</a:clrScheme>', xml, flags=re.S
        )
        xml = re.sub(r"(<a:(?:major|minor)Font>\s*<a:latin typeface=)\"[^\"]*\"", rf'\1"{st.FONT}"', xml)
        part._blob = re.sub(r'(<a:theme [^>]*name=)"[^"]*"', r'\1"WeatherIQ"', xml, count=1).encode("utf-8")

    def _layouts(self, footer: str) -> None:
        keep = {"Title Slide": "Opening", "Title Only": "Content"}
        ids = self.prs.slide_master.part._element.find(qn("p:sldLayoutIdLst"))
        for layout, item in list(zip(self.prs.slide_layouts, list(ids))):
            if layout.name not in keep:
                self.prs.slide_master.part.drop_rel(item.rId)
                ids.remove(item)
        self.opening, self.content = (next(x for x in self.prs.slide_layouts if x.name == k) for k in keep)
        self.opening.name, self.content.name = keep.values()
        master = self.prs.slide_master
        for shape in list(master.placeholders):
            if shape.placeholder_format.type is not None and shape.placeholder_format.idx in (10, 11, 12):
                shape._element.getparent().remove(shape._element)
        for shape in master.placeholders:
            if "Title" in shape.name:
                self._place(shape, LEFT, 0.42, INNER, 0.72)
            else:
                self._place(shape, LEFT, 1.85, INNER, 4.9)
        styles = master._element.find(qn("p:txStyles"))
        title = styles.find(qn("p:titleStyle")).find(qn("a:lvl1pPr"))
        title.set("algn", "l")
        run = title.find(qn("a:defRPr"))
        run.set("sz", "2800")
        run.set("b", "1")
        run.find(qn("a:solidFill")).clear()
        etree.SubElement(run.find(qn("a:solidFill")), qn("a:schemeClr")).set("val", "tx2")
        for layout in (self.opening, self.content):
            for shape in list(layout.placeholders):
                if shape.placeholder_format.idx in (10, 11, 12):
                    shape._element.getparent().remove(shape._element)
        for shape in self.content.placeholders:
            self._place(shape, LEFT, 0.42, INNER, 0.72)
            shape.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            self._margins(shape.text_frame)
        self._field(self.content, LEFT, 7.02, 10.5, footer, None)
        self._field(self.content, 12.13, 7.02, 0.6, "", "slidenum")
        # dark opening layout
        c_sld = self.opening._element.find(qn("p:cSld"))
        bg = etree.fromstring(
            f'<p:bg xmlns:p="{P}" xmlns:a="{A}"><p:bgPr><a:solidFill><a:schemeClr'
            ' val="tx2"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
        )
        c_sld.insert(0, bg)
        for shape in self.opening.placeholders:
            is_title = shape.placeholder_format.idx == 0
            self._place(shape, 0.8, 1.65 if is_title else 3.25, 8.2, 1.4 if is_title else 0.9)
            self._margins(shape.text_frame)
            shape.text_frame.vertical_anchor = MSO_ANCHOR.BOTTOM if is_title else MSO_ANCHOR.TOP
            level = shape._element.txBody.find(qn("a:lstStyle"))
            level.clear()
            level.append(
                etree.fromstring(
                    f'<a:lvl1pPr xmlns:a="{A}" marL="0" indent="0" algn="l"><a:buNone/><a:defRPr'
                    f' sz="{4000 if is_title else 1800}" b="{int(is_title)}"><a:solidFill><a:schemeClr'
                    ' val="bg1"/></a:solidFill></a:defRPr></a:lvl1pPr>'
                )
            )
        self._logo(self.opening.shapes, 0.8, 0.75, 0.62)
        self._field(self.opening, 0.8, 6.85, 11.7, footer, None, "bg1", 75)

    @staticmethod
    def _place(shape, x: float, y: float, w: float, h: float) -> None:
        shape.left, shape.top, shape.width, shape.height = Inches(x), Inches(y), Inches(w), Inches(h)

    @staticmethod
    def _margins(frame, value: float = 0) -> None:
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = Inches(value)

    def _field(
        self, layout, x: float, y: float, w: float, text: str, field: str | None, color: str = "tx1", alpha: int = 65
    ) -> None:
        """Footer text or slide number on a layout. It shows on every slide that uses the layout."""
        inner = (
            f'<a:fld id="{{{str(uuid.uuid4()).upper()}}}" type="{field}"><a:rPr lang="en-US"'
            ' sz="1000">%s</a:rPr><a:t>‹#›</a:t></a:fld>'
            if field
            else '<a:r><a:rPr lang="en-US" sz="1000">%s</a:rPr><a:t></a:t></a:r>'
        )
        fill = f'<a:solidFill><a:schemeClr val="{color}"><a:alpha val="{alpha}000"/></a:schemeClr></a:solidFill>'
        n = max((int(e.get("id")) for e in layout._element.iter(qn("p:cNvPr"))), default=1) + 1
        xml = (
            f'<p:sp xmlns:p="{P}" xmlns:a="{A}"><p:nvSpPr><p:cNvPr id="{n}"'
            f' name="{"Slide number" if field else "Footer"}"/><p:cNvSpPr txBox="1"/><p:nvPr'
            f' userDrawn="1"/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{Inches(x)}" y="{Inches(y)}"/><a:ext'
            f' cx="{Inches(w)}" cy="{Inches(.25)}"/></a:xfrm><a:prstGeom'
            ' prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr><p:txBody><a:bodyPr wrap="square" lIns="0"'
            ' tIns="0" rIns="0" bIns="0" anchor="ctr"/><a:lstStyle/><a:p><a:pPr'
            f' algn="{"r" if field else "l"}"/>{inner % fill}</a:p></p:txBody></p:sp>'
        )
        element = etree.fromstring(xml)
        if not field:
            element.find(f".//{{{A}}}t").text = text
        layout.shapes._spTree.append(element)

    def _logo(self, shapes, x: float, y: float, size: float) -> None:
        """Roof and two layers of wrap, as in the web application."""
        waves = [[(4 + 92 * k / 24, dy + 6 * math.sin(k / 24 * 4 * math.pi)) for k in range(25)] for dy in (62, 84)]
        for i, (points, color) in enumerate([([(4, 46), (50, 8), (96, 46)], "bg1"), *((w, "accent1") for w in waves)]):
            path = "".join(
                f'<a:{"moveTo" if k == 0 else "lnTo"}><a:pt x="{px * 100:.0f}"'
                f' y="{py * 100:.0f}"/></a:{"moveTo" if k == 0 else "lnTo"}>'
                for k, (px, py) in enumerate(points)
            )
            shapes._spTree.append(
                etree.fromstring(
                    f'<p:sp xmlns:p="{P}" xmlns:a="{A}"><p:nvSpPr><p:cNvPr id="{900 + i}" name="Logo'
                    f' {i + 1}"/><p:cNvSpPr/><p:nvPr userDrawn="1"/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{Inches(x)}"'
                    f' y="{Inches(y)}"/><a:ext cx="{Inches(size)}"'
                    f' cy="{Inches(size)}"/></a:xfrm><a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="0"'
                    ' t="0" r="r" b="b"/><a:pathLst><a:path w="10000" h="10000"'
                    f' fill="none">{path}</a:path></a:pathLst></a:custGeom><a:noFill/><a:ln w="{Pt(size * 7.5)}"'
                    ' cap="rnd"><a:solidFill><a:schemeClr'
                    f' val="{color}"/></a:solidFill><a:round/></a:ln></p:spPr></p:sp>'
                )
            )

    # slides ---------------------------------------------------------------------------------------
    def section(self, name: str) -> None:
        self.sections.append((name, []))

    def slide(self, title: str, notes: str, lead: str | None = None):
        s = self.prs.slides.add_slide(self.content)
        s.shapes.title.text = title
        if lead:
            self.text(s, LEFT, 1.14, INNER, 0.42, lead, size=16, color="ink", alpha=78, name="Lead")
        self._finish(s, notes)
        return s

    def open(self, title: str, sub: str, notes: str):
        s = self.prs.slides.add_slide(self.opening)
        s.shapes.title.text = title
        s.placeholders[1].text = sub
        self._finish(s, notes)
        return s

    def _finish(self, s, notes: str) -> None:
        s.notes_slide.notes_text_frame.text = notes
        if not self.sections:
            self.section("Report")
        self.sections[-1][1].append(s.slide_id)

    # building blocks ------------------------------------------------------------------------------
    def text(
        self,
        s,
        x: float,
        y: float,
        w: float,
        h: float,
        content,
        *,
        size: float = 14,
        bold: bool = False,
        color: str = "ink",
        alpha: int | None = None,
        align: str = "left",
        anchor: str = "top",
        bullets: bool = False,
        space: float = 6,
        name: str | None = None,
    ):
        """`content` is a string, or a list of paragraphs; a paragraph is a string or a list of (text, {bold, color, size})."""
        box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        if name:
            box.name = name
        self.write(
            box.text_frame,
            content,
            size=size,
            bold=bold,
            color=color,
            alpha=alpha,
            align=align,
            anchor=anchor,
            bullets=bullets,
            space=space,
        )
        return box

    def write(
        self,
        frame,
        content,
        *,
        size: float = 14,
        bold: bool = False,
        color: str = "ink",
        alpha: int | None = None,
        align: str = "left",
        anchor: str = "top",
        bullets: bool = False,
        space: float = 6,
        margin: float = 0,
    ) -> None:
        frame.word_wrap = True
        self._margins(frame, margin)
        frame.vertical_anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}[
            anchor
        ]
        for i, para in enumerate(content if isinstance(content, list) else [content]):
            p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            p.alignment = {"left": PP_ALIGN.LEFT, "right": PP_ALIGN.RIGHT, "center": PP_ALIGN.CENTER}[align]
            if i:
                p.space_before = Pt(space)
            if bullets:
                pr = p._p.get_or_add_pPr()
                pr.set("marL", str(Inches(0.2)))
                pr.set("indent", str(-Inches(0.2)))
                pr.append(etree.fromstring(f'<a:buClr xmlns:a="{A}"><a:schemeClr val="accent1"/></a:buClr>'))
                pr.append(etree.fromstring(f'<a:buFont xmlns:a="{A}" typeface="Arial"/>'))
                pr.append(etree.fromstring(f'<a:buChar xmlns:a="{A}" char="•"/>'))
            for part in para if isinstance(para, list) else [(para, {})]:
                value, over = part if isinstance(part, tuple) else (part, {})
                r = p.add_run()
                r.text, r.font.size, r.font.bold = value, Pt(over.get("size", size)), over.get("bold", bold)
                paint(r.font.color, over.get("color", color))
                see = over.get("alpha", alpha)
                if see:
                    etree.SubElement(r._r.rPr.find(qn("a:solidFill"))[0], qn("a:alpha")).set("val", f"{see}000")

    def card(
        self, s, x: float, y: float, w: float, h: float, fill: str = "soft", name: str = "Card", radius: float = 0.06
    ):
        shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
        shape.adjustments[0] = min(radius / min(w, h), 0.5)
        shape.fill.solid()
        paint(shape.fill.fore_color, fill)
        shape.line.fill.background()
        shape.shadow.inherit = False
        shape.name = name
        return shape

    def kpi(
        self,
        s,
        x: float,
        y: float,
        w: float,
        h: float,
        label: str,
        value: str,
        lines: list[tuple[str, str]],
        size: float = 30,
    ) -> None:
        """Card with one number. `lines` are (text, tone) with tone good, bad or neutral."""
        shape = self.card(s, x, y, w, h, name=f"{label} card")
        tones = {"good": st.GOOD, "bad": st.BAD, "neutral": "ink"}
        self.write(
            shape.text_frame,
            [
                label,
                [(value, {"size": size, "bold": True, "color": "navy"})],
                *[[(t, {"color": tones[tone], "size": 12.5, "bold": tone != "neutral"})] for t, tone in lines],
            ],
            size=13,
            anchor="middle",
            margin=0.18,
            space=3,
        )

    def table(
        self,
        s,
        x: float,
        y: float,
        widths: list[float],
        rows: list[list[str]],
        *,
        size: float = 12,
        row: float = 0.36,
        right: tuple[int, ...] = (),
        bold: tuple[int, ...] = (0,),
        head: float | None = None,
        tones: dict[tuple[int, int], str] | None = None,
        name: str = "Table",
    ):
        """First row is the header."""
        frame = s.shapes.add_table(
            len(rows), len(widths), Inches(x), Inches(y), Inches(sum(widths)), Inches(row * len(rows))
        )
        frame.name = name
        t = frame.table
        props = t._tbl.tblPr
        for k in ("bandRow", "firstRow"):
            props.set(k, "1" if k == "firstRow" else "0")
        props.find(qn("a:tableStyleId")).text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"  # no style, no grid
        for j, w in enumerate(widths):
            t.columns[j].width = Inches(w)
        for i, line in enumerate(rows):
            t.rows[i].height = Inches(head if i == 0 and head else row)
            for j, value in enumerate(line):
                c = t.cell(i, j)
                c.margin_left, c.margin_right, c.margin_top, c.margin_bottom = (
                    Inches(0.08),
                    Inches(0.08),
                    Inches(0.03),
                    Inches(0.03),
                )
                tone = (tones or {}).get((i, j))
                self.write(
                    c.text_frame,
                    value,
                    size=size,
                    bold=i == 0 or j in bold or bool(tone),
                    color="white" if i == 0 else {"good": st.GOOD, "bad": st.BAD, "warn": st.WARN}.get(tone, "ink"),
                    align="right" if j in right else "left",
                    margin=0,
                )
                c.vertical_anchor = MSO_ANCHOR.MIDDLE
                if i == 0:
                    c.fill.solid()
                    paint(c.fill.fore_color, "navy")
                else:
                    c.fill.background()
                    pr = c._tc.get_or_add_tcPr()
                    pr.insert(
                        0,
                        etree.fromstring(
                            f'<a:lnB xmlns:a="{A}" w="9525"><a:solidFill><a:srgbClr'
                            f' val="{st.LINE[1:]}"/></a:solidFill></a:lnB>'
                        ),
                    )
        return frame

    # charts ---------------------------------------------------------------------------------------
    def _chart(
        self,
        s,
        kind,
        box: tuple[float, float, float, float],
        data,
        alt: str,
        fmt: str,
        *,
        legend: bool,
        size: float = 12,
        low: float | None = None,
        high: float | None = None,
        step: float | None = None,
        axis: bool = True,
        reverse: bool = False,
    ):
        frame = s.shapes.add_chart(kind, *(Inches(v) for v in box), data)
        frame.name = alt.split(".")[0][:60]
        frame._element.nvGraphicFramePr.cNvPr.set("descr", alt)
        c = frame.chart
        c.font.size, c.font.name = Pt(size), st.FONT
        paint(c.font.color, st.INK2)
        c.has_title = False
        c.has_legend = legend
        if legend:
            c.legend.position, c.legend.include_in_layout, c.legend.font.size = XL_LEGEND_POSITION.TOP, False, Pt(size)
        v, k = c.value_axis, c.category_axis
        v.has_major_gridlines, v.visible = axis, axis
        if axis:
            paint(v.major_gridlines.format.line.color, st.GRID)
            v.major_gridlines.format.line.width = Pt(0.75)
            v.tick_labels.number_format, v.tick_labels.number_format_is_linked = fmt, False
            v.format.line.fill.background()
            v.major_tick_mark = XL_TICK_MARK.NONE
        for name, value in (("minimum_scale", low), ("maximum_scale", high), ("major_unit", step)):
            if value is not None:
                setattr(v, name, value)
        k.major_tick_mark, k.has_major_gridlines, k.tick_label_position = (
            XL_TICK_MARK.NONE,
            False,
            XL_TICK_LABEL_POSITION.LOW,
        )
        paint(k.format.line.color, st.MUTED)
        if reverse:
            k.reverse_order = True
        return c

    @staticmethod
    def _fill(target, color: str | None) -> None:
        if color is None:
            target.format.fill.background()
        else:
            target.format.fill.solid()
            paint(target.format.fill.fore_color, color)

    def columns(
        self,
        s,
        box,
        cats: list[str],
        series: list[tuple[str, list[float | None], str]],
        fmt: str,
        alt: str,
        *,
        bar: bool = False,
        labels: bool = False,
        label_fmt: str | None = None,
        gap: int = 55,
        overlap: int = -5,
        axis: bool = True,
        legend: bool | None = None,
        colors: list[str] | None = None,
        stacked: bool = False,
        **over,
    ):
        """Columns, or bars with `bar=True`. `colors` paints single points of the first series."""
        data = CategoryChartData()
        data.categories = cats
        for name, values, _ in series:
            data.add_series(name, values)
        kind = (
            (XL_CHART_TYPE.BAR_STACKED if stacked else XL_CHART_TYPE.BAR_CLUSTERED)
            if bar
            else (XL_CHART_TYPE.COLUMN_STACKED if stacked else XL_CHART_TYPE.COLUMN_CLUSTERED)
        )
        c = self._chart(
            s,
            kind,
            box,
            data,
            alt,
            fmt,
            legend=len(series) > 1 if legend is None else legend,
            axis=axis,
            reverse=bar,
            **over,
        )
        plot = c.plots[0]
        plot.gap_width, plot.overlap, plot.vary_by_categories = gap, 100 if stacked else overlap, False
        for item, (_, _, color) in zip(plot.series, series):
            self._fill(item, color)
            item.invert_if_negative = False
        for i, color in enumerate(colors or []):
            self._fill(plot.series[0].points[i], color)
        for point in c._chartSpace.iter(qn("c:dPt")):  # without this, PowerPoint draws negative points white
            if point.find(qn("c:invertIfNegative")) is None:
                point.find(qn("c:idx")).addnext(etree.fromstring(f'<c:invertIfNegative xmlns:c="{C}" val="0"/>'))
        if labels:
            plot.has_data_labels = True
            d = plot.data_labels
            d.number_format, d.number_format_is_linked, d.font.size, d.show_value = (
                label_fmt or fmt,
                False,
                Pt(over.get("size", 12)),
                True,
            )
            paint(d.font.color, "ink")
            if not stacked:
                d.position = XL_LABEL_POSITION.OUTSIDE_END
        return c

    def lines(
        self,
        s,
        box,
        cats: list[str],
        series: list[tuple[str, list[float | None], str, str]],
        fmt: str,
        alt: str,
        *,
        every: int | None = None,
        **over,
    ):
        """Series are (name, values, color, look) with look solid, dash or thin."""
        data = CategoryChartData()
        data.categories = cats
        for name, values, *_ in series:
            data.add_series(name, values)
        c = self._chart(s, XL_CHART_TYPE.LINE, box, data, alt, fmt, legend=len(series) > 1, **over)
        for item, (_, _, color, look) in zip(c.plots[0].series, series):
            item.smooth = False
            item.marker.style = XL_MARKER_STYLE.NONE
            paint(item.format.line.color, color)
            item.format.line.width = Pt(1.25 if look == "thin" else 2.5)
            if look in ("dash", "thin"):
                item.format.line.dash_style = MSO_LINE_DASH_STYLE.DASH
        if every:
            self._skip(c, every)
        return c

    @staticmethod
    def _skip(chart, every: int) -> None:
        """Show every n-th name on the category axis."""
        axis = chart.category_axis._element
        for tag in ("c:tickLblSkip", "c:tickMarkSkip"):
            node = etree.SubElement(axis, qn(tag))
            node.set("val", str(every))
            before = axis.find(qn("c:noMultiLvlLbl"))
            if before is not None:
                before.addprevious(node)

    def waterfall(
        self,
        s,
        box,
        steps: list[dict],
        alt: str,
        *,
        unit: float = 1e6,
        digits: int = 1,
        low: float = 0,
        size: float = 12,
        bar: bool = False,
        percent: bool = False,
    ):
        """Steps: {label, kind: total|step, value}. Built from stacked columns, so it stays editable in every PowerPoint version."""

        def words(v: float, sign: str) -> str:
            v = v * 100 if percent else v
            n = digits + 1 if v and abs(v) < 0.5 * 10**-digits else digits  # a small step must not read 0.0
            return f"{v:{sign},.{n}f}" + ("%" if percent else "")

        base, total, up, down, texts, run = [], [], [], [], [], 0.0
        for x in steps:
            v = x["value"] / unit
            start, run = run, v if x["kind"] == "total" else run + v
            is_total = x["kind"] == "total"
            base.append(0 if is_total else min(start, run))
            total.append(v if is_total else 0)
            up.append(v if not is_total and v > 0 else 0)
            down.append(-v if not is_total and v < 0 else 0)
            texts.append(words(v, "" if is_total else "+"))
        peak = max(b + t + u + w for b, t, u, w in zip(base, total, up, down))
        _, high, step = st.axis_range([low, peak * 1.06], 5, zero=False)
        room = [(high - low) * (0.14 if bar else 0.09)] * len(steps)
        data = CategoryChartData()
        data.categories = [
            x["label"] if bar else x["label"].replace(" ", "\n", 1) if len(x["label"]) > 10 else x["label"]
            for x in steps
        ]  # two lines below a column
        for name, values in (("Base", base), ("Total", total), ("Increase", up), ("Decrease", down), ("Label", room)):
            data.add_series(name, values)
        c = self._chart(
            s,
            XL_CHART_TYPE.BAR_STACKED if bar else XL_CHART_TYPE.COLUMN_STACKED,
            box,
            data,
            alt,
            "0%" if percent else "#,##0.0" if step % 1 else "#,##0",
            legend=True,
            low=low,
            high=high + step * (1 if peak * 1.06 + room[0] > high else 0),
            step=step,
            size=size,
            reverse=bar,
            axis=not bar,
        )
        plot = c.plots[0]
        plot.gap_width, plot.overlap = 35, 100
        if not bar:  # keep the names horizontal, on two lines when needed
            c.category_axis.tick_labels.font.size = Pt(size - 1)
            c.category_axis._element.find(qn("c:txPr")).find(qn("a:bodyPr")).set("rot", "0")
            self._skip(c, 1)
        for item, color in zip(plot.series, (None, "blue", "teal", "red", None)):
            self._fill(item, color)
        for i, t in enumerate(texts):
            label = plot.series[4].points[i].data_label
            label.has_text_frame = True
            label.text_frame.text = t
            f = label.text_frame.paragraphs[0].runs[0].font
            f.size = Pt(size)
            paint(f.color, "ink")
            label.position = XL_LABEL_POSITION.INSIDE_BASE
        legend = c.legend._element
        for i in [
            k
            for k, values in reversed(list(enumerate((base, total, up, down, room))))
            if k in (0, 4) or not any(values)
        ]:
            entry = etree.fromstring(
                f'<c:legendEntry xmlns:c="{C}"><c:idx val="{i}"/><c:delete val="1"/></c:legendEntry>'
            )
            legend.find(qn("c:legendPos")).addnext(entry)
        return c

    def dots(
        self,
        s,
        box,
        groups: list[tuple[str, list[tuple], str]],
        x_fmt: str,
        y_fmt: str,
        alt: str,
        *,
        x_name: str | None = None,
        y_name: str | None = None,
        size: float = 12,
        marker: int = 9,
        x_high: float | None = None,
        **over,
    ):
        """Points are (x, y), or (x, y, name) or (x, y, name, side) with side right, left, above or below."""
        data = XyChartData()
        for name, points, _ in groups:
            series = data.add_series(name)
            for a, b, *_ in points:
                series.add_data_point(a, b)
        c = self._chart(s, XL_CHART_TYPE.XY_SCATTER, box, data, alt, y_fmt, legend=len(groups) > 1, size=size, **over)
        c.category_axis.tick_labels.number_format, c.category_axis.tick_labels.number_format_is_linked = x_fmt, False
        c.category_axis.minimum_scale = 0
        if x_high:
            c.category_axis.maximum_scale = x_high
        for axis, text in ((c.category_axis, x_name), (c.value_axis, y_name)):
            if text:
                axis.has_title = True
                axis.axis_title.text_frame.text = text
                f = axis.axis_title.text_frame.paragraphs[0].runs[0].font
                f.size, f.bold = Pt(size), False
                paint(f.color, st.INK2)
        sides = {
            "right": XL_LABEL_POSITION.RIGHT,
            "left": XL_LABEL_POSITION.LEFT,
            "above": XL_LABEL_POSITION.ABOVE,
            "below": XL_LABEL_POSITION.BELOW,
        }
        for item, (_, points, color) in zip(c.plots[0].series, groups):
            item.format.line.fill.background()
            item.marker.style, item.marker.size = XL_MARKER_STYLE.CIRCLE, marker
            item.marker.format.fill.solid()
            paint(item.marker.format.fill.fore_color, color)
            item.marker.format.line.fill.background()
            for i, (_, _, *more) in enumerate(points):
                if more:
                    label = item.points[i].data_label
                    label.has_text_frame = True
                    label.text_frame.text = more[0]
                    f = label.text_frame.paragraphs[0].runs[0].font
                    f.size = Pt(size)
                    paint(f.color, "ink")
                    label.position = sides[more[1] if len(more) > 1 else "right"]
                    self._label_size(
                        label,
                        (stringWidth(more[0], "Helvetica", size) + 9) / 72 / box[2],
                        (size * 1.25 + 5) / 72 / box[3],
                    )
        return c

    @staticmethod
    def _label_size(label, w: float, h: float) -> None:
        """Fixed size of a data label as a share of the chart. Without it PowerPoint breaks longer names into two lines."""
        ns, ns15 = (
            "http://schemas.openxmlformats.org/drawingml/2006/chart",
            "http://schemas.microsoft.com/office/drawing/2012/chart",
        )
        label._get_or_add_dLbl().append(
            etree.fromstring(
                f'<c:extLst xmlns:c="{ns}"><c:ext uri="{{CE6537A1-D6FC-4f65-9D91-7224C49458BB}}"'
                f' xmlns:c15="{ns15}"><c15:layout><c:manualLayout><c:w val="{w:.4f}"/><c:h'
                f' val="{h:.4f}"/></c:manualLayout></c15:layout></c:ext></c:extLst>'
            )
        )

    def tornado(
        self,
        s,
        box,
        rows: list[dict],
        base: float,
        alt: str,
        *,
        unit: float = 1e6,
        text=lambda v: f"{v:.1f}",
        size: float = 12,
        names: tuple[str, str] = ("Unfavorable value", "Favorable value"),
    ):
        """Bars around `base` for rows {label, low, high}. The labels show the result, the bars the change."""
        data = CategoryChartData()
        data.categories = [r["label"] for r in rows]
        for name, key in zip(names, ("low", "high")):
            data.add_series(name, [(r[key] - base) / unit for r in rows])
        reach = max(abs(r[k] - base) for r in rows for k in ("low", "high")) / unit * 1.25
        c = self._chart(
            s,
            XL_CHART_TYPE.BAR_CLUSTERED,
            box,
            data,
            alt,
            "0.0",
            legend=True,
            size=size,
            low=-reach,
            high=reach,
            axis=False,
            reverse=True,
        )
        plot = c.plots[0]
        plot.gap_width, plot.overlap = 45, 100
        for item, key, color in zip(plot.series, ("low", "high"), ("red", "teal")):
            self._fill(item, color)
            item.invert_if_negative = False
            for i, r in enumerate(rows):
                label = item.points[i].data_label
                label.has_text_frame = True
                label.text_frame.text = text(r[key])
                f = label.text_frame.paragraphs[0].runs[0].font
                f.size = Pt(size)
                paint(f.color, "ink")
                label.position = XL_LABEL_POSITION.OUTSIDE_END
        return c

    # drawings from shapes -------------------------------------------------------------------------
    def map(
        self,
        s,
        x: float,
        y: float,
        w: float,
        fills: dict[str, str],
        alt: str,
        *,
        other: str = st.LINE,
        label: dict[str, str] | None = None,
        size: float = 10,
    ) -> float:
        """Map of the United States from one editable shape per state. `fills` holds the colors, `label` the text colors of states that get their code.

        Returns the height."""
        shapes = json.loads((Path(__file__).parent / "us_states.json").read_text(encoding="utf-8"))
        scale = Inches(w) / shapes["width"]
        group = s.shapes.add_group_shape()
        group.name = alt.split(".")[0][:60]
        group._element.nvGrpSpPr.cNvPr.set("descr", alt)
        for n, (code, rings) in enumerate(shapes["states"].items()):
            xs, ys = [v for r in rings for v in r[::2]], [v for r in rings for v in r[1::2]]
            left, top, wide, high = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
            k = 100  # path units per map unit
            path = "".join(
                "".join(
                    f'<a:{"lnTo" if i else "moveTo"}><a:pt x="{(px - left) * k:.0f}"'
                    f' y="{(py - top) * k:.0f}"/></a:{"lnTo" if i else "moveTo"}>'
                    for i, (px, py) in enumerate(zip(r[::2], r[1::2]))
                )
                + "<a:close/>"
                for r in rings
            )
            color = fills.get(code, other)
            fill = (
                f'<a:srgbClr val="{color[1:]}"/>'
                if color.startswith("#")
                else (
                    "<a:schemeClr"
                    f' val="{ {"teal": "accent1", "blue": "accent2", "orange": "accent3", "muted": "accent6", "navy": "tx2"}[color]}"/>'
                )
            )
            group._element.append(
                etree.fromstring(
                    f'<p:sp xmlns:p="{P}" xmlns:a="{A}"><p:nvSpPr><p:cNvPr id="{5000 + n}" name="State'
                    f' {code}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off'
                    f' x="{Inches(x) + left * scale:.0f}" y="{Inches(y) + top * scale:.0f}"/><a:ext'
                    f' cx="{wide * scale:.0f}"'
                    f' cy="{high * scale:.0f}"/></a:xfrm><a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect'
                    f' l="0" t="0" r="r" b="b"/><a:pathLst><a:path w="{wide * k:.0f}"'
                    f' h="{high * k:.0f}">{path}</a:path></a:pathLst></a:custGeom><a:solidFill>{fill}</a:solidFill><a:ln'
                    ' w="6350"><a:solidFill><a:schemeClr val="bg1"/></a:solidFill></a:ln></p:spPr></p:sp>'
                )
            )
        height = shapes["height"] * scale
        frame = group._element.grpSpPr.get_or_add_xfrm()
        frame.clear()
        for tag, a, b in (
            ("off", Inches(x), Inches(y)),
            ("ext", Inches(w), int(height)),
            ("chOff", Inches(x), Inches(y)),
            ("chExt", Inches(w), int(height)),
        ):
            etree.SubElement(
                frame, qn(f"a:{tag}"), {("x" if "ff" in tag else "cx"): str(a), ("y" if "ff" in tag else "cy"): str(b)}
            )
        for code, ink in (label or {}).items():
            cx, cy = st.center(max(shapes["states"][code], key=len))
            cx, cy = Inches(x) + cx * scale, Inches(y) + cy * scale
            self.text(
                s,
                cx / 914400 - 0.3,
                cy / 914400 - 0.12,
                0.6,
                0.24,
                code,
                size=size,
                bold=True,
                color=ink,
                align="center",
                anchor="middle",
                name=f"Label {code}",
            )
        return height / 914400

    def roadmap(
        self,
        s,
        x: float,
        y: float,
        w: float,
        bars: list[dict],
        gates: list[dict],
        start: dt.date,
        end: dt.date,
        *,
        row: float = 0.42,
        label: float = 1.5,
    ) -> float:
        """Phases as bars {name, start, end, done} and gates {name, date} as diamonds on one time line. Returns the height."""
        at = lambda d: x + label + (d - start).days / (end - start).days * (w - label)
        high = 0.62 + row * len(bars)
        d = dt.date(start.year, (start.month - 1) // 3 * 3 + 1, 1)
        while d <= end:
            if d >= start:
                line = s.shapes.add_connector(1, Inches(at(d)), Inches(y + 0.3), Inches(at(d)), Inches(y + high))
                paint(line.line.color, st.LINE)
                line.line.width, line.name = Pt(0.75), f"Quarter {d:%Y-%m}"
                line._element.remove(line._element.find(qn("p:style")))  # its style adds a shadow
                self.text(
                    s,
                    at(d) + 0.05,
                    y,
                    1.2,
                    0.28,
                    f"Q{(d.month + 2) // 3} {d.year}" if d.month == 1 or d == start else f"Q{(d.month + 2) // 3}",
                    size=11,
                    color=st.INK2,
                    name="Quarter",
                )
            d = dt.date(d.year + (d.month == 10), d.month % 12 + 3 if d.month != 10 else 1, 1)
        for i, b in enumerate(bars):
            top = y + 0.42 + i * row
            self.text(
                s,
                x,
                top,
                label - 0.1,
                row - 0.12,
                b["name"],
                size=14,
                bold=True,
                anchor="middle",
                name=f"Phase {b['name']}",
            )
            whole = self.card(
                s, at(b["start"]), top + 0.03, at(b["end"]) - at(b["start"]), row - 0.2, "muted", f"{b['name']} time"
            )
            whole.adjustments[0] = 0.2
            if b.get("done"):
                part = self.card(
                    s,
                    at(b["start"]),
                    top + 0.03,
                    (at(b["end"]) - at(b["start"])) * b["done"],
                    row - 0.2,
                    "teal",
                    f"{b['name']} done",
                )
                part.adjustments[0] = 0.2
        for g in gates:
            shape = s.shapes.add_shape(
                MSO_SHAPE.DIAMOND,
                Inches(at(g["date"]) - 0.11),
                Inches(y + 0.42 + g["row"] * row + 0.02),
                Inches(0.22),
                Inches(0.22),
            )
            shape.fill.solid()
            paint(shape.fill.fore_color, "orange")
            paint(shape.line.color, "white")
            shape.shadow.inherit = False
            shape.name = g["name"]
        return high

    def save(self) -> bytes:
        """Writes the sections and returns the file."""
        root = self.prs.part._element
        ext = root.find(qn("p:extLst"))
        if ext is None:
            ext = etree.SubElement(root, qn("p:extLst"))
        entry = etree.SubElement(ext, qn("p:ext"), uri="{521415D9-36F7-43E2-AB2F-B90AF26B5E84}")
        sections = etree.SubElement(entry, f"{{{P14}}}sectionLst", nsmap={"p14": P14})
        for name, ids in self.sections:
            if ids:
                item = etree.SubElement(sections, f"{{{P14}}}section", name=name, id=f"{{{str(uuid.uuid4()).upper()}}}")
                members = etree.SubElement(item, f"{{{P14}}}sldIdLst")
                for i in ids:
                    etree.SubElement(members, f"{{{P14}}}sldId", id=str(i))
        out = io.BytesIO()
        self.prs.save(out)
        return out.getvalue()
