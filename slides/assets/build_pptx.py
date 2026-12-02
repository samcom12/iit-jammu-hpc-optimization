#!/usr/bin/env python3
"""Build a native 16:9 PowerPoint deck from slides/HPC_Optimization_IIT_Jammu.html.

Parses the HTML5 slide deck using Python's stdlib html.parser and renders all
36 slides, cards, tables, monospace profiler terminals with syntax highlights,
KPI rows, module/stage pills, embedded 300-DPI PNG charts, Slide 3's SVG via
cairosvg, and speaker notes into native python-pptx shapes.
"""

from __future__ import annotations

import argparse
import html as html_mod
import math
import os
import re
import tempfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cairosvg
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Emu, Inches, Pt


# ---------------------------------------------------------------------------
# Canvas & Theme Constants (matching CSS :root in HPC_Optimization_IIT_Jammu.html)
# ---------------------------------------------------------------------------
SLIDE_W_IN = 13.333
SLIDE_H_IN = 7.500
MARGIN_X_IN = 0.50
CONTENT_W_IN = SLIDE_W_IN - 2 * MARGIN_X_IN  # 12.333 in

FONT_SANS = "DejaVu Sans"
FONT_MONO = "DejaVu Sans Mono"

BG_NAVY = RGBColor(0x0B, 0x11, 0x20)        # #0B1120
SURFACE = RGBColor(0x11, 0x18, 0x27)        # #111827
SURFACE2 = RGBColor(0x1E, 0x29, 0x3B)       # #1E293B
CODE_BG = RGBColor(0x02, 0x06, 0x17)        # #020617
BORDER_SLATE = RGBColor(0x33, 0x41, 0x55)   # #334155
DIVIDER_SLATE = RGBColor(0x1E, 0x29, 0x3B)  # #1E293B

TEXT_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
TEXT_HEAD = RGBColor(0xF8, 0xFA, 0xFC)
TEXT_MAIN = RGBColor(0xF1, 0xF5, 0xF9)
TEXT_BODY = RGBColor(0xCB, 0xD5, 0xE1)
TEXT_TABLE = RGBColor(0xE2, 0xE8, 0xF0)
TEXT_MUTED = RGBColor(0x94, 0xA3, 0xB8)
TEXT_CODE = RGBColor(0xBA, 0xE6, 0xFD)

ACCENT_CYAN = RGBColor(0x38, 0xBD, 0xF8)    # #38BDF8
ACCENT_GREEN = RGBColor(0x34, 0xD3, 0x99)   # #34D399
ACCENT_AMBER = RGBColor(0xFB, 0xBF, 0x24)   # #FBBF24
ACCENT_ROSE = RGBColor(0xFB, 0x71, 0x85)    # #FB7185
ACCENT_VIOLET = RGBColor(0xA7, 0x8B, 0xFA)  # #A78BFA
ACCENT_DIM = RGBColor(0x64, 0x74, 0x8B)     # #64748B

CARD_STYLES: Dict[str, Tuple[RGBColor, RGBColor]] = {
    "default": (SURFACE, BORDER_SLATE),
    "highlight-cyan": (RGBColor(0x0F, 0x27, 0x3B), RGBColor(0x28, 0x8B, 0xBA)),
    "highlight-amber": (RGBColor(0x2A, 0x1F, 0x10), RGBColor(0xB8, 0x88, 0x1A)),
    "highlight-emerald": (RGBColor(0x0C, 0x29, 0x25), RGBColor(0x24, 0x96, 0x70)),
    "highlight-rose": (RGBColor(0x2B, 0x12, 0x21), RGBColor(0xB8, 0x4E, 0x62)),
}

MODULE_PILL_STYLES: Dict[str, Tuple[RGBColor, RGBColor, RGBColor]] = {
    "default": (RGBColor(0x0F, 0x29, 0x40), ACCENT_CYAN, ACCENT_CYAN),
    "of": (RGBColor(0x2B, 0x20, 0x0E), ACCENT_AMBER, ACCENT_AMBER),
    "gmx": (RGBColor(0x0D, 0x2B, 0x24), ACCENT_GREEN, ACCENT_GREEN),
    "lab": (RGBColor(0x1E, 0x19, 0x36), ACCENT_VIOLET, ACCENT_VIOLET),
}

HL_COLORS: Dict[str, Tuple[RGBColor, bool]] = {
    "hl-cyan": (ACCENT_CYAN, True),
    "hl-green": (ACCENT_GREEN, True),
    "hl-amber": (ACCENT_AMBER, True),
    "hl-rose": (ACCENT_ROSE, True),
    "hl-dim": (ACCENT_DIM, False),
}

CSS_VAR_COLORS: Dict[str, RGBColor] = {
    "var(--accent)": ACCENT_CYAN,
    "var(--emerald)": ACCENT_GREEN,
    "var(--amber)": ACCENT_AMBER,
    "var(--rose)": ACCENT_ROSE,
    "var(--violet)": ACCENT_VIOLET,
    "var(--muted)": TEXT_MUTED,
    "var(--text)": TEXT_MAIN,
}


# ---------------------------------------------------------------------------
# Lightweight HTML DOM AST (stdlib html.parser)
# ---------------------------------------------------------------------------
VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}

SVG_SELF_CLOSING = {
    "rect", "line", "circle", "ellipse", "polygon", "polyline", "path",
    "stop", "use",
}


@dataclass
class Node:
    tag: str
    attrs: Dict[str, str] = field(default_factory=dict)
    children: List["Node"] = field(default_factory=list)
    text: str = ""
    raw_svg: str = ""

    def classes(self) -> List[str]:
        return self.attrs.get("class", "").split()

    def has_class(self, cls: str) -> bool:
        return cls in self.classes()

    def find_all(self, tag: Optional[str] = None, cls: Optional[str] = None) -> List["Node"]:
        out: List[Node] = []
        for ch in self.children:
            if ch.tag == "#text":
                continue
            tag_ok = tag is None or ch.tag == tag
            cls_ok = cls is None or ch.has_class(cls)
            if tag_ok and cls_ok:
                out.append(ch)
            out.extend(ch.find_all(tag, cls))
        return out

    def find_first(self, tag: Optional[str] = None, cls: Optional[str] = None) -> Optional["Node"]:
        res = self.find_all(tag, cls)
        return res[0] if res else None

    def child_elements(self) -> List["Node"]:
        return [c for c in self.children if c.tag != "#text"]

    def plain_text(self) -> str:
        if self.tag == "#text":
            return self.text
        if self.tag == "br":
            return "\n"
        return "".join(c.plain_text() for c in self.children)


class SlideHTMLParser(HTMLParser):
    """Parse HTML into a DOM tree, preserving raw SVG markup cleanly."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.root = Node("root")
        self.stack: List[Node] = [self.root]
        self._in_svg = False
        self._svg_depth = 0
        self._svg_buf: List[str] = []
        self._svg_node: Optional[Node] = None

    def _fmt_attrs(self, attrs: List[Tuple[str, Optional[str]]]) -> str:
        parts = []
        for k, v in attrs:
            if v is None:
                parts.append(k)
            else:
                esc = v.replace('"', "&quot;")
                parts.append(f'{k}="{esc}"')
        return (" " + " ".join(parts)) if parts else ""

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag_l = tag.lower()
        attr_dict = {k: (v if v is not None else "") for k, v in attrs}

        if self._in_svg:
            self._svg_depth += 1
            self._svg_buf.append(f"<{tag}{self._fmt_attrs(attrs)}>")
            return

        if tag_l == "svg":
            node = Node("svg", attr_dict)
            self.stack[-1].children.append(node)
            self._in_svg = True
            self._svg_depth = 1
            self._svg_node = node
            self._svg_buf = [f"<svg{self._fmt_attrs(attrs)}>"]
            return

        node = Node(tag_l, attr_dict)
        self.stack[-1].children.append(node)
        if tag_l not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag_l = tag.lower()
        if self._in_svg:
            self._svg_buf.append(f"<{tag}{self._fmt_attrs(attrs)}/>")
            return
        attr_dict = {k: (v if v is not None else "") for k, v in attrs}
        node = Node(tag_l, attr_dict)
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if self._in_svg:
            self._svg_buf.append(f"</{tag}>")
            self._svg_depth -= 1
            if self._svg_depth == 0 and self._svg_node is not None:
                self._svg_node.raw_svg = "".join(self._svg_buf)
                self._in_svg = False
                self._svg_node = None
                self._svg_buf = []
            return

        if tag_l in VOID_TAGS:
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag_l:
                del self.stack[i:]
                break

    def handle_data(self, data: str) -> None:
        if self._in_svg:
            self._svg_buf.append(data)
            return
        if data:
            self.stack[-1].children.append(Node("#text", text=data))

    def handle_entityref(self, name: str) -> None:
        ch = html_mod.unescape(f"&{name};")
        if self._in_svg:
            self._svg_buf.append(f"&{name};")
        else:
            self.stack[-1].children.append(Node("#text", text=ch))

    def handle_charref(self, name: str) -> None:
        ch = html_mod.unescape(f"&#{name};")
        if self._in_svg:
            self._svg_buf.append(f"&#{name};")
        else:
            self.stack[-1].children.append(Node("#text", text=ch))


def parse_slides(html_path: Path) -> List[Node]:
    """Parse all <section class='slide'> elements from the HTML file."""
    parser = SlideHTMLParser()
    parser.feed(html_path.read_text(encoding="utf-8"))
    parser.close()
    return [n for n in parser.root.find_all("section", "slide")]


# ---------------------------------------------------------------------------
# Rich Text Run Extraction & Sizing Helpers
# ---------------------------------------------------------------------------
@dataclass
class RunSpec:
    text: str
    color: RGBColor
    size_pt: float
    bold: bool = False
    italic: bool = False
    mono: bool = False


def parse_inline_color(style_str: str, fallback: RGBColor) -> RGBColor:
    """Resolve CSS var(...) or #rrggbb color from an inline style string."""
    m = re.search(r"color\s*:\s*([^;]+)", style_str)
    if not m:
        return fallback
    val = m.group(1).strip().lower()
    if val in CSS_VAR_COLORS:
        return CSS_VAR_COLORS[val]
    hx = re.match(r"^#([0-9a-f]{6})$", val)
    if hx:
        h = hx.group(1)
        return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    return fallback


def extract_runs(
    node: Node,
    base_color: RGBColor,
    base_size: float,
    bold: bool = False,
    italic: bool = False,
    mono: bool = False,
    preserve_ws: bool = False,
) -> List[RunSpec]:
    """Flatten inline HTML children into styled RunSpec objects."""
    runs: List[RunSpec] = []

    def walk(n: Node, col: RGBColor, sz: float, b: bool, it: bool, mn: bool) -> None:
        if n.tag == "#text":
            txt = n.text if preserve_ws else re.sub(r"\s+", " ", n.text)
            if txt:
                runs.append(RunSpec(txt, col, sz, b, it, mn))
            return
        if n.tag == "br":
            runs.append(RunSpec("\n", col, sz, b, it, mn))
            return

        nc, nsz, nb, nit, nmn = col, sz, b, it, mn
        if n.tag in ("strong", "b"):
            nb = True
            if col in (TEXT_BODY, TEXT_TABLE, TEXT_MAIN, TEXT_MUTED):
                nc = TEXT_WHITE
        elif n.tag in ("em", "i"):
            nit = True
        elif n.tag == "code":
            nmn = True
            nsz = max(7.5, sz * 0.90)
            if col in (TEXT_BODY, TEXT_TABLE, TEXT_MAIN, TEXT_HEAD, TEXT_WHITE):
                nc = TEXT_CODE
        elif n.tag == "span":
            for cls in n.classes():
                if cls in HL_COLORS:
                    nc, nb = HL_COLORS[cls]
            if "style" in n.attrs:
                nc = parse_inline_color(n.attrs["style"], nc)

        for ch in n.children:
            walk(ch, nc, nsz, nb, nit, nmn)

    for ch in node.children:
        walk(ch, base_color, base_size, bold, italic, mono)

    if not preserve_ws and runs:
        runs[0].text = runs[0].text.lstrip(" ")
        runs[-1].text = runs[-1].text.rstrip(" ")
        runs = [r for r in runs if r.text]
    elif preserve_ws and runs:
        while runs and runs[-1].text == "\n":
            runs.pop()
        if runs and runs[-1].text.endswith("\n"):
            runs[-1].text = runs[-1].text[:-1]
    return runs


def add_runs_to_paragraph(p, runs: List[RunSpec], line_spacing: float = 1.25) -> None:
    """Populate a python-pptx paragraph from RunSpec items."""
    p.line_spacing = line_spacing
    for rs in runs:
        run = p.add_run()
        run.text = rs.text
        run.font.name = FONT_MONO if rs.mono else FONT_SANS
        run.font.size = Pt(rs.size_pt)
        run.font.bold = rs.bold
        run.font.italic = rs.italic
        run.font.color.rgb = rs.color


def estimate_wrapped_lines(runs: List[RunSpec], width_in: float, default_pt: float) -> int:
    """Conservatively estimate how many visual lines a run sequence wraps into."""
    if width_in <= 0.1:
        return 1
    total_lines = 0
    cur_line_w = 0.0
    text_all = "".join(r.text for r in runs)
    if not text_all.strip():
        return 1
    # Walk word by word preserving explicit newlines
    for raw_line in text_all.split("\n"):
        words = raw_line.split(" ")
        cur_line_w = 0.0
        lines_here = 1
        char_w = (default_pt * 0.56) / 72.0
        space_w = char_w * 0.65
        for idx, w in enumerate(words):
            ww = len(w) * char_w
            add_w = ww + (space_w if cur_line_w > 0 else 0.0)
            if cur_line_w > 0 and cur_line_w + add_w > width_in:
                lines_here += 1
                cur_line_w = ww
            else:
                cur_line_w += add_w
        total_lines += lines_here
    return max(1, total_lines)


# ---------------------------------------------------------------------------
# XML Styling Primitives for python-pptx
# ---------------------------------------------------------------------------
def set_slide_background(slide, color: RGBColor) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def set_shape_style(
    shape,
    fill_color: Optional[RGBColor] = None,
    border_color: Optional[RGBColor] = None,
    border_pt: float = 1.0,
    corner_radius: Optional[float] = None,
) -> None:
    if fill_color is not None:
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill_color
    else:
        shape.fill.background()

    if border_color is not None:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()

    if corner_radius is not None and len(shape.adjustments) > 0:
        shape.adjustments[0] = corner_radius


def set_bullet_xml(paragraph, bullet_color: RGBColor = ACCENT_CYAN) -> None:
    """Attach native PowerPoint bullet styling with clean hanging indent."""
    pPr = paragraph._p.get_or_add_pPr()
    pPr.set("marL", str(Emu(Inches(0.20))))
    pPr.set("indent", str(Emu(Inches(-0.16))))
    for child in list(pPr):
        if child.tag in (qn("a:buNone"), qn("a:buChar"), qn("a:buClr")):
            pPr.remove(child)
    buClr = OxmlElement("a:buClr")
    srgb = OxmlElement("a:srgbClr")
    srgb.set("val", f"{bullet_color[0]:02X}{bullet_color[1]:02X}{bullet_color[2]:02X}")
    buClr.append(srgb)
    buChar = OxmlElement("a:buChar")
    buChar.set("char", "•")
    pPr.append(buClr)
    pPr.append(buChar)


def set_cell_borders(
    cell,
    bottom_hex: str = "334155",
    bottom_pt: float = 0.75,
    side_hex: Optional[str] = None,
) -> None:
    """Override default Office table theme borders with clean dark-slate lines."""
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        for old in tcPr.findall(qn(tag)):
            tcPr.remove(old)

    def _make_ln(tag_name: str, hex_col: Optional[str], pt_w: float) -> OxmlElement:
        ln = OxmlElement(tag_name)
        ln.set("w", str(int(pt_w * 12700)))
        if hex_col is None:
            ln.append(OxmlElement("a:noFill"))
        else:
            sf = OxmlElement("a:solidFill")
            clr = OxmlElement("a:srgbClr")
            clr.set("val", hex_col)
            sf.append(clr)
            ln.append(sf)
        return ln

    tcPr.append(_make_ln("a:lnL", side_hex, 0.5))
    tcPr.append(_make_ln("a:lnR", side_hex, 0.5))
    tcPr.append(_make_ln("a:lnT", None, 0.5))
    tcPr.append(_make_ln("a:lnB", bottom_hex, bottom_pt))


def set_cell_margins(cell, lr_in: float = 0.09, tb_in: float = 0.05) -> None:
    cell.margin_left = Inches(lr_in)
    cell.margin_right = Inches(lr_in)
    cell.margin_top = Inches(tb_in)
    cell.margin_bottom = Inches(tb_in)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE


# ---------------------------------------------------------------------------
# Slide Chrome (Top Bar, Module Pill, Stage Bar, Footer)
# ---------------------------------------------------------------------------
def get_module_theme(slide_node: Node) -> Tuple[str, RGBColor]:
    pill = slide_node.find_first("span", "module-pill")
    if pill:
        for cls in pill.classes():
            if cls in MODULE_PILL_STYLES:
                return cls, MODULE_PILL_STYLES[cls][1]
    return "default", ACCENT_CYAN


def add_pill_shape(
    pptx_slide,
    text: str,
    x: float,
    y: float,
    h: float,
    fill_col: RGBColor,
    border_col: RGBColor,
    text_col: RGBColor,
    font_pt: float = 8.5,
    bold: bool = True,
    uppercase: bool = False,
    mono: bool = False,
    radius: float = 0.45,
    min_w: float = 0.65,
) -> float:
    """Create a snug rounded pill shape and return its rendered width in inches."""
    label = text.upper() if uppercase else text
    char_in = (font_pt * (0.62 if mono else 0.54)) / 72.0
    w = max(min_w, len(label) * char_in + 0.28)
    shp = pptx_slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)
    )
    set_shape_style(shp, fill_col, border_col, border_pt=0.9, corner_radius=radius)
    tf = shp.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.08)
    tf.margin_right = Inches(0.08)
    tf.margin_top = Inches(0.01)
    tf.margin_bottom = Inches(0.01)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = label
    run.font.name = FONT_MONO if mono else FONT_SANS
    run.font.size = Pt(font_pt)
    run.font.bold = bold
    run.font.color.rgb = text_col
    return w


def render_chrome(
    pptx_slide, slide_node: Node, slide_num: int, total_slides: int
) -> RGBColor:
    """Render background, top accent rule, module pill, stage bar, and footer."""
    set_slide_background(pptx_slide, BG_NAVY)
    theme_key, accent_col = get_module_theme(slide_node)

    # Subtle top accent bar
    top_rule = pptx_slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(SLIDE_W_IN), Inches(0.045)
    )
    set_shape_style(top_rule, fill_color=accent_col, border_color=None)

    # Header bar
    header = slide_node.find_first("div", "slide-header")
    if header:
        pill = header.find_first("span", "module-pill")
        if pill:
            p_cls = "default"
            for c in pill.classes():
                if c in MODULE_PILL_STYLES:
                    p_cls = c
            p_fill, p_bdr, p_txt = MODULE_PILL_STYLES[p_cls]
            add_pill_shape(
                pptx_slide,
                pill.plain_text().strip(),
                MARGIN_X_IN,
                0.17,
                0.31,
                p_fill,
                p_bdr,
                p_txt,
                font_pt=9.2,
                bold=True,
                uppercase=True,
                radius=0.50,
            )

        stage_bar = header.find_first("span", "stage-bar")
        if stage_bar:
            steps = stage_bar.find_all("span", "stage-step")
            right_cursor = SLIDE_W_IN - MARGIN_X_IN
            if steps:
                for st in reversed(steps):
                    on = st.has_class("on")
                    s_fill = RGBColor(0x12, 0x33, 0x4D) if on else SURFACE2
                    s_bdr = ACCENT_CYAN if on else BORDER_SLATE
                    s_txt = RGBColor(0xE0, 0xF2, 0xFE) if on else TEXT_MUTED
                    txt = st.plain_text().strip()
                    est_w = max(0.80, len(txt) * (9.0 * 0.54 / 72.0) + 0.26)
                    add_pill_shape(
                        pptx_slide,
                        txt,
                        right_cursor - est_w,
                        0.17,
                        0.30,
                        s_fill,
                        s_bdr,
                        s_txt,
                        font_pt=9.0,
                        bold=on,
                        radius=0.18,
                        min_w=est_w,
                    )
                    right_cursor -= est_w + 0.08
            else:
                txt = stage_bar.plain_text().strip()
                if txt:
                    est_w = max(1.5, len(txt) * (9.2 * 0.61 / 72.0) + 0.30)
                    add_pill_shape(
                        pptx_slide,
                        txt,
                        right_cursor - est_w,
                        0.17,
                        0.30,
                        SURFACE2,
                        BORDER_SLATE,
                        TEXT_CODE,
                        font_pt=9.2,
                        bold=False,
                        mono=True,
                        radius=0.18,
                        min_w=est_w,
                    )

    # Header horizontal rule
    h_div = pptx_slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(MARGIN_X_IN),
        Inches(0.56),
        Inches(CONTENT_W_IN),
        Inches(0.012),
    )
    set_shape_style(h_div, fill_color=DIVIDER_SLATE, border_color=None)

    # Footer horizontal rule & labels
    f_div = pptx_slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(MARGIN_X_IN),
        Inches(7.02),
        Inches(CONTENT_W_IN),
        Inches(0.012),
    )
    set_shape_style(f_div, fill_color=DIVIDER_SLATE, border_color=None)

    footer = slide_node.find_first("div", "slide-footer")
    left_txt = ""
    right_txt = f"Slide {slide_num} / {total_slides}"
    if footer:
        spans = [c for c in footer.child_elements() if c.tag == "span"]
        if len(spans) >= 1:
            left_txt = spans[0].plain_text().strip()
        if len(spans) >= 2:
            right_txt = spans[1].plain_text().strip()

    lbox = pptx_slide.shapes.add_textbox(
        Inches(MARGIN_X_IN), Inches(7.05), Inches(10.3), Inches(0.32)
    )
    ltf = lbox.text_frame
    ltf.margin_left = ltf.margin_top = ltf.margin_bottom = Inches(0)
    lp = ltf.paragraphs[0]
    lr = lp.add_run()
    lr.text = left_txt
    lr.font.name = FONT_SANS
    lr.font.size = Pt(9.6)
    lr.font.color.rgb = TEXT_MUTED

    rbox = pptx_slide.shapes.add_textbox(
        Inches(SLIDE_W_IN - MARGIN_X_IN - 2.0), Inches(7.05), Inches(2.0), Inches(0.32)
    )
    rtf = rbox.text_frame
    rtf.margin_right = rtf.margin_top = rtf.margin_bottom = Inches(0)
    rp = rtf.paragraphs[0]
    rp.alignment = PP_ALIGN.RIGHT
    rr = rp.add_run()
    rr.text = right_txt
    rr.font.name = FONT_SANS
    rr.font.size = Pt(9.6)
    rr.font.color.rgb = TEXT_MUTED

    return accent_col


# ---------------------------------------------------------------------------
# Block Height Estimation & Component Renderers
# ---------------------------------------------------------------------------
def classify_card(card_node: Node) -> Tuple[RGBColor, RGBColor]:
    for cls in card_node.classes():
        if cls in CARD_STYLES:
            return CARD_STYLES[cls]
    return CARD_STYLES["default"]


def pre_accent_color(pre_node: Node) -> RGBColor:
    if pre_node.has_class("amber"):
        return ACCENT_AMBER
    if pre_node.has_class("emerald"):
        return ACCENT_GREEN
    if pre_node.has_class("rose"):
        return ACCENT_ROSE
    return ACCENT_CYAN


def fit_pre_font_size(
    pre_node: Node, box_w: float, max_h: float, min_pt: float = 8.4, max_pt: float = 11.4
) -> Tuple[float, float]:
    """Compute monospace font size (pt) and rendered box height (in) for a <pre>."""
    txt = pre_node.plain_text().rstrip("\n")
    lines = txt.splitlines() or [""]
    n_lines = len(lines)
    max_chars = max(len(l) for l in lines)

    inner_w = max(1.0, box_w - 0.16)
    pt = max_pt
    if max_chars > 0:
        width_limited = (inner_w * 72.0) / (max_chars * 0.602)
        pt = min(pt, width_limited)

    line_mult = 1.26
    height_limited = ((max_h - 0.24) * 72.0) / (n_lines * line_mult)
    pt = min(pt, height_limited)
    pt = max(min_pt, min(max_pt, pt))

    needed_h = n_lines * (pt * line_mult / 72.0) + 0.26
    return round(pt, 2), min(max_h, max(0.50, needed_h))


def render_pre_block(
    pptx_slide, pre_node: Node, x: float, y: float, w: float, h: float, pt_size: float
) -> None:
    """Render a dark terminal <pre class='prof'> box with colored left accent bar."""
    bg = pptx_slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)
    )
    set_shape_style(bg, fill_color=CODE_BG, border_color=SURFACE2, border_pt=0.9, corner_radius=0.03)

    accent = pre_accent_color(pre_node)
    bar = pptx_slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(x + 0.01),
        Inches(y + 0.03),
        Inches(0.045),
        Inches(max(0.15, h - 0.06)),
    )
    set_shape_style(bar, fill_color=accent, border_color=None)

    tb = pptx_slide.shapes.add_textbox(
        Inches(x + 0.10), Inches(y + 0.06), Inches(max(0.5, w - 0.14)), Inches(max(0.2, h - 0.12))
    )
    tf = tb.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)

    runs = extract_runs(
        pre_node,
        base_color=TEXT_TABLE,
        base_size=pt_size,
        mono=True,
        preserve_ws=True,
    )
    p = tf.paragraphs[0]
    add_runs_to_paragraph(p, runs, line_spacing=1.22)


def render_kpi_row(
    pptx_slide, kpi_row_node: Node, x: float, y: float, w: float, h: float
) -> None:
    """Render a horizontal row of KPI cards."""
    kpis = [c for c in kpi_row_node.child_elements() if c.has_class("kpi")]
    if not kpis:
        return
    gap = 0.16
    n = len(kpis)
    kw = (w - gap * (n - 1)) / n

    for idx, kpi in enumerate(kpis):
        kx = x + idx * (kw + gap)
        shp = pptx_slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(kx), Inches(y), Inches(kw), Inches(h)
        )
        set_shape_style(shp, fill_color=SURFACE2, border_color=BORDER_SLATE, border_pt=1.0, corner_radius=0.06)

        val_node = kpi.find_first("div", "val")
        lbl_node = kpi.find_first("div", "lbl")

        val_col = ACCENT_CYAN
        if val_node:
            if val_node.has_class("emerald"):
                val_col = ACCENT_GREEN
            elif val_node.has_class("amber"):
                val_col = ACCENT_AMBER
            elif val_node.has_class("rose"):
                val_col = ACCENT_ROSE

        tb = pptx_slide.shapes.add_textbox(
            Inches(kx + 0.14), Inches(y + 0.10), Inches(kw - 0.28), Inches(h - 0.20)
        )
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)

        p0 = tf.paragraphs[0]
        p0.space_after = Pt(5)
        if val_node:
            r0 = p0.add_run()
            r0.text = val_node.plain_text().strip()
            r0.font.name = FONT_SANS
            r0.font.size = Pt(25 if n >= 4 else 27)
            r0.font.bold = True
            r0.font.color.rgb = val_col

        if lbl_node:
            p1 = tf.add_paragraph()
            runs = extract_runs(lbl_node, TEXT_MUTED, 10.8, preserve_ws=False)
            # Replace newline breaks cleanly
            add_runs_to_paragraph(p1, runs, line_spacing=1.24)


def estimate_table_height(table_node: Node, w: float, body_pt: float = 10.5) -> Tuple[float, List[float]]:
    """Compute column widths and natural height for a <table>."""
    rows = table_node.find_all("tr")
    if not rows:
        return 1.0, [w]
    n_cols = max(len([c for c in r.child_elements() if c.tag in ("th", "td")]) for r in rows)
    col_max_len = [8] * n_cols
    for r in rows:
        cells = [c for c in r.child_elements() if c.tag in ("th", "td")]
        for ci, cell in enumerate(cells):
            col_max_len[ci] = max(col_max_len[ci], len(cell.plain_text().strip()))

    weights = [max(8.0, min(52.0, float(l))) for l in col_max_len]
    total_w = sum(weights)
    col_widths = [w * (wt / total_w) for wt in weights]

    total_h = 0.0
    for ri, r in enumerate(rows):
        cells = [c for c in r.child_elements() if c.tag in ("th", "td")]
        max_lines = 1
        for ci, cell in enumerate(cells):
            pt = body_pt if ri > 0 else body_pt + 0.3
            runs = extract_runs(cell, TEXT_TABLE, pt)
            lines = estimate_wrapped_lines(runs, col_widths[ci] - 0.18, pt)
            max_lines = max(max_lines, lines)
        row_h = max(0.42 if body_pt >= 10.8 else 0.34, max_lines * (body_pt * 1.36 / 72.0) + 0.18)
        total_h += row_h
    return total_h, col_widths


def render_table(
    pptx_slide, table_node: Node, x: float, y: float, w: float, max_h: float, body_pt: float = 12.2
) -> float:
    """Render a native python-pptx table with dark slate header and row highlights."""
    rows = table_node.find_all("tr")
    if not rows:
        return 0.0
    n_rows = len(rows)
    n_cols = max(len([c for c in r.child_elements() if c.tag in ("th", "td")]) for r in rows)

    est_h, col_widths = estimate_table_height(table_node, w, body_pt=body_pt)
    if est_h > max_h and body_pt > 9.4:
        body_pt = max(9.4, body_pt * (max_h / est_h) ** 0.7)
        est_h, col_widths = estimate_table_height(table_node, w, body_pt=body_pt)

    tbl_h = min(max_h, est_h)
    tbl_shape = pptx_slide.shapes.add_table(
        n_rows, n_cols, Inches(x), Inches(y), Inches(w), Inches(tbl_h)
    )
    tbl = tbl_shape.table
    tbl.first_row = False
    tbl.horz_banding = False
    tbl.vert_banding = False

    for ci, cw in enumerate(col_widths):
        tbl.columns[ci].width = Inches(cw)

    # Calculate per-row heights proportionally within tbl_h
    raw_row_hs: List[float] = []
    for ri, r in enumerate(rows):
        cells = [c for c in r.child_elements() if c.tag in ("th", "td")]
        max_lines = 1
        for ci, cell in enumerate(cells):
            pt = body_pt if ri > 0 else body_pt + 0.3
            runs = extract_runs(cell, TEXT_TABLE, pt)
            lines = estimate_wrapped_lines(runs, col_widths[ci] - 0.18, pt)
            max_lines = max(max_lines, lines)
        raw_row_hs.append(max(0.42 if body_pt >= 10.8 else 0.32, max_lines * (body_pt * 1.34 / 72.0) + 0.16))

    sum_rh = sum(raw_row_hs) or 1.0
    scale = tbl_h / sum_rh

    for ri, r in enumerate(rows):
        tbl.rows[ri].height = Inches(raw_row_hs[ri] * scale)
        is_header = ri == 0 and any(c.tag == "th" for c in r.child_elements())
        is_win = r.has_class("win")
        is_warn = r.has_class("warn")

        if is_header:
            row_fill = SURFACE2
            row_bdr = "334155"
            bdr_pt = 1.0
        elif is_win:
            row_fill = RGBColor(0x10, 0x2B, 0x27)
            row_bdr = "249670"
            bdr_pt = 0.75
        elif is_warn:
            row_fill = RGBColor(0x2B, 0x14, 0x22)
            row_bdr = "B84E62"
            bdr_pt = 0.75
        else:
            row_fill = SURFACE if ri % 2 == 1 else RGBColor(0x0E, 0x16, 0x26)
            row_bdr = "1E293B"
            bdr_pt = 0.6

        cells = [c for c in r.child_elements() if c.tag in ("th", "td")]
        for ci in range(n_cols):
            cell = tbl.cell(ri, ci)
            cell.fill.solid()
            cell.fill.fore_color.rgb = row_fill
            set_cell_borders(cell, bottom_hex=row_bdr, bottom_pt=bdr_pt)
            set_cell_margins(cell, lr_in=0.09, tb_in=0.04)

            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            if ci < len(cells):
                cnode = cells[ci]
                if is_header:
                    runs = extract_runs(cnode, ACCENT_CYAN, body_pt + 0.3, bold=True)
                else:
                    runs = extract_runs(cnode, TEXT_TABLE, body_pt, bold=is_win)
                add_runs_to_paragraph(p, runs, line_spacing=1.18)

    return tbl_h


def estimate_card_natural_height(
    card_node: Node, w: float, prose_pt: float = 13.6
) -> float:
    """Estimate natural height of a card and its children so columns distribute nicely."""
    inner_w = max(1.0, w - 0.36)
    total = 0.32  # top+bottom card padding
    children = card_node.child_elements()
    for idx, ch in enumerate(children):
        if idx > 0:
            total += 0.10
        if ch.tag == "h3":
            runs = extract_runs(ch, ACCENT_CYAN, 12.2, bold=True)
            lines = estimate_wrapped_lines(runs, inner_w, 12.2)
            total += lines * (12.2 * 1.25 / 72.0) + 0.04
        elif ch.tag == "p":
            runs = extract_runs(ch, TEXT_BODY, prose_pt)
            lines = estimate_wrapped_lines(runs, inner_w, prose_pt)
            total += lines * (prose_pt * 1.34 / 72.0)
        elif ch.tag == "ul":
            for li in [x for x in ch.child_elements() if x.tag == "li"]:
                runs = extract_runs(li, TEXT_BODY, prose_pt)
                lines = estimate_wrapped_lines(runs, inner_w - 0.24, prose_pt)
                total += lines * (prose_pt * 1.32 / 72.0) + 0.07
        elif ch.tag == "pre":
            _, pre_h = fit_pre_font_size(ch, inner_w, 4.5)
            total += pre_h
        elif ch.tag == "div" and ch.has_class("card"):
            total += estimate_card_natural_height(ch, inner_w, prose_pt=prose_pt * 0.94)
        elif ch.tag == "div" and ch.has_class("kpi-row"):
            total += 1.25
        elif ch.tag == "table":
            th, _ = estimate_table_height(ch, inner_w, body_pt=10.8)
            total += th
        elif ch.tag in ("svg", "img"):
            total += 3.8
    return total


def place_picture_fit(
    pptx_slide, img_path: Path, x: float, y: float, w: float, h: float
) -> Tuple[float, float, float, float]:
    """Place an image inside (x, y, w, h) preserving aspect ratio, centered."""
    with Image.open(img_path) as im:
        iw, ih = im.size
    scale = min(w / iw, h / ih)
    pw = iw * scale
    ph = ih * scale
    px = x + (w - pw) / 2.0
    py = y + (h - ph) / 2.0
    pptx_slide.shapes.add_picture(str(img_path), Inches(px), Inches(py), Inches(pw), Inches(ph))
    return px, py, pw, ph


def render_chart_card(
    pptx_slide,
    card_node: Node,
    x: float,
    y: float,
    w: float,
    h: float,
    slides_dir: Path,
    tmp_dir: Path,
) -> None:
    """Render a .chart-card or a .card wrapping an inline <svg>."""
    svg_node = card_node.find_first("svg")
    img_node = card_node.find_first("img")

    if img_node is not None:
        src = img_node.attrs.get("src", "")
        img_path = (slides_dir / src).resolve()
        with Image.open(img_path) as im:
            iw, ih = im.size
        pad = 0.12
        scale = min((w - 2 * pad) / iw, (h - 2 * pad) / ih)
        pw = iw * scale
        ph = ih * scale
        card_h = min(h, ph + 2 * pad)
        card_y = y + (h - card_h) / 2.0
        shp = pptx_slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(card_y), Inches(w), Inches(card_h)
        )
        set_shape_style(shp, fill_color=BG_NAVY, border_color=BORDER_SLATE, border_pt=1.0, corner_radius=0.04)
        place_picture_fit(pptx_slide, img_path, x + pad, card_y + pad, w - 2 * pad, card_h - 2 * pad)
        return

    if svg_node is not None:
        svg_xml = svg_node.raw_svg
        if "xmlns=" not in svg_xml:
            svg_xml = svg_xml.replace(
                "<svg", '<svg xmlns="http://www.w3.org/2000/svg" font-family="DejaVu Sans"', 1
            )
        else:
            svg_xml = svg_xml.replace("<svg", '<svg font-family="DejaVu Sans"', 1)
        out_png = tmp_dir / "slide3_scaling_svg.png"
        cairosvg.svg2png(bytestring=svg_xml.encode("utf-8"), write_to=str(out_png), output_width=1440, output_height=795)
        with Image.open(out_png) as im:
            iw, ih = im.size
        pad = 0.12
        scale = min((w - 2 * pad) / iw, (h - 2 * pad) / ih)
        ph = ih * scale
        card_h = min(h, ph + 2 * pad)
        card_y = y + (h - card_h) / 2.0
        fill_col, bdr_col = classify_card(card_node)
        shp = pptx_slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(card_y), Inches(w), Inches(card_h)
        )
        set_shape_style(shp, fill_color=fill_col, border_color=bdr_col, border_pt=1.0, corner_radius=0.04)
        place_picture_fit(pptx_slide, out_png, x + pad, card_y + pad, w - 2 * pad, card_h - 2 * pad)


def render_card(
    pptx_slide,
    card_node: Node,
    x: float,
    y: float,
    w: float,
    h: float,
    slides_dir: Path,
    tmp_dir: Path,
    prose_pt: float = 13.6,
    border_pt: float = 1.0,
) -> None:
    """Render a styled card container and flow all child blocks cleanly inside it."""
    if card_node.has_class("chart-card") or card_node.find_first("svg") is not None or card_node.find_first("img") is not None:
        render_chart_card(pptx_slide, card_node, x, y, w, h, slides_dir, tmp_dir)
        return

    fill_col, bdr_col = classify_card(card_node)
    bg = pptx_slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)
    )
    set_shape_style(bg, fill_color=fill_col, border_color=bdr_col, border_pt=border_pt, corner_radius=0.04)

    pad_x = 0.18
    pad_y = 0.16
    inner_x = x + pad_x
    inner_w = max(0.8, w - 2 * pad_x)
    avail_h = max(0.3, h - 2 * pad_y)

    # Auto-scale prose font smoothly if card height is tighter than natural height
    nat_h = estimate_card_natural_height(card_node, w, prose_pt=prose_pt)
    if nat_h > h and prose_pt > 10.6:
        prose_pt = max(10.6, prose_pt * ((avail_h / max(0.5, nat_h - 0.30)) ** 0.55))

    cur_y = y + pad_y
    children = card_node.child_elements()
    gap = 0.10
    h3_pt = 12.2 if prose_pt >= 12.0 else 11.4

    for idx, ch in enumerate(children):
        rem_h = (y + h - pad_y) - cur_y
        if rem_h <= 0.10:
            break

        if ch.tag == "h3":
            runs = extract_runs(ch, ACCENT_CYAN, h3_pt, bold=True)
            lines = estimate_wrapped_lines(runs, inner_w, h3_pt)
            bh = min(rem_h, lines * (h3_pt * 1.25 / 72.0) + 0.04)
            tb = pptx_slide.shapes.add_textbox(Inches(inner_x), Inches(cur_y), Inches(inner_w), Inches(bh))
            tf = tb.text_frame
            tf.word_wrap = True
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
            add_runs_to_paragraph(tf.paragraphs[0], runs, line_spacing=1.20)
            cur_y += bh + gap

        elif ch.tag == "p":
            p_pt = prose_pt
            st = ch.attrs.get("style", "")
            m_fs = re.search(r"font-size\s*:\s*([0-9.]+)px", st)
            if m_fs:
                px_val = float(m_fs.group(1))
                p_pt = max(10.6, min(16.0, px_val * 0.90))
            runs = extract_runs(ch, TEXT_BODY, p_pt)
            lines = estimate_wrapped_lines(runs, inner_w, p_pt)
            est_bh = lines * (p_pt * 1.36 / 72.0) + 0.08
            if idx == len(children) - 1:
                est_bh = max(est_bh, min(rem_h, est_bh + 0.20))
            bh = min(rem_h, est_bh)
            tb = pptx_slide.shapes.add_textbox(Inches(inner_x), Inches(cur_y), Inches(inner_w), Inches(bh))
            tf = tb.text_frame
            tf.word_wrap = True
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
            add_runs_to_paragraph(tf.paragraphs[0], runs, line_spacing=1.26)
            cur_y += bh + gap

        elif ch.tag == "ul":
            lis = [x for x in ch.child_elements() if x.tag == "li"]
            if not lis:
                continue
            ul_pt = prose_pt
            est_ul_h = sum(
                estimate_wrapped_lines(extract_runs(li, TEXT_BODY, ul_pt), inner_w - 0.24, ul_pt)
                * (ul_pt * 1.35 / 72.0) + 0.08
                for li in lis
            )
            has_after = idx < len(children) - 1
            budget_h = rem_h * (0.74 if has_after else 1.0)
            if est_ul_h > budget_h and ul_pt > 10.2:
                ul_pt = max(10.2, ul_pt * (budget_h / est_ul_h) ** 0.72)
                est_ul_h = sum(
                    estimate_wrapped_lines(extract_runs(li, TEXT_BODY, ul_pt), inner_w - 0.24, ul_pt)
                    * (ul_pt * 1.34 / 72.0) + 0.07
                    for li in lis
                )
            if not has_after:
                est_ul_h = max(est_ul_h, min(rem_h, est_ul_h + 0.16))
            bh = min(rem_h, est_ul_h + 0.04)
            tb = pptx_slide.shapes.add_textbox(Inches(inner_x), Inches(cur_y), Inches(inner_w), Inches(bh))
            tf = tb.text_frame
            tf.word_wrap = True
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
            for li_i, li in enumerate(lis):
                p = tf.paragraphs[0] if li_i == 0 else tf.add_paragraph()
                p.space_after = Pt(6)
                set_bullet_xml(p, bullet_color=bdr_col if bdr_col != BORDER_SLATE else ACCENT_CYAN)
                runs = extract_runs(li, TEXT_BODY, ul_pt)
                add_runs_to_paragraph(p, runs, line_spacing=1.26)
            cur_y += bh + gap

        elif ch.tag == "pre":
            trailing = children[idx + 1:]
            reserve = 0.0
            for tr in trailing:
                if tr.tag == "p":
                    reserve += 0.65
                elif tr.tag == "ul":
                    reserve += 1.15
            pre_budget = max(0.60, rem_h - reserve)
            pre_pt, pre_h = fit_pre_font_size(ch, inner_w, pre_budget)
            render_pre_block(pptx_slide, ch, inner_x, cur_y, inner_w, pre_h, pre_pt)
            cur_y += pre_h + gap

        elif ch.tag == "div" and ch.has_class("card"):
            nh = min(rem_h, estimate_card_natural_height(ch, inner_w, prose_pt=prose_pt * 0.94))
            render_card(pptx_slide, ch, inner_x, cur_y, inner_w, nh, slides_dir, tmp_dir, prose_pt=prose_pt * 0.94)
            cur_y += nh + gap

        elif ch.tag == "div" and ch.has_class("kpi-row"):
            kh = min(rem_h * 0.68, 1.30)
            render_kpi_row(pptx_slide, ch, inner_x, cur_y, inner_w, kh)
            cur_y += kh + gap

        elif ch.tag == "table":
            trailing_h = 0.65 if idx < len(children) - 1 else 0.0
            th = render_table(pptx_slide, ch, inner_x, cur_y, inner_w, max(0.9, rem_h - trailing_h), body_pt=10.8)
            cur_y += th + gap


def render_column_node(
    pptx_slide,
    col_node: Node,
    x: float,
    y: float,
    w: float,
    h: float,
    slides_dir: Path,
    tmp_dir: Path,
) -> None:
    """Render either a single card or a vertical flex stack of cards."""
    if col_node.has_class("card") or col_node.has_class("chart-card"):
        render_card(pptx_slide, col_node, x, y, w, h, slides_dir, tmp_dir)
        return

    # Flex column wrapper containing multiple .card children
    cards = [c for c in col_node.child_elements() if c.has_class("card")]
    if not cards:
        return
    gap = 0.14
    n = len(cards)
    avail = h - gap * (n - 1)
    nat_hs = [estimate_card_natural_height(c, w) for c in cards]
    sum_nat = sum(nat_hs) or 1.0

    # Give each card proportional height when tight, or natural + even share of slack
    if sum_nat <= avail:
        slack = (avail - sum_nat) / n
        allocs = [nh + slack for nh in nat_hs]
    else:
        allocs = [avail * (nh / sum_nat) for nh in nat_hs]

    cy = y
    for card, ch_h in zip(cards, allocs):
        render_card(pptx_slide, card, x, cy, w, ch_h, slides_dir, tmp_dir)
        cy += ch_h + gap


# ---------------------------------------------------------------------------
# Hero & Content Slide Layouts
# ---------------------------------------------------------------------------
def render_hero_slide(
    pptx_slide, slide_node: Node, hero_node: Node, slides_dir: Path, tmp_dir: Path
) -> None:
    """Render cover / thank-you hero slides (Slides 1, 9, 21, 36) vertically balanced."""
    children = hero_node.child_elements()
    x = MARGIN_X_IN
    w = CONTENT_W_IN

    # Pass 1: estimate total height so hero content sits centered inside [0.76 .. 6.86]
    block_hs: List[float] = []
    block_gaps: List[float] = []
    for ch in children:
        if ch.tag == "span" and ch.has_class("module-pill"):
            block_hs.append(0.36)
            block_gaps.append(0.14)
        elif ch.tag == "h1":
            n_lines = max(1, ch.plain_text().count("\n") + 1)
            if n_lines == 1 and len(ch.plain_text()) > 45:
                n_lines = 2
            block_hs.append(0.58 if n_lines == 1 else 1.08)
            block_gaps.append(0.16)
        elif ch.tag == "p" and ch.has_class("subtitle"):
            runs = extract_runs(ch, TEXT_BODY, 15.0)
            lines = estimate_wrapped_lines(runs, w * 0.90, 15.0)
            block_hs.append(max(0.52, lines * (15.0 * 1.35 / 72.0) + 0.06))
            block_gaps.append(0.18)
        elif ch.tag == "div" and ch.has_class("presenter-bar"):
            block_hs.append(0.46)
            block_gaps.append(0.18)
        elif ch.tag == "div" and ch.has_class("kpi-row"):
            block_hs.append(1.56)
            block_gaps.append(0.22)
        elif ch.tag == "div" and grid_column_ratios(ch) is not None:
            r2 = grid_column_ratios(ch)
            assert r2 is not None
            cols = ch.child_elements()
            col_gap = 0.22
            usable_w = w - col_gap * (len(r2) - 1)
            nat_hs = [
                estimate_card_natural_height(col, usable_w * r)
                for col, r in zip(cols, r2)
            ]
            block_hs.append(max(2.15, min(2.90, max(nat_hs) + 0.24)))
            block_gaps.append(0.22)
        elif ch.tag == "div" and ch.has_class("card"):
            cw = min(w, 9.8)
            block_hs.append(max(1.20, estimate_card_natural_height(ch, cw)))
            block_gaps.append(0.20)
        elif ch.tag == "div" and ch.has_class("badge-strip"):
            block_hs.append(0.36)
            block_gaps.append(0.0)
        else:
            block_hs.append(0.4)
            block_gaps.append(0.12)

    total_h = sum(block_hs) + sum(block_gaps[:-1] if block_gaps else [])
    avail_top, avail_bot = 0.74, 6.84
    cur_y = max(avail_top, avail_top + ((avail_bot - avail_top) - total_h) * 0.45)

    for idx, ch in enumerate(children):
        bh = block_hs[idx]
        gap = block_gaps[idx]
        if ch.tag == "span" and ch.has_class("module-pill"):
            p_cls = "default"
            for c in ch.classes():
                if c in MODULE_PILL_STYLES:
                    p_cls = c
            p_fill, p_bdr, p_txt = MODULE_PILL_STYLES[p_cls]
            add_pill_shape(
                pptx_slide, ch.plain_text().strip(), x, cur_y, bh,
                p_fill, p_bdr, p_txt, font_pt=9.6, bold=True, uppercase=True, radius=0.50
            )
            cur_y += bh + gap

        elif ch.tag == "h1":
            runs = extract_runs(ch, TEXT_HEAD, 32.0, bold=True)
            tb = pptx_slide.shapes.add_textbox(Inches(x), Inches(cur_y), Inches(w), Inches(bh))
            tf = tb.text_frame
            tf.word_wrap = True
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
            add_runs_to_paragraph(tf.paragraphs[0], runs, line_spacing=1.15)
            cur_y += bh + gap

        elif ch.tag == "p" and ch.has_class("subtitle"):
            runs = extract_runs(ch, TEXT_BODY, 15.0)
            tb = pptx_slide.shapes.add_textbox(Inches(x), Inches(cur_y), Inches(w * 0.92), Inches(bh))
            tf = tb.text_frame
            tf.word_wrap = True
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
            add_runs_to_paragraph(tf.paragraphs[0], runs, line_spacing=1.30)
            cur_y += bh + gap

        elif ch.tag == "div" and ch.has_class("presenter-bar"):
            txt = "  ".join(part.strip() for part in ch.plain_text().splitlines() if part.strip())
            txt = re.sub(r"\s+", " ", txt)
            pw = min(w, max(6.8, len(txt) * (11.2 * 0.54 / 72.0) + 0.50))
            shp = pptx_slide.shapes.add_shape(
                MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(cur_y), Inches(pw), Inches(bh)
            )
            set_shape_style(
                shp, fill_color=RGBColor(0x0F, 0x27, 0x3B), border_color=RGBColor(0x28, 0x8B, 0xBA),
                border_pt=1.0, corner_radius=0.14
            )
            tb = pptx_slide.shapes.add_textbox(
                Inches(x + 0.16), Inches(cur_y + 0.04), Inches(pw - 0.32), Inches(bh - 0.08)
            )
            tf = tb.text_frame
            tf.word_wrap = False
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
            p = tf.paragraphs[0]
            spans = ch.child_elements()
            for si, sp in enumerate(spans):
                stxt = sp.plain_text().strip()
                if not stxt:
                    continue
                if si > 0:
                    sep = p.add_run()
                    sep.text = "   "
                    sep.font.name = FONT_SANS
                    sep.font.size = Pt(11.5)
                r = p.add_run()
                r.text = stxt
                if sp.has_class("p-email"):
                    r.font.name = FONT_MONO
                    r.font.color.rgb = ACCENT_GREEN
                    r.font.bold = True
                elif sp.has_class("p-name"):
                    r.font.name = FONT_SANS
                    r.font.color.rgb = ACCENT_CYAN
                    r.font.bold = True
                else:
                    r.font.name = FONT_SANS
                    r.font.color.rgb = TEXT_MAIN
                    r.font.bold = ("Scientist" in stxt)
                r.font.size = Pt(11.8)
            cur_y += bh + gap

        elif ch.tag == "div" and ch.has_class("kpi-row"):
            render_kpi_row(pptx_slide, ch, x, cur_y, w, bh)
            cur_y += bh + gap

        elif ch.tag == "div" and grid_column_ratios(ch) is not None:
            r2 = grid_column_ratios(ch)
            assert r2 is not None
            render_grid(pptx_slide, ch, r2, x, cur_y, w, bh, slides_dir, tmp_dir, tight_height=True)
            cur_y += bh + gap

        elif ch.tag == "div" and ch.has_class("card"):
            cw = min(w, 9.8)
            render_card(pptx_slide, ch, x, cur_y, cw, bh, slides_dir, tmp_dir)
            cur_y += bh + gap

        elif ch.tag == "div" and ch.has_class("badge-strip"):
            badges = [b for b in ch.child_elements() if b.has_class("badge")]
            bx = x
            by = min(cur_y, 6.45)
            for b in badges:
                txt = b.plain_text().strip()
                est_bw = max(0.75, len(txt) * (9.4 * 0.54 / 72.0) + 0.30)
                if bx > x and bx + est_bw > x + w:
                    bx = x
                    by += 0.42
                bw = add_pill_shape(
                    pptx_slide, txt, bx, by, 0.34,
                    SURFACE2, BORDER_SLATE, TEXT_TABLE,
                    font_pt=9.4, bold=True, radius=0.18
                )
                bx += bw + 0.12
            cur_y = by + 0.44


def grid_column_ratios(content_node: Node) -> Optional[List[float]]:
    """Determine column ratios for grid-2, grid-3, grid-60-40, grid-65-35."""
    if content_node.has_class("grid-2"):
        return [0.50, 0.50]
    if content_node.has_class("grid-3"):
        return [1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0]
    if content_node.has_class("grid-60-40"):
        # Give slightly wider left column when a wide verbatim profiler table is present
        pre = content_node.find_first("pre")
        max_c = 0
        if pre:
            max_c = max((len(l) for l in pre.plain_text().splitlines()), default=0)
        if max_c >= 88:
            return [0.648, 0.352]
        return [0.585, 0.415]
    if content_node.has_class("grid-65-35"):
        return [0.61, 0.39]
    return None


def render_grid(
    pptx_slide,
    grid_node: Node,
    ratios: List[float],
    x: float,
    y: float,
    w: float,
    h: float,
    slides_dir: Path,
    tmp_dir: Path,
    tight_height: bool = False,
) -> None:
    """Render a 1-row or multi-row grid without stretching cards into tall empty voids."""
    cols = grid_node.child_elements()
    n_cols = len(ratios)
    n_rows = max(1, math.ceil(len(cols) / n_cols))
    col_gap = 0.22
    row_gap = 0.18
    usable_w = w - col_gap * (n_cols - 1)
    col_widths = [usable_w * r for r in ratios]

    if n_rows == 1 and not tight_height:
        has_figure = any(
            col.has_class("chart-card") or col.find_first("svg") is not None or col.find_first("img") is not None
            for col in cols
        )
        col_nats: List[float] = []
        for ci, col in enumerate(cols[:n_cols]):
            cw = col_widths[ci]
            if col.has_class("card"):
                col_nats.append(estimate_card_natural_height(col, cw))
            else:
                cards = [c for c in col.child_elements() if c.has_class("card")]
                if cards:
                    col_nats.append(sum(estimate_card_natural_height(c, cw) for c in cards) + 0.16 * (len(cards) - 1))
                else:
                    col_nats.append(h)
        max_nat = max(col_nats, default=h)
        if has_figure:
            row_h = min(h, max(4.30, max_nat + 0.30))
        else:
            row_h = min(h, max(2.90, max_nat + 0.38))
        start_y = y + max(0.0, (h - row_h) * 0.44)
    else:
        row_h = (h - row_gap * (n_rows - 1)) / n_rows
        start_y = y

    for ri in range(n_rows):
        ry = start_y + ri * (row_h + row_gap)
        cx = x
        for ci in range(n_cols):
            idx = ri * n_cols + ci
            if idx >= len(cols):
                break
            cw = col_widths[ci]
            render_column_node(pptx_slide, cols[idx], cx, ry, cw, row_h, slides_dir, tmp_dir)
            cx += cw + col_gap


def render_content_slide(
    pptx_slide, slide_node: Node, slides_dir: Path, tmp_dir: Path
) -> None:
    """Render a standard <h2> + .content slide."""
    h2 = slide_node.find_first("h2")
    y_top = 0.66
    if h2:
        runs = extract_runs(h2, TEXT_HEAD, 21.0, bold=True)
        tb = pptx_slide.shapes.add_textbox(
            Inches(MARGIN_X_IN), Inches(y_top), Inches(CONTENT_W_IN), Inches(0.45)
        )
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
        add_runs_to_paragraph(tf.paragraphs[0], runs, line_spacing=1.15)
        y_top = 1.18

    content = slide_node.find_first("div", "content")
    if not content:
        return
    avail_h = 6.90 - y_top  # 5.72 in

    ratios = grid_column_ratios(content)
    if ratios is not None:
        render_grid(
            pptx_slide, content, ratios, MARGIN_X_IN, y_top, CONTENT_W_IN, avail_h, slides_dir, tmp_dir
        )
        return

    # Single-column .content (may hold <table> + .card, or nested .grid-2 like Slide 5)
    children = content.child_elements()
    # Pre-calculate block heights so single-column slides sit vertically balanced cleanly
    est_hs: List[float] = []
    gap = 0.18
    for idx, ch in enumerate(children):
        if ch.tag == "table":
            has_after = idx < len(children) - 1
            reserve = 1.15 if has_after else 0.0
            th_est, _ = estimate_table_height(ch, CONTENT_W_IN, body_pt=12.4)
            est_hs.append(min(avail_h - reserve, th_est))
        elif ch.tag == "div" and grid_column_ratios(ch) is not None:
            est_hs.append(avail_h)
        elif ch.tag == "div" and ch.has_class("card"):
            est_hs.append(max(0.95, estimate_card_natural_height(ch, CONTENT_W_IN)))
        else:
            est_hs.append(0.8)

    total_est = sum(est_hs) + gap * max(0, len(children) - 1)
    cur_y = y_top + max(0.0, (avail_h - total_est) * 0.42) if total_est < avail_h else y_top

    for idx, ch in enumerate(children):
        rem_h = 6.90 - cur_y
        if rem_h <= 0.15:
            break
        if ch.tag == "table":
            has_after = idx < len(children) - 1
            reserve = 1.15 if has_after else 0.0
            th = render_table(
                pptx_slide, ch, MARGIN_X_IN, cur_y, CONTENT_W_IN, max(1.5, rem_h - reserve), body_pt=12.4
            )
            cur_y += th + gap
        elif ch.tag == "div" and grid_column_ratios(ch) is not None:
            r2 = grid_column_ratios(ch)
            assert r2 is not None
            render_grid(
                pptx_slide, ch, r2, MARGIN_X_IN, cur_y, CONTENT_W_IN, rem_h, slides_dir, tmp_dir, tight_height=True
            )
            cur_y += rem_h
        elif ch.tag == "div" and ch.has_class("card"):
            nh = min(rem_h, max(0.95, estimate_card_natural_height(ch, CONTENT_W_IN)))
            render_card(pptx_slide, ch, MARGIN_X_IN, cur_y, CONTENT_W_IN, nh, slides_dir, tmp_dir)
            cur_y += nh + gap


# ---------------------------------------------------------------------------
# Deck Builder & Verification
# ---------------------------------------------------------------------------
def build_presentation(html_path: Path, out_pptx: Path) -> None:
    """Convert HPC_Optimization_IIT_Jammu.html to a native 36-slide PPTX."""
    slides = parse_slides(html_path)
    total = len(slides)
    slides_dir = html_path.parent

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W_IN)
    prs.slide_height = Inches(SLIDE_H_IN)
    blank_layout = prs.slide_layouts[6]

    with tempfile.TemporaryDirectory() as tmp_str:
        tmp_dir = Path(tmp_str)
        for idx, s_node in enumerate(slides, 1):
            pptx_slide = prs.slides.add_slide(blank_layout)
            render_chrome(pptx_slide, s_node, idx, total)

            hero = s_node.find_first("div", "title-hero")
            if hero is not None:
                render_hero_slide(pptx_slide, s_node, hero, slides_dir, tmp_dir)
            else:
                render_content_slide(pptx_slide, s_node, slides_dir, tmp_dir)

            notes = s_node.attrs.get("data-notes", "").strip()
            if notes:
                pptx_slide.notes_slide.notes_text_frame.text = html_mod.unescape(notes)

    out_pptx.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_pptx))


def verify_presentation(out_pptx: Path) -> None:
    """Reload the generated PPTX and validate slide count, images, notes, and bounds."""
    prs = Presentation(str(out_pptx))
    assert len(prs.slides) == 36, f"Expected 36 slides, got {len(prs.slides)}"

    w_emu = prs.slide_width
    h_emu = prs.slide_height
    picture_slides = []
    overflows = []

    for i, slide in enumerate(prs.slides, 1):
        notes_txt = slide.notes_slide.notes_text_frame.text.strip()
        assert len(notes_txt) > 0, f"Slide {i} missing speaker notes"

        has_pic = any(shp.shape_type == 13 for shp in slide.shapes)  # MSO_SHAPE_TYPE.PICTURE == 13
        if has_pic:
            picture_slides.append(i)

        for shp in slide.shapes:
            if shp.top + shp.height > h_emu + Emu(10000):
                overflows.append((i, shp.name, (shp.top + shp.height) / 914400.0))
            if shp.left + shp.width > w_emu + Emu(10000):
                overflows.append((i, shp.name, (shp.left + shp.width) / 914400.0))

    expected_pics = {3, 4, 17, 26, 32}
    assert expected_pics.issubset(set(picture_slides)), (
        f"Missing picture shapes on {expected_pics - set(picture_slides)}; found {picture_slides}"
    )
    assert not overflows, f"Shape canvas overflows detected: {overflows}"

    size_bytes = out_pptx.stat().st_size
    print(f"VERIFIED: {out_pptx}")
    print(f"  Slides        : {len(prs.slides)} ({prs.slide_width.inches:.3f} in x {prs.slide_height.inches:.3f} in)")
    print(f"  Picture slides: {picture_slides}")
    print(f"  Speaker notes : 36 / 36 populated")
    print(f"  Canvas checks : 0 overflows")
    print(f"  File size     : {size_bytes:,} bytes ({size_bytes / 1024:.1f} KiB)")


def main() -> None:
    assets_dir = Path(__file__).resolve().parent
    slides_dir = assets_dir.parent
    parser = argparse.ArgumentParser(description="Build HPC_Optimization_IIT_Jammu.pptx from HTML5 deck.")
    parser.add_argument(
        "--html",
        type=Path,
        default=slides_dir / "HPC_Optimization_IIT_Jammu.html",
        help="Input HTML slide deck path",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=slides_dir / "HPC_Optimization_IIT_Jammu.pptx",
        help="Output PPTX file path",
    )
    args = parser.parse_args()

    build_presentation(args.html, args.out)
    verify_presentation(args.out)


if __name__ == "__main__":
    main()
