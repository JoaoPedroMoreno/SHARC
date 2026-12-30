"""Geographic PBO selection, using SHARC geometry; does not run a simulation.

Run from the repository: python tools/generate_tcc_pbo_geographic_map.py
The grid is one reproducible illustrative placement, not an active-beam snapshot.
"""
import argparse
import copy
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if (ROOT / '.venv/Lib/site-packages').exists():
    sys.path.insert(0, str(ROOT / '.venv/Lib/site-packages'))

import geopandas as gpd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle, ConnectionPatch
import numpy as np
import pyproj
import shapely as shp
from shapely.ops import transform, nearest_points
import yaml

from sharc.parameters.imt.parameters_grid import ParametersZone
from sharc.support.sharc_geom import (
    generate_grid_in_polygon, generate_grid_in_multipolygon,
    get_lambert_equal_area_crs,
)
from sharc.satellite.ngso.constants import EARTH_DEFAULT_CRS

BLUE, BLUE_EDGE = '#bdd9e9', '#5287a6'
PBO, PBO_EDGE = '#edbc86', '#a96729'
GRAY, INK = '#eeeeec', '#34424a'


def zone(spec):
    assert spec['type'] == 'FROM_COUNTRIES'
    result = ParametersZone(type='FROM_COUNTRIES')
    for key, value in spec['from_countries'].items():
        setattr(result.from_countries, key, value)
    result.validate('figure_zone')
    return result._polygon


def selection(lon, lat, zones):
    # Same within test and first-zone precedence as get_satellite_pointing.
    points = gpd.points_from_xy(lon, lat, crs=EARTH_DEFAULT_CRS)
    backoff = np.zeros(len(points))
    for amount, polygon in reversed(zones):
        backoff[points.within(polygon)] = amount
    return backoff


def draw_polygon(ax, polygon, **kwargs):
    gpd.GeoSeries([polygon]).plot(ax=ax, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--distance-km', type=float, default=50)
    parser.add_argument('--seed', type=int, default=838)
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'figuras')
    args = parser.parse_args()
    if args.distance_km <= 0:
        parser.error('The illustrative distance must be positive.')
    source = ROOT / 'sharc/campaigns/07_TCC2_DC_MSS_to_FS/Scripts/base_input.yaml'
    cfg = yaml.safe_load(source.read_text(encoding='utf-8'))
    model = copy.deepcopy(cfg['imt']['topology']['mss_dc'])
    grid = model['beam_positioning']['service_grid']
    service = zone(grid['grid_in_zone'])
    specs = model['power_control_zones']['zones']
    assert model['power_control_zones']['mode'] == 'GEOGRAPHIC'
    assert model['power_control_zones']['affected_fraction'] == 1
    assert len(specs) == 2
    assert specs[0]['power_backoff_db'] == 0
    assert specs[1]['power_backoff_db'] == 10
    for spec in specs:
        assert spec['geometry']['from_countries']['country_names'] == ['Paraguay']
    specs[1]['geometry']['from_countries']['margin_from_border'] = -args.distance_km
    zones = [(s['power_backoff_db'], zone(s['geometry'])) for s in specs]
    paraguay, expanded = zones[0][1], zones[1][1]
    radius = model['beam_radius']
    rng = np.random.RandomState(args.seed)
    pieces = list(service.geoms) if service.geom_type == 'MultiPolygon' else [service]
    centers, cells = [], []
    # Retain each component's native projection and random rotation to draw
    # the hexagons corresponding to SHARC's generated centers.
    for polygon in pieces:
        rotation = rng.uniform(-180, 180) if grid['transform_grid_randomly'] else 0
        translation = (3*rng.uniform(-radius, radius),
                       rng.uniform(-radius, radius)*np.sqrt(3)/2) if grid['transform_grid_randomly'] else None
        lon, lat = generate_grid_in_polygon(polygon, radius, rotation, translation)
        native_crs = get_lambert_equal_area_crs(polygon)
        forward = pyproj.Transformer.from_crs(EARTH_DEFAULT_CRS, native_crs, always_xy=True)
        inverse = pyproj.Transformer.from_crs(native_crs, EARTH_DEFAULT_CRS, always_xy=True)
        xx, yy = forward.transform(lon, lat)
        angle = np.deg2rad(np.arange(6)*60 + rotation)
        for x, y in zip(xx, yy):
            vl, va = inverse.transform(x + radius*np.cos(angle), y + radius*np.sin(angle))
            cells.append(shp.Polygon(np.column_stack([vl, va])))
        centers.append(np.stack([lon, lat]))
    lon, lat = np.concatenate(centers, axis=1)
    official = generate_grid_in_multipolygon(service, radius, grid['transform_grid_randomly'], np.random.RandomState(args.seed))
    np.testing.assert_allclose(np.stack([lon, lat]), official, atol=1e-12)
    backoff = selection(lon, lat, zones)
    points = gpd.points_from_xy(lon, lat, crs=EARTH_DEFAULT_CRS)
    expected = points.within(expanded) & ~points.within(paraguay)
    np.testing.assert_array_equal(backoff == 10, expected)
    assert not points.within(paraguay).any()
    assert not selection(lon, lat, [(0, paraguay), (10, paraguay)]).any()

    display_crs = get_lambert_equal_area_crs(paraguay)
    project = pyproj.Transformer.from_crs(EARTH_DEFAULT_CRS, display_crs, always_xy=True).transform
    py = transform(project, paraguay)
    ex = transform(project, expanded)
    area = transform(project, service)
    band = ex.difference(py).intersection(area)
    gx, gy = project(lon, lat)
    view = (-550000, 610000, -620000, 550000)
    local = (gx > view[0]-radius) & (gx < view[1]+radius) & (gy > view[2]-radius) & (gy < view[3]+radius)
    # Clip only the rendered footprint: classification always uses the center.
    polygons = [transform(project, c).intersection(area) for c, keep in zip(cells, local) if keep]
    local_bo = backoff[local]
    countries_path = ParametersZone.ParametersFromCountries().country_shapes_filename
    countries = gpd.read_file(countries_path).to_crs(display_crs)

    plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':11,
                         'pdf.fonttype':42, 'axes.edgecolor':'#a5aeb2'})
    fig, (ax, detail) = plt.subplots(1, 2, figsize=(12.4, 6.6), gridspec_kw={'width_ratios':[1.12, 1]})
    fig.subplots_adjust(left=.025, right=.985, top=.965, bottom=.22, wspace=.12)
    for axis in (ax, detail):
        axis.set_facecolor('#f8fbfc')
        countries.plot(ax=axis, color=GRAY, edgecolor='#a5aeb2', linewidth=.55)
        draw_polygon(axis, area, facecolor='#eef5f9', edgecolor='none')
        for value, fill, edge in [(0, BLUE, BLUE_EDGE), (10, PBO, PBO_EDGE)]:
            subset = [p for p, b in zip(polygons, local_bo) if b == value]
            gpd.GeoSeries(subset).plot(ax=axis, facecolor=fill, edgecolor=edge, linewidth=.38 if axis is ax else .7)
        countries.boundary.plot(ax=axis, color='#7a858b', linewidth=.65, zorder=3)
        draw_polygon(axis, py, facecolor=GRAY, edgecolor=INK, linewidth=1.1, zorder=4)
        draw_polygon(axis, ex.boundary.intersection(area), color=PBO_EDGE, linewidth=1.1, linestyle='--', zorder=5)
        axis.scatter(gx[local], gy[local], s=2 if axis is ax else 11,
                     c=np.where(local_bo == 10, '#854b19', '#315b75'), zorder=6, linewidths=0)
        axis.set_aspect('equal')
        axis.set_xticks([])
        axis.set_yticks([])
    ax.set_xlim(view[:2]); ax.set_ylim(view[2:])
    zoom = (170000, 510000, -330000, 100000)
    detail.set_xlim(zoom[:2]); detail.set_ylim(zoom[2:])
    ax.add_patch(Rectangle((zoom[0], zoom[2]), zoom[1]-zoom[0], zoom[3]-zoom[2], fill=False, ec=INK, lw=1, zorder=7))
    for y, to_y in [(zoom[2], 0), (zoom[3], 1)]:
        fig.add_artist(ConnectionPatch((zoom[1], y), (0, to_y), 'data', 'axes fraction', axesA=ax, axesB=detail, color='#9aa5ab', lw=.8, zorder=0))
    labels = [('Paraguai', -58.8, -23.4), ('Brasil', -54, -20.2),
              ('Argentina', -61.6, -27), ('Bolívia', -62.4, -19.6)]
    for text, x, y in labels:
        px, pyy = project(x, y)
        ax.text(px, pyy, text, ha='center', color=INK, fontsize=12, fontweight='medium',
                bbox={'facecolor':'white', 'alpha':.85, 'edgecolor':'none', 'pad':2}, zorder=8)
    detail.text(.06, .08, 'Paraguai\nSem atendimento', transform=detail.transAxes, fontsize=11, color=INK, zorder=9,
                bbox={'facecolor':GRAY, 'edgecolor':'none', 'alpha':.95, 'pad':3})
    detail.text(.96, .94, 'Brasil', ha='right', transform=detail.transAxes, fontsize=12, color=INK,
                bbox={'facecolor':'white', 'alpha':.9, 'edgecolor':'none', 'pad':2}, zorder=9)
    # A normal to the country edge in the same LAEA projection as SHARC's
    # buffer. Its length is exactly the configured geographic-band width.
    target = shp.Point(project(-53.5, -23.7))
    start = nearest_points(py.boundary, target)[0]
    vector = np.array(target.coords[0])-np.array(start.coords[0])
    vector /= np.linalg.norm(vector)
    end = np.array(start.coords[0]) + args.distance_km*1000*vector
    assert abs(shp.Point(end).distance(py) - args.distance_km*1000) < 1e-5
    detail.annotate('', xy=end, xytext=start.coords[0], arrowprops={'arrowstyle':'<->', 'color':INK, 'lw':1.5}, zorder=12)
    midpoint = (end + np.array(start.coords[0])) / 2
    detail.annotate(r'$D_{\mathrm{border}} = '+f'{args.distance_km:g}'+r'\ \mathrm{km}$', xy=midpoint,
                    xytext=(0, 28), textcoords='offset points', ha='center', fontsize=12,
                    bbox={'facecolor':'white', 'edgecolor':'none', 'alpha':.95, 'pad':3},
                    arrowprops={'arrowstyle':'-', 'color':INK, 'lw':.7}, zorder=13)
    for axis, length in [(ax, 200000), (detail, 50000)]:
        x0, x1 = axis.get_xlim(); y0, y1 = axis.get_ylim()
        x, y = x1-.05*(x1-x0)-length, y0+.055*(y1-y0)
        axis.plot([x, x+length], [y,y], color=INK, lw=2, zorder=14)
        axis.text(x+length/2, y+.018*(y1-y0), f'{length/1000:g} km', ha='center', fontsize=9, color=INK,
                  bbox={'facecolor':'white','edgecolor':'none','alpha':.9,'pad':1}, zorder=14)
    handles = [Patch(fc=GRAY, ec=INK, label='Fora da área de serviço'),
               Patch(fc=BLUE, ec=BLUE_EDGE, label='Sem PBO: 0 dB\nPotência nominal: 42,8 dBm'),
               Patch(fc=PBO, ec=PBO_EDGE, label='Elegível ao PBO: 10 dB\nPotência reduzida: 32,8 dBm'),
               Line2D([], [], marker='o', linestyle='none', color=INK, markersize=4, label='Centro da célula'),
               Line2D([], [], color=PBO_EDGE, ls='--', label='Limite da faixa de PBO')]
    fig.legend(handles=handles, loc='lower center', bbox_to_anchor=(.5,.015), ncol=3,
               frameon=False, fontsize=10.5, columnspacing=2.5, handlelength=2.2, labelspacing=1)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    stem = args.output_dir / 'fig_mapa_pbo_geografico'
    for suffix in ['png', 'pdf']:
        fig.savefig(stem.with_suffix('.'+suffix), dpi=400, facecolor='white')
    plt.close(fig)
    import csv
    with stem.with_suffix('.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(['longitude', 'latitude', 'eligible_pbo_db'])
        writer.writerows(zip(lon, lat, backoff))
    report = dict(source=str(source), distance_km=args.distance_km, grid_seed=args.seed,
                  altitude_km=model['orbits'][0]['perigee_alt_km'], cell_radius_m=radius,
                  service_countries=grid['grid_in_zone']['from_countries']['country_names'],
                  grid_cells=len(lon), eligible_pbo_cells=int(expected.sum()),
                  shapefile=str(countries_path), grid_matches_sharc=True,
                  classification_matches_zone_precedence=True, zero_distance_selects_none=True,
                  description='Illustrative randomized grid, before satellite selection and LF activity. '
                  'Cell footprints clipped for display only; center determines eligibility. '
                  'Country boundary resolution is the original SHARC Natural Earth 1:110m dataset.')
    stem.with_suffix('.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    print(stem.with_suffix('.png'))


if __name__ == '__main__':
    main()
