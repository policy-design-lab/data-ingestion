"""Populate Congress-specific district names from bundled Census shapefiles."""
from pathlib import Path

import geopandas as gpd
import pandas as pd

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / 'data' / 'district_mapping'
STATE_NAMES = {
    '01': 'Alabama', '02': 'Alaska', '04': 'Arizona', '05': 'Arkansas',
    '06': 'California', '08': 'Colorado', '09': 'Connecticut', '10': 'Delaware',
    '11': 'District of Columbia', '12': 'Florida', '13': 'Georgia', '15': 'Hawaii',
    '16': 'Idaho', '17': 'Illinois', '18': 'Indiana', '19': 'Iowa', '20': 'Kansas',
    '21': 'Kentucky', '22': 'Louisiana', '23': 'Maine', '24': 'Maryland',
    '25': 'Massachusetts', '26': 'Michigan', '27': 'Minnesota', '28': 'Mississippi',
    '29': 'Missouri', '30': 'Montana', '31': 'Nebraska', '32': 'Nevada',
    '33': 'New Hampshire', '34': 'New Jersey', '35': 'New Mexico', '36': 'New York',
    '37': 'North Carolina', '38': 'North Dakota', '39': 'Ohio', '40': 'Oklahoma',
    '41': 'Oregon', '42': 'Pennsylvania', '44': 'Rhode Island', '45': 'South Carolina',
    '46': 'South Dakota', '47': 'Tennessee', '48': 'Texas', '49': 'Utah',
    '50': 'Vermont', '51': 'Virginia', '53': 'Washington', '54': 'West Virginia',
    '55': 'Wisconsin', '56': 'Wyoming', '60': 'American Samoa', '66': 'Guam',
    '69': 'Northern Mariana Islands', '72': 'Puerto Rico', '78': 'U.S. Virgin Islands',
}


def load_congressional_districts(congress=119, data_dir=None):
    """Return district reference rows without downloading data or reading counties.

    Include every district in the shapefile, including nonvoting districts.
    Census 00 (at-large) and 98 (delegate/resident commissioner) remain distinct
    stored codes; both use an At-large display name.
    """
    if not str(congress).isascii() or not str(congress).isdigit() or not 1 <= int(congress) <= 32767:
        raise ValueError('Congress must be a positive small integer')
    congress = int(congress)
    directory = (Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR) / str(congress) / 'districts'
    shapes = list(directory.glob('*.shp')) + list(directory.glob('*.zip'))
    if len(shapes) != 1:
        raise FileNotFoundError(f'Expected one bundled district shapefile or ZIP in {directory}')
    source = gpd.read_file(shapes[0], ignore_geometry=True)
    district_column = f'CD{congress}FP'
    required = {'STATEFP', district_column, 'CDSESSN'}
    if not required.issubset(source.columns):
        raise ValueError(f'District shapefile must contain {sorted(required)}')
    if source.empty or not pd.to_numeric(source['CDSESSN'], errors='raise').eq(congress).all():
        raise ValueError('Shapefile Congress does not match the requested Congress')
    result = source[['STATEFP', district_column]].rename(
        columns={'STATEFP': 'state_fips_code', district_column: 'district_number'}).copy()
    for column in ('state_fips_code', 'district_number'):
        result[column] = result[column].astype('string').str.zfill(2)
        if result[column].isna().any() or not result[column].str.fullmatch(r'[0-9]{2}').all():
            raise ValueError(f'Invalid {column} in district shapefile')
    if result.duplicated(['state_fips_code', 'district_number']).any():
        raise ValueError('Duplicate district identities in shapefile')
    states = result['state_fips_code'].map(STATE_NAMES)
    if states.isna().any():
        raise ValueError('Unknown state FIPS in district shapefile')
    labels = result['district_number'].map(
        lambda number: 'At-large' if number in {'00', '98'} else str(int(number)))
    result['name'] = states + ' ' + labels
    result['congress_number'] = congress
    return result[['congress_number', 'state_fips_code', 'district_number', 'name']].sort_values(
        ['state_fips_code', 'district_number']).reset_index(drop=True)
