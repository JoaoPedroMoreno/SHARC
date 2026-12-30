"""Export exact geographic selection for an isolated NGSO/Cesium figure."""
import json
import logging
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.venv/Lib/site-packages'))
sys.path.insert(0, str(ROOT))
import numpy as np
import pyproj
import shapely as shp
from shapely.ops import transform, nearest_points, unary_union
import yaml
from generate_tcc_pbo_geographic_map import zone, selection
from sharc.support.sharc_geom import (
    get_lambert_equal_area_crs, generate_grid_in_polygon, generate_grid_in_multipolygon,
)
from sharc.satellite.ngso.constants import EARTH_DEFAULT_CRS
from sharc.parameters.imt.parameters_grid import ParametersZone
from sharc.support.sharc_utils import load_gdf


def main():
    source = ROOT / 'sharc/campaigns/07_TCC2_DC_MSS_to_FS/Scripts/base_input.yaml'
    cfg = yaml.safe_load(source.read_text(encoding='utf-8'))
    model = cfg['imt']['topology']['mss_dc']
    grid = model['beam_positioning']['service_grid']
    service = zone(grid['grid_in_zone'])
    specs = model['power_control_zones']['zones']
    assert model['power_control_zones']['mode'] == 'GEOGRAPHIC'
    assert model['power_control_zones']['affected_fraction'] == 1
    assert specs[0]['power_backoff_db'] == 0 and specs[1]['power_backoff_db'] == 10
    assert all(s['geometry']['from_countries']['country_names'] == ['Paraguay'] for s in specs)
    specs[1]['geometry']['from_countries']['margin_from_border'] = -50
    zones = [(s['power_backoff_db'], zone(s['geometry'])) for s in specs]
    paraguay, expanded = zones[0][1], zones[1][1]
    radius, seed = model['beam_radius'], 838
    rng = np.random.RandomState(seed)
    parts = list(service.geoms) if service.geom_type == 'MultiPolygon' else [service]
    features, all_centers = [], []
    extent = shp.box(-69, -34, -47, -14)
    for polygon in parts:
        rotation = rng.uniform(-180, 180) if grid['transform_grid_randomly'] else 0
        shift = (3*rng.uniform(-radius, radius), rng.uniform(-radius, radius)*np.sqrt(3)/2) if grid['transform_grid_randomly'] else None
        lon, lat = generate_grid_in_polygon(polygon, radius, rotation, shift)
        all_centers.append(np.stack([lon, lat]))
        bo = selection(lon, lat, zones)
        native = get_lambert_equal_area_crs(polygon)
        forward = pyproj.Transformer.from_crs(EARTH_DEFAULT_CRS, native, always_xy=True)
        inverse = pyproj.Transformer.from_crs(native, EARTH_DEFAULT_CRS, always_xy=True)
        xx, yy = forward.transform(lon, lat)
        angles = np.deg2rad(np.arange(6)*60 + rotation)
        for lo, la, x, y, b in zip(lon, lat, xx, yy, bo):
            if not extent.contains(shp.Point(lo, la)):
                continue
            vl, va = inverse.transform(x+radius*np.cos(angles), y+radius*np.sin(angles))
            cell = shp.Polygon(np.column_stack([vl, va])).intersection(service)
            features.append({'type':'Feature', 'geometry':shp.geometry.mapping(cell),
                             'properties':{'kind':'cell', 'backoff_db':float(b), 'lon':lo, 'lat':la}})
    centers = np.concatenate(all_centers, axis=1)
    np.testing.assert_allclose(centers, generate_grid_in_multipolygon(
        service, radius, grid['transform_grid_randomly'], np.random.RandomState(seed)), atol=1e-12)
    bo = selection(*centers, zones)
    assert not selection(*centers, [(0, paraguay), (10, paraguay)]).any()
    assert not shp.vectorized.contains(paraguay, *centers).any()
    np.testing.assert_array_equal(bo == 10, shp.vectorized.contains(expanded, *centers))
    for kind, geom in [('paraguay', paraguay), ('band_edge', expanded.boundary.intersection(service))]:
        features.append({'type':'Feature', 'geometry':shp.geometry.mapping(geom), 'properties':{'kind':kind}})
    countries = load_gdf(ParametersZone.ParametersFromCountries().country_shapes_filename,
                        {'NAME':grid['grid_in_zone']['from_countries']['country_names'] + ['Paraguay']})
    borders = unary_union([p.boundary for p in countries.geometry]).intersection(extent)
    features.append({'type':'Feature', 'geometry':shp.geometry.mapping(borders),
                     'properties':{'kind':'country_border'}})
    local = get_lambert_equal_area_crs(paraguay)
    project = pyproj.Transformer.from_crs(EARTH_DEFAULT_CRS, local, always_xy=True).transform
    unproject = pyproj.Transformer.from_crs(local, EARTH_DEFAULT_CRS, always_xy=True).transform
    py = transform(project, paraguay)
    target = shp.Point(project(-53.5, -23.7))
    start = nearest_points(py.boundary, target)[0]
    vector = np.array(target.coords[0])-np.array(start.coords[0])
    vector /= np.linalg.norm(vector)
    end = np.array(start.coords[0])+50000*vector
    assert abs(shp.Point(end).distance(py)-50000) < 1e-5
    measure = [unproject(*start.coords[0]), unproject(*end)]
    metadata = dict(source=str(source), distance_km=50, power_backoff_db=10, seed=seed,
                    altitude_km=model['orbits'][0]['perigee_alt_km'], cell_radius_m=radius,
                    service_countries=grid['grid_in_zone']['from_countries']['country_names'],
                    selection='Exact SHARC center containment, first zone takes precedence.',
                    all_grid_cells=centers.shape[1], all_pbo_cells=int((bo == 10).sum()),
                    map_cells=sum(f['properties']['kind']=='cell' for f in features),
                    illustrative_grid=True, activity_filter=False, measure=measure,
                    rendered_footprints_clipped_to_service=True,
                    validations={'grid_matches_sharc':True, 'no_centers_in_paraguay':True,
                                 'pbo_only_external_to_paraguay':True, 'zero_distance_no_pbo':True})
    output = ROOT / 'figuras/tcc_pbo_ngso_capture'
    output.mkdir(parents=True, exist_ok=True)
    (output/'selection.geojson').write_text(json.dumps({'type':'FeatureCollection','features':features}), encoding='utf-8')
    (output/'metadata.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    print(json.dumps(metadata, indent=2))


if __name__ == '__main__':
    main()
