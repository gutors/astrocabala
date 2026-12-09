"""Contornos dos signos e astros da fonte incorporada ao ephemvis (licença OFL)."""

import base64
import io
import re
from functools import lru_cache

from ephemvis.wheel import font_face_css
from fontTools.pens.boundsPen import BoundsPen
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


@lru_cache(maxsize=1)
def planet_bounds():
    encoded = re.search(r'data:font/woff2;base64,([^)]*)', font_face_css())
    if not encoded:
        raise ValueError('Fonte de símbolos incorporada indisponível')
    font = TTFont(io.BytesIO(base64.b64decode(encoded.group(1))))
    glyphs = font.getGlyphSet()
    cmap = font.getBestCmap()
    units = font['head'].unitsPerEm
    result = {}
    for key, code in PLANET_CODEPOINTS.items():
        glyph = glyphs[cmap[code]]
        svg_pen = SVGPathPen(glyphs)
        glyph.draw(svg_pen)
        bounds_pen = BoundsPen(glyphs)
        glyph.draw(bounds_pen)
        bounds = bounds_pen.bounds or (0, 0, glyph.width, units)
        result[key] = (svg_pen.getCommands(), bounds, units)
    return result


def zodiac_icon(glyph, color):
    path, width, units, height = zodiac_paths()[glyph]
    return (
        f'<svg aria-hidden="true" viewBox="0 0 {width} {units}" '
        f'width="1em" height="1em"><path fill="{color}" '
        f'transform="translate(0 {(units + height) / 2:g}) scale(1 -1)" d="{path}"/></svg>'
    )


def planet_icon(body_key, color):
    path, bounds, units = planet_bounds()[body_key]
    x_min, y_min, x_max, y_max = bounds
    tx = (units / 2.0) - ((x_min + x_max) / 2.0)
    ty = (units / 2.0) + ((y_min + y_max) / 2.0)
    return (
        f'<svg class="astro-glyph-svg" aria-hidden="true" viewBox="0 0 {units} {units}" '
        f'width="1em" height="1em"><path fill="{color}" '
        f'transform="translate({tx:.2f} {ty:.2f}) scale(1 -1)" d="{path}"/></svg>'
    )
