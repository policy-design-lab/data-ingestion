"""County DataFrame mapping adapted from District Mapping/county_to_district.py."""
import logging
from pathlib import Path

import geopandas as gpd
import pandas as pd

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / 'data' / 'district_mapping'
PROJECTION_CRS = 5070
MIN_INTERSECT_AREA_M2 = 1_000
TERRITORY_FIPS = {'60', '66', '69', '72', '78'}
MEASURES = ('amount', 'recipient_count', 'base_acres', 'farm_count', 'contract_count')
GROUPS = ('year', 'entity_name', 'entity_type', 'sub_entity_name', 'subtitle_id')
log = logging.getLogger(__name__)


def load_layer(name, data_dir, exclude_fips=None):
    """Read a bundled shapefile layer into a GeoDataFrame."""
    directory = Path(data_dir) / name
    shp_files = list(directory.glob("*.shp")) + list(directory.glob("*.zip"))
    if len(shp_files) != 1:
        raise FileNotFoundError(f"Expected one bundled {name} shapefile or ZIP in {Path(data_dir) / name}")
    shp = shp_files[0]

    try:
        gdf = gpd.read_file(shp, engine="pyogrio")
    except Exception:
        gdf = gpd.read_file(shp)

    gdf = gdf.set_crs(epsg=4269, allow_override=True).to_crs(epsg=4269)

    if exclude_fips and "STATEFP" in gdf.columns:
        before = len(gdf)
        gdf = gdf[~gdf["STATEFP"].isin(exclude_fips)].copy()
        log.info("Dropped %d rows for excluded FIPS codes", before - len(gdf))

    invalid = gdf.geometry.isna() | gdf.geometry.is_empty
    if invalid.any():
        log.warning("Dropping %d null/empty geometries in '%s'", invalid.sum(), name)
        gdf = gdf[~invalid].copy()

    log.info("Loaded '%s': %d features", name, len(gdf))
    return gdf


def compute_crosswalk(counties, dists):
    """Compute area-weighted county <-> district crosswalk tables."""
    counties = counties.copy()
    dists = dists.copy()

    counties["fips"] = (
        counties["STATEFP"].astype(str).str.zfill(2)
        + counties["COUNTYFP"].astype(str).str.zfill(3)
    )
    dists["district_id"] = dists["GEOID"].astype(str).str.zfill(4)

    counties = counties.to_crs(PROJECTION_CRS)
    dists = dists.to_crs(PROJECTION_CRS)

    counties["county_area_m2"] = counties.geometry.area
    dists["district_area_m2"] = dists.geometry.area

    log.info("Computing intersections...")
    inter = gpd.overlay(
        counties[["fips", "geometry"]],
        dists[["district_id", "geometry"]],
        how="intersection",
        keep_geom_type=False,
    )

    inter["intersect_area_m2"] = inter.geometry.area

    before = len(inter)
    inter = inter[inter["intersect_area_m2"] >= MIN_INTERSECT_AREA_M2].copy()
    log.info(
        "Removed %d sliver intersections (< %d m2)",
        before - len(inter), MIN_INTERSECT_AREA_M2,
    )

    inter = (
        inter
        .merge(counties[["fips", "county_area_m2"]], on="fips", how="left")
        .merge(dists[["district_id", "district_area_m2"]], on="district_id", how="left")
    )

    c2d = (
        inter
        .groupby(["fips", "district_id"], as_index=False)
        .agg(
            intersect_area_m2=("intersect_area_m2", "sum"),
            county_area_m2=("county_area_m2", "first"),
        )
    )
    c2d["pct_of_county_in_district"] = (
        100 * c2d["intersect_area_m2"] / c2d["county_area_m2"]
    ).round(6)

    d2c = (
        inter
        .groupby(["district_id", "fips"], as_index=False)
        .agg(
            intersect_area_m2=("intersect_area_m2", "sum"),
            district_area_m2=("district_area_m2", "first"),
        )
    )
    d2c["pct_of_district_from_county"] = (
        100 * d2c["intersect_area_m2"] / d2c["district_area_m2"]
    ).round(6)

    c2d["fips"] = c2d["fips"].astype(str).str.zfill(5)
    c2d["district_id"] = c2d["district_id"].astype(str).str.zfill(4)
    d2c["fips"] = d2c["fips"].astype(str).str.zfill(5)
    d2c["district_id"] = d2c["district_id"].astype(str).str.zfill(4)

    return c2d, d2c


def _load_crosswalk(congress, data_dir):
    """prepare the county-to-district mapping table
    """
    directory = Path(data_dir) / str(congress)
    counties = load_layer("counties", directory, exclude_fips=TERRITORY_FIPS)
    dists = load_layer("districts", directory)
    if not pd.to_numeric(dists["CDSESSN"], errors="raise").eq(congress).all():
        raise ValueError("District shapefile does not match the requested Congress")
    county_to_district_df, district_from_county_df = compute_crosswalk(counties, dists)
    return county_to_district_df


def map_county_data_to_districts(county_data, fips_col='fips_code',
                                 value_columns=None, group_columns=None, congress=120,
                                 data_dir=None, crosswalk_df=None, unmatched='warn'):
    """Convert a county-level DataFrame to district-level output.

    Returns the district-level DataFrame, preserving year and program groups.
    """
    if unmatched not in ('warn', 'error'):
        raise ValueError("unmatched must be 'warn' or 'error'")
    if not str(congress).isascii() or not str(congress).isdigit() or not 1 <= int(congress) <= 32767:
        raise ValueError('Congress must be a positive small integer')
    congress = int(congress)
    values = list(value_columns) if value_columns is not None else [c for c in MEASURES if c in county_data]
    groups = list(group_columns) if group_columns is not None else [c for c in GROUPS if c in county_data]
    identity = ['congress_number', 'state_fips_code', 'district_number']
    if (not values or len(set(values + groups + [fips_col])) != len(values + groups + [fips_col])
            or set(values + groups) & set(identity + ['district_id', 'fips', 'weight_fraction', 'pct_of_county_in_district'])):
        raise ValueError('Measures, grouping columns, and FIPS must be distinct')
    missing = set([fips_col, *groups, *values]) - set(county_data.columns)
    if missing:
        raise ValueError(f'Missing county data columns: {sorted(missing)}')
    columns = identity + groups + values
    data = county_data[[fips_col, *groups, *values]].copy()
    if data.empty:
        return pd.DataFrame(columns=columns)
    data[fips_col] = data[fips_col].astype('string').str.strip().str.replace(r'\.0$', '', regex=True).str.zfill(5)
    for column in values:
        data[column] = pd.to_numeric(data[column], errors='raise')
    directory = str(Path(data_dir).resolve()) if data_dir is not None else str(DEFAULT_DATA_DIR)
    crosswalk = (_load_crosswalk(congress, directory) if crosswalk_df is None else crosswalk_df).copy()
    crosswalk = crosswalk[['fips', 'district_id', 'pct_of_county_in_district']]
    for column, width in (('fips', 5), ('district_id', 4)):
        crosswalk[column] = crosswalk[column].astype('string').str.zfill(width)
        if crosswalk[column].isna().any() or not crosswalk[column].str.fullmatch(r'[0-9]{' + str(width) + '}').all():
            raise ValueError(f'Invalid crosswalk {column}')
    if crosswalk.duplicated(['fips', 'district_id']).any():
        raise ValueError('Duplicate county/district crosswalk pairs')
    # Remove cross-state overlaps and normalize retained county shares.
    crosswalk = crosswalk[crosswalk.fips.str[:2] == crosswalk.district_id.str[:2]].copy()
    percentages = pd.to_numeric(crosswalk['pct_of_county_in_district'], errors='raise')
    if percentages.isna().any() or (percentages < 0).any() or not percentages.lt(float('inf')).all():
        raise ValueError('Crosswalk percentages must be finite and nonnegative')
    crosswalk['pct_of_county_in_district'] = percentages
    totals = crosswalk.groupby('fips')['pct_of_county_in_district'].transform('sum')
    if (totals <= 0).any():
        raise ValueError('Crosswalk counties must have positive total percentages')
    crosswalk['weight_fraction'] = percentages / totals
    excluded = data[~data[fips_col].isin(crosswalk.fips)]
    if not excluded.empty:
        codes = excluded[fips_col].drop_duplicates().tolist()
        message = f'Unmatched county FIPS for Congress {congress}: {codes}'
        if unmatched == 'error':
            raise ValueError(message)
        log.warning('%s; excluded %d rows; excluded measure totals: %s',
                       message, len(excluded), excluded[values].sum(min_count=1).to_dict())
    crosswalk = crosswalk.rename(columns={'fips': fips_col})
    mapped = data.merge(crosswalk, on=fips_col, how='inner')
    for column in values:
        mapped[column] = mapped[column] * mapped.weight_fraction
    result = mapped.groupby(['district_id', *groups], dropna=False)[values].sum(min_count=1).reset_index()
    result['congress_number'] = congress
    result['state_fips_code'] = result.district_id.str[:2]
    result['district_number'] = result.district_id.str[2:]
    return result[columns]
