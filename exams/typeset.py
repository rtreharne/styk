"""Set maths for the printed paper.

`courses.maths` turns LaTeX into MathML and refuses what it does not know. This module lays that MathML
out (fractions, powers, roots, tables, accents) and draws it as a picture at print resolution, so the
paper shows exactly what the converter accepted. Nothing is passed through: an element it cannot lay out
is an error, so an exam is never printed with maths missing.
"""

import xml.etree.ElementTree as ET
from dataclasses import dataclass, replace
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from courses.maths import MathsError, to_mathml
from courses.templatetags.richtext import _blocks, _spans

DPI = 600
PX = DPI / 72
FONTS = Path("/usr/share/fonts/truetype/dejavu")
FILES = {"roman": "DejaVuSerif.ttf", "italic": "DejaVuSerif-Italic.ttf", "bold": "DejaVuSerif-Bold.ttf"}
# Roughly the weight of the paper's 11 point text.
INLINE_SIZE, DISPLAY_SIZE = 10.0, 11.5
SMALLEST = 5.0
RELATIONS = set("=<>≤≥≠≈≡∼≃∝→←⇒⇔⟹⟺∈∉⊂⊆∴∵≪≫∥⊥∣")
BINARY = set("+−×÷±∓⋅∗∘∙∪∩∖")
BIG = set("∑∏∫∮")
WIDE = {"→", "¯"}
MOST_BOXES = 4_000


@dataclass(frozen=True)
class Ctx:
    size: float
    display: bool = False
    script: bool = False
    bold: bool = False

    def smaller(self, factor, script=True):
        return replace(self, size=max(self.size * factor, SMALLEST), script=script or self.script)


class Box:
    """Something laid out: width, height above and depth below the baseline (points), and what to draw."""

    def __init__(self, w=0.0, a=0.0, d=0.0, ops=None):
        self.w, self.a, self.d, self.ops = w, a, d, ops or []

    def placed(self, dx, dy):
        """Its drawing operations moved right by dx and up by dy."""
        moved = []
        for op in self.ops:
            if op[0] == "text":
                moved.append(("text", op[1] + dx, op[2] + dy, *op[3:]))
            elif op[0] == "rule":
                moved.append(("rule", op[1] + dx, op[2] + dy, *op[3:]))
            else:
                moved.append(("line", [(x + dx, y + dy) for x, y in op[1]], op[2]))
        return moved


@lru_cache(maxsize=64)
def _font(style, pixels):
    path = FONTS / FILES[style]
    if not path.exists():
        path = FONTS / FILES["roman"]
    return ImageFont.truetype(str(path), pixels)


def _glyphs(text, style, size):
    font = _font(style, max(round(size * PX), 1))
    left, top, right, bottom = font.getbbox(text, anchor="ls")
    return font.getlength(text) / PX, max(-top / PX, 0), max(bottom / PX, 0)


def _text(text, style, size, rise=0.0):
    width, above, below = _glyphs(text, style, size)
    return Box(width, above + rise, max(below - rise, 0), [("text", 0.0, rise, text, style, size)])


def _row(boxes):
    """Boxes side by side on one baseline."""
    ops, x = [], 0.0
    for box in boxes:
        ops += box.placed(x, 0)
        x += box.w
    return Box(x, max((b.a for b in boxes), default=0), max((b.d for b in boxes), default=0), ops)


def _gap(width):
    return Box(width)


class _Typesetter:
    def __init__(self):
        self.count = 0

    def lay(self, node, ctx):
        self.count += 1
        if self.count > MOST_BOXES:
            raise MathsError("it is too large to print")
        method = getattr(self, "_" + node.tag, None)
        if method is None:
            raise MathsError(f"the paper cannot print <{node.tag}>")
        return method(node, ctx)

    def _children(self, node, ctx):
        return [self.lay(child, ctx) for child in node]

    # -- atoms -------------------------------------------------------------------------------

    def _mn(self, node, ctx):
        return _text(node.text or "", "bold" if ctx.bold else "roman", ctx.size)

    def _mi(self, node, ctx):
        text = node.text or ""
        upright = node.get("mathvariant") == "normal" or len(text) > 1 or not text.isalpha()
        style = "bold" if ctx.bold else "roman" if upright else "italic"
        return _text(text, style, ctx.size)

    def _mtext(self, node, ctx):
        return _text(node.text or "", "roman", ctx.size)

    def _mspace(self, node, ctx):
        width = node.get("width", "0em")
        return _gap(float(width.removesuffix("em")) * ctx.size)

    def _mo(self, node, ctx, scale=1.0):
        mark = node.text or ""
        size = ctx.size
        if mark in BIG and (ctx.display or mark in "∫∮"):
            size *= 1.4 if mark in "∑∏" else 1.25
        box = _text(mark, "roman", size * scale)
        if scale > 1 or size != ctx.size:
            # Centred on the line the fraction bar sits on.
            axis = ctx.size * 0.3
            shift = axis - (box.a - box.d) / 2
            box = Box(box.w, box.a + shift, max(box.d - shift, 0), box.placed(0, shift))
        return box

    # -- rows --------------------------------------------------------------------------------

    def _mrow(self, node, ctx):
        if node.get("class") == "bold":
            ctx = replace(ctx, bold=True)
        return self._sequence(list(node), ctx)

    _math = _mstyle = _mtd = _mrow

    def _mstyle(self, node, ctx):
        if "displaystyle" in node.attrib:
            ctx = replace(ctx, display=node.get("displaystyle") == "true")
        return self._sequence(list(node), ctx)

    def _sequence(self, nodes, ctx):
        """A row, with the space operators take and brackets stretched to what they enclose."""
        boxes, stretchy = [], []
        previous = None
        for index, node in enumerate(nodes):
            if node.tag == "mo" and node.get("fence") == "true" and node.get("stretchy") == "true":
                boxes.append(None)
                stretchy.append(index)
                previous = "open" if (node.text or "") in "([{⟨⌊⌈|" and node.text else "close"
                continue
            box = self.lay(node, ctx)
            if node.tag == "mo" and not ctx.script:
                mark = node.text or ""
                unary = previous in (None, "operator", "open")
                if mark in RELATIONS:
                    box = _row([_gap(ctx.size * 0.28), box, _gap(ctx.size * 0.28)])
                elif mark in BINARY and not unary:
                    box = _row([_gap(ctx.size * 0.22), box, _gap(ctx.size * 0.22)])
                elif mark in ",;":
                    box = _row([box, _gap(ctx.size * 0.17)])
                previous = "close" if mark in ")]}" else "open" if mark in "([{" else "operator"
            else:
                previous = "thing"
            if node.tag == "mi" and len(node.text or "") > 1:
                nxt = nodes[index + 1] if index + 1 < len(nodes) else None
                if nxt is not None and not (nxt.tag == "mo" and (nxt.text or "") in ")]},;="):
                    box = _row([box, _gap(ctx.size * 0.12)])
            boxes.append(box)
        if stretchy:
            known = [b for b in boxes if b is not None]
            above = max((b.a for b in known), default=ctx.size * 0.7)
            below = max((b.d for b in known), default=ctx.size * 0.2)
            scale = min(max((above + below) / (ctx.size * 1.0), 1.0), 2.6)
            for index in stretchy:
                boxes[index] = self._mo(nodes[index], ctx, scale if scale > 1.15 else 1.0)
        return _row(boxes)

    # -- fractions, scripts, roots, tables ---------------------------------------------------

    def _mfrac(self, node, ctx):
        top_node, bottom_node = node
        inner = ctx.smaller(1.0 if ctx.display else 0.8, script=False)
        top, bottom = self.lay(top_node, inner), self.lay(bottom_node, inner)
        axis, size = ctx.size * 0.3, ctx.size
        bar = 0.0 if node.get("linethickness") == "0" else max(0.5, 0.05 * size)
        pad = 0.12 * size
        width = max(top.w, bottom.w) + 2 * pad
        gap = 0.14 * size
        top_at = axis + bar / 2 + gap + top.d
        bottom_at = axis - bar / 2 - gap - bottom.a
        ops = top.placed((width - top.w) / 2, top_at) + bottom.placed((width - bottom.w) / 2, bottom_at)
        if bar:
            ops.append(("rule", 0.0, axis - bar / 2, width, bar))
        return Box(width, top_at + top.a, -(bottom_at - bottom.d), ops)

    def _scripted(self, node, ctx, up=True, down=False):
        children = list(node)
        base = self.lay(children[0], ctx)
        small = ctx.smaller(0.7)
        sup = self.lay(children[-1], small) if up else None
        sub = self.lay(children[1], small) if down else None
        size = ctx.size
        raise_by = max(0.38 * size, base.a - 0.55 * size * 0.7 - 0.05 * size) if up else 0
        lower_by = max(0.16 * size, base.d + 0.1 * size) if down else 0
        if up and down:
            room = sup.d + sub.a + 0.12 * size
            if raise_by + lower_by < room:
                extra = (room - raise_by - lower_by) / 2
                raise_by, lower_by = raise_by + extra, lower_by + extra
        ops = list(base.ops)
        x = base.w + 0.03 * size
        width = x
        above, below = base.a, base.d
        for part, dy in ((sup, raise_by if up else 0), (sub, -lower_by if down else 0)):
            if part is None:
                continue
            ops += part.placed(x, dy)
            width = max(width, x + part.w)
            above, below = max(above, part.a + dy), max(below, part.d - dy)
        return Box(width, above, below, ops)

    def _msup(self, node, ctx):
        return self._scripted(node, ctx, up=True, down=False)

    def _msub(self, node, ctx):
        return self._scripted(node, ctx, up=False, down=True)

    def _msubsup(self, node, ctx):
        return self._scripted(node, ctx, up=True, down=True)

    def _over_under(self, node, ctx, over, under):
        children = list(node)
        base = self.lay(children[0], ctx)
        small = ctx.smaller(0.7)
        accent = node.get("accent") == "true"
        top = bottom = None
        if over:
            mark = children[-1]
            if accent:
                text, size = mark.text or "", ctx.size
                if text in WIDE:
                    y = base.a + 0.12 * size
                    ops = [("line", [(0, y), (base.w, y)], 0.6)]
                    if text == "→":
                        head = 0.12 * size
                        ops.append(("line", [(base.w - head, y + head / 2), (base.w, y), (base.w - head, y - head / 2)], 0.6))
                    return Box(base.w, y + 0.1 * size, base.d, base.ops + ops)
                glyph = _text(text, "roman", size * 0.9)
                y = base.a - 0.2 * size
                return Box(base.w, y + glyph.a, base.d, base.ops + glyph.placed((base.w - glyph.w) / 2, y))
            top = self.lay(children[-1], small)
        if under:
            bottom = self.lay(children[1], small)
        width = max(base.w, top.w if top else 0, bottom.w if bottom else 0)
        ops = base.placed((width - base.w) / 2, 0)
        above, below = base.a, base.d
        if top:
            y = base.a + top.d + 0.1 * ctx.size
            ops += top.placed((width - top.w) / 2, y)
            above = y + top.a
        if bottom:
            y = -(base.d + bottom.a + 0.1 * ctx.size)
            ops += bottom.placed((width - bottom.w) / 2, y)
            below = -(y - bottom.d)
        return Box(width, above, below, ops)

    def _mover(self, node, ctx):
        return self._over_under(node, ctx, True, False)

    def _munder(self, node, ctx):
        return self._over_under(node, ctx, False, True)

    def _munderover(self, node, ctx):
        return self._over_under(node, ctx, True, True)

    def _radical(self, body, index, ctx):
        size = ctx.size
        top = body.a + 0.14 * size
        bottom = -body.d - 0.04 * size
        pen = max(0.45, 0.05 * size)
        lead = 0.5 * size
        x0 = max(index.w - 0.2 * size, 0) if index else 0.0
        mid = bottom + 0.42 * (top - bottom)
        path = [(x0, mid), (x0 + 0.1 * size, mid + 0.07 * size), (x0 + 0.27 * size, bottom),
                (x0 + 0.46 * size, top), (x0 + lead + body.w + 0.06 * size, top)]
        ops = [("line", path, pen)] + body.placed(x0 + lead, 0)
        if index:
            ops += index.placed(max(0.0, x0 - 0.0), mid + 0.1 * size)
        return Box(x0 + lead + body.w + 0.08 * size, top + pen, body.d + 0.06 * size, ops)

    def _msqrt(self, node, ctx):
        return self._radical(self._sequence(list(node), ctx), None, ctx)

    def _mroot(self, node, ctx):
        body, index = node
        return self._radical(self.lay(body, ctx), self.lay(index, ctx.smaller(0.55)), ctx)

    def _mtable(self, node, ctx):
        left = node.get("class") == "cases"
        grid = [[self._sequence(list(cell), ctx) for cell in row] for row in node]
        columns = max(len(r) for r in grid)
        widths = [max((r[c].w for r in grid if c < len(r)), default=0) for c in range(columns)]
        rows = [(max((b.a for b in r), default=0), max((b.d for b in r), default=0)) for r in grid]
        rows = [(max(a, 0.75 * ctx.size), max(d, 0.25 * ctx.size)) for a, d in rows]
        gap, across = 0.35 * ctx.size, 1.0 * ctx.size
        height = sum(a + d for a, d in rows) + gap * (len(rows) - 1)
        axis = ctx.size * 0.3
        y = axis + height / 2
        ops = []
        for r, (cells, (a, d)) in enumerate(zip(grid, rows)):
            y -= a
            x = 0.0
            for c, box in enumerate(cells):
                ops += box.placed(x if left else x + (widths[c] - box.w) / 2, y)
                x += widths[c] + across
            y -= d + gap
        return Box(sum(widths) + across * (columns - 1), axis + height / 2, height / 2 - axis, ops)


def _draw(box, pad):
    width = max(int((box.w + 2 * pad) * PX) + 1, 1)
    height = max(int((box.a + box.d + 2 * pad) * PX) + 1, 1)
    image = Image.new("L", (width, height), 255)
    pen = ImageDraw.Draw(image)
    left, base = pad * PX, (box.a + pad) * PX
    for op in box.ops:
        if op[0] == "text":
            _, x, y, text, style, size = op
            pen.text((left + x * PX, base - y * PX), text, font=_font(style, max(round(size * PX), 1)),
                     fill=0, anchor="ls")
        elif op[0] == "rule":
            _, x, y, w, h = op
            pen.rectangle([left + x * PX, base - (y + h) * PX, left + (x + w) * PX - 1, base - y * PX - 1], fill=0)
        else:
            points = [(left + x * PX, base - y * PX) for x, y in op[1]]
            pen.line(points, fill=0, width=max(round(op[2] * PX), 1), joint="curve")
    out = BytesIO()
    image.convert("1", dither=Image.Dither.NONE).save(out, "PNG", dpi=(DPI, DPI), optimize=True)
    return out.getvalue()


@dataclass(frozen=True)
class Picture:
    png: bytes
    width: float  # points, including the margin round it
    height: float
    below: float  # how far the baseline is above the bottom of the picture


@lru_cache(maxsize=512)
def picture(source, display=False):
    """Maths set for print, as a PNG. Raises MathsError if it cannot be shown."""
    try:
        root = ET.fromstring(to_mathml(source, display))
    except ET.ParseError:
        raise MathsError("it cannot be read") from None
    ctx = Ctx(DISPLAY_SIZE if display else INLINE_SIZE, display=display)
    box = _Typesetter().lay(root, ctx)
    pad = 0.6
    return Picture(_draw(box, pad), box.w + 2 * pad, box.a + box.d + 2 * pad, box.d + pad)


def problem(*texts):
    """Why the maths in any of these texts cannot be printed, or None."""
    for text in texts:
        for kind, content, _ in _blocks(text):
            if kind == "code":
                continue
            for span, inner, source in _spans(content):
                if span in ("display", "inline"):
                    try:
                        picture(inner, span == "display")
                    except MathsError as error:
                        shown = source if len(source) <= 60 else source[:57] + "..."
                        return f"Cannot print the maths {shown}: {error}."
    return None
