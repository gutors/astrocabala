import os
import unittest
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

from portal.natal import calculate_instant
from portal.wheel import wheel_svg


class WheelTests(unittest.TestCase):
    def test_twelve_element_colored_sectors_from_calculated_map(self):
        path = os.environ.get('SWISS_EPHEMERIS_PATH')
        if not path:
            self.skipTest('arquivos Swiss não configurados')
        chart = calculate_instant(datetime(1990, 7, 15, 13, 30, tzinfo=timezone.utc), -9.665, -35.735, path)
        root = ET.fromstring(wheel_svg(chart))
        ns = {'s': 'http://www.w3.org/2000/svg'}
        band = next(item for item in root.findall('s:g', ns) if item.get('aria-label') == 'Signos do zodíaco')
        self.assertEqual(len(band), 12)
        fills = {item.find('s:path', ns).get('fill') for item in band}
        self.assertEqual(fills, {'#f2b0a8', '#c2e3cc', '#f9de80', '#c2ddf4'})

    def test_planet_near_sign_boundary_keeps_original_sign(self):
        path = os.environ.get('SWISS_EPHEMERIS_PATH')
        if not path:
            self.skipTest('arquivos Swiss não configurados')
        chart = calculate_instant(datetime(1990, 7, 15, 13, 30, tzinfo=timezone.utc), -9.665, -35.735, path)
        chart['points']['sun']['longitude'] = 29.9999
        root = ET.fromstring(wheel_svg(chart))
        ns = {'s': 'http://www.w3.org/2000/svg'}
        sun_sign = [node.find('s:title', ns).tail for node in root.findall('s:text', ns)
                    if 'signn' in node.get('class', '').split() and node.find('s:title', ns) is not None
                    and node.find('s:title', ns).text.startswith('Sun in Aries')]
        self.assertEqual(sun_sign, ['♈︎'])

    def test_house_cusp_near_boundary_keeps_original_sign(self):
        path = os.environ.get('SWISS_EPHEMERIS_PATH')
        if not path:
            self.skipTest('arquivos Swiss não configurados')
        chart = calculate_instant(datetime(1990, 7, 15, 13, 30, tzinfo=timezone.utc), -9.665, -35.735, path)
        chart['houses'][0] = 29.999999
        chart['points']['ascendant']['longitude'] = 29.999999
        root = ET.fromstring(wheel_svg(chart))
        ns = {'s': 'http://www.w3.org/2000/svg'}
        values = [node.find('s:title', ns).tail for node in root.findall('s:text', ns)
                  if node.find('s:title', ns) is not None and (node.find('s:title', ns).text or '').startswith('Casa 1:')]
        self.assertEqual(values, ['♈︎'])

    def test_retrograde_symbol_is_placed_next_to_planet_not_degree(self):
        path = os.environ.get('SWISS_EPHEMERIS_PATH')
        if not path:
            self.skipTest('arquivos Swiss não configurados')
        chart = calculate_instant(datetime(1990, 7, 15, 13, 30, tzinfo=timezone.utc), -9.665, -35.735, path)
        root = ET.fromstring(wheel_svg(chart))
        ns = {'s': 'http://www.w3.org/2000/svg'}
        for node in root.findall('s:text', ns):
            if 'deg' in node.get('class', '').split():
                title = node.find('s:title', ns)
                visible = (title.tail if title is not None else node.text) or ''
                self.assertNotIn('℞', visible)
        rx_markers = [node for node in root.findall('s:text', ns)
                      if 'planet-rx' in node.get('class', '').split()]
        self.assertGreater(len(rx_markers), 0)
        for marker in rx_markers:
            title = marker.find('s:title', ns)
            self.assertIsNotNone(title)
            self.assertEqual(title.tail, '℞')
