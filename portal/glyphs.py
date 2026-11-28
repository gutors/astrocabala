"""Contornos dos signos e astros da fonte incorporada ao ephemvis (licença OFL)."""

import base64
import io
import re
from functools import lru_cache

from ephemvis.wheel import font_face_css
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

PLANET_CODEPOINTS = {
    'sun': 0x2609,
    'moon': 0x263D,
    'mercury': 0x263F,
    'venus': 0x2640,
    'mars': 0x2642,
    'jupiter': 0x2643,
    'saturn': 0x2644,
    'uranus': 0x2645,
    'neptune': 0x2646,
    'pluto': 0x2647,
    'north_node': 0x260A,
    'south_node': 0x260B,
}


def _extract_paths(codepoints):
    encoded = re.search(r'data:font/woff2;base64,([^)]*)', font_face_css())
    if not encoded:
        raise ValueError('Fonte de símbolos incorporada indisponível')
    font = TTFont(io.BytesIO(base64.b64decode(encoded.group(1))))
    glyphs = font.getGlyphSet()
    cmap = font.getBestCmap()
    units = font['head'].unitsPerEm
    height = font['hhea'].ascent + font['hhea'].descent
    result = {}
    for key, code in codepoints:
        glyph = glyphs[cmap[code]]
        pen = SVGPathPen(glyphs)
        glyph.draw(pen)
        result[key] = (pen.getCommands(), glyph.width, units, height)
    return result


@lru_cache(maxsize=1)
def zodiac_paths():
    return _extract_paths((chr(code), code) for code in range(0x2648, 0x2654))


@lru_cache(maxsize=1)
def planet_paths():
    return _extract_paths(PLANET_CODEPOINTS.items())


def zodiac_icon(glyph, color):
    path, width, units, height = zodiac_paths()[glyph]
    return (
        f'<svg aria-hidden="true" viewBox="0 0 {width} {units}" '
        f'width="1em" height="1em"><path fill="{color}" '
        f'transform="translate(0 {(units + height) / 2:g}) scale(1 -1)" d="{path}"/></svg>'
    )


def planet_icon(body_key, color):
    path, width, units, height = planet_paths()[body_key]
    return (
        f'<svg aria-hidden="true" viewBox="0 0 {width} {units}" '
        f'width="1em" height="1em"><path fill="{color}" '
        f'transform="translate(0 {(units + height) / 2:g}) scale(1 -1)" d="{path}"/></svg>'
    )
