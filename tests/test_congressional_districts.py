import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from populate_congressional_districts import load_congressional_districts, populate_congressional_districts


class CongressionalDistrictTests(unittest.TestCase):
    def test_bundled_districts_load_offline_with_names_and_codes(self):
        with patch('socket.create_connection', side_effect=AssertionError('Network access')):
            result = load_congressional_districts()
        self.assertEqual(len(result), 441)
        self.assertEqual(set(result.congress_number), {119})
        self.assertEqual(result.query("name == 'Illinois 13'").district_number.tolist(), ['13'])
        self.assertEqual(result.query("name == 'Wyoming At-large'").district_number.tolist(), ['00'])
        self.assertEqual(result.query("name == 'Alabama 1'").state_fips_code.tolist(), ['01'])
        self.assertEqual(result.query("name == 'District of Columbia At-large'").district_number.tolist(), ['98'])

    def test_unknown_congress_fails_without_download(self):
        with self.assertRaises(FileNotFoundError):
            load_congressional_districts(118)

    def test_mismatched_congress_and_duplicates_rejected(self):
        source = pd.DataFrame({'STATEFP': ['17'], 'CD119FP': ['13'], 'CDSESSN': ['118']})
        with patch('populate_congressional_districts.gpd.read_file', return_value=source):
            with self.assertRaisesRegex(ValueError, 'Congress'):
                load_congressional_districts()
        source['CDSESSN'] = '119'
        with patch('populate_congressional_districts.gpd.read_file', return_value=pd.concat([source, source])):
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                load_congressional_districts()

    def test_population_uses_upsert_and_transaction(self):
        connection = MagicMock()
        with patch('populate_congressional_districts.execute_values') as execute:
            self.assertEqual(populate_congressional_districts(connection), 441)
        connection.__enter__.assert_called_once()
        statement = execute.call_args.args[1]
        self.assertIn('ON CONFLICT', str(statement))
        self.assertIn((119, '17', '13', 'Illinois 13'), execute.call_args.args[2])

    def test_asset_checksums(self):
        directory = Path(__file__).resolve().parents[1] / 'data/district_mapping/119'
        manifest = json.loads((directory / 'manifest.json').read_text())
        for name, digest in manifest['sha256'].items():
            self.assertEqual(hashlib.sha256((directory / name).read_bytes()).hexdigest(), digest)


if __name__ == '__main__':
    unittest.main()
