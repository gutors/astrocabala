"""Contornos dos signos da fonte incorporada ao ephemvis (licença OFL)."""

import base64
import io
import re
from functools import lru_cache

from ephemvis.wheel import font_face_css
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont


@lru_cache(maxsize=1)
def zodiac_paths():
    encoded = re.search(r'data:font/woff2;base64,([^)]*)', font_face_css())
    if not encoded:
        raise ValueError('Fonte de símbolos incorporada indisponível')
    font = TTFont(io.BytesIO(base64.b64decode(encoded.group(1))))
    glyphs = font.getGlyphSet()
    cmap = font.getBestCmap()
    result = {}
    for code in range(0x2648, 0x2654):
        glyph = glyphs[cmap[code]]
        pen = SVGPathPen(glyphs)
        glyph.draw(pen)
        result[chr(code)] = (pen.getCommands(), glyph.width, font['head'].unitsPerEm,
                             font['hhea'].ascent + font['hhea'].descent)
    return result


def zodiac_icon(glyph, color):
    path, width, units, height = zodiac_paths()[glyph]
    return (f'<svg aria-hidden="true" viewBox="0 0 {width} {units}" '
            f'width="1em" height="1em"><path fill="{color}" '
            f'transform="translate(0 {(units + height) / 2:g}) scale(1 -1)" d="{path}"/></svg>')
