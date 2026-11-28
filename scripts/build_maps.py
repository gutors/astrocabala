"""Gera os mapas vetoriais offline em JSON puro a partir do Natural Earth (CC0)."""

import argparse
import json
from pathlib import Path


def _extract_polygons(geometry, precision):
    if not geometry:
        return []
    geom_type = geometry.get('type')
    coords = geometry.get('coordinates') or []
    rings = []
    if geom_type == 'Polygon':
        if coords:
            rings.append(coords[0])
    elif geom_type == 'MultiPolygon':
        for poly in coords:
            if poly:
                rings.append(poly[0])
    polygons = []
    for ring in rings:
        simplified = [
            [round(float(lon), precision), round(float(lat), precision)]
            for lon, lat in ring
        ]
        if len(simplified) >= 3:
            polygons.append(simplified)
    return polygons


def convert_geojson(input_path, output_path, scale, precision):
    raw = json.loads(Path(input_path).read_text(encoding='utf-8'))
    features = []
    for feature in raw.get('features', []):
        props = feature.get('properties') or {}
        name = (
            props.get('NAME_PT')
            or props.get('NAME')
            or props.get('ADMIN')
            or props.get('SOVEREIGNT')
            or ''
        )
        polygons = _extract_polygons(feature.get('geometry'), precision)
        if polygons:
            features.append({'name': name, 'polygons': polygons})
    payload = {
        'source': 'Natural Earth',
        'license': 'Public Domain (CC0)',
        'scale': scale,
        'features': features,
    }
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    return len(features)


def main():
    parser = argparse.ArgumentParser(description='Constrói os mapas vetoriais offline em data/maps/.')
    parser.add_argument('--input-110m', default='data/sources/ne_110m_admin_0_countries.geojson')
    parser.add_argument('--input-50m', default='data/sources/ne_50m_admin_0_countries.geojson')
    parser.add_argument('--output-dir', default='data/maps')
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    count_110 = convert_geojson(args.input_110m, out_dir / 'world_110m.json', '110m', precision=2)
    count_50 = convert_geojson(args.input_50m, out_dir / 'world_50m.json', '50m', precision=3)
    print(f'Gerados world_110m.json ({count_110} países) e world_50m.json ({count_50} países) em {out_dir}')


if __name__ == '__main__':
    main()
