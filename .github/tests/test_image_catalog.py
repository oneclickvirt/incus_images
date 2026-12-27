"""Keep retired images available only through exact manual selections."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / '.github/scripts'))
from image_catalog import matrix, preserve_manual_releases, selection, validate


class ManualImageCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = validate(json.loads((ROOT / '.github/image-catalog.json').read_text()))

    def test_retired_leap_versions_are_only_selected_explicitly(self):
        scheduled = matrix(self.catalog, 'incus_images', distro='opensuse', kind='vm', architecture='arm64')
        self.assertEqual({row['release'] for row in scheduled['include']}, {'16.0', '16.1', 'tumbleweed'})

        for release in ('15.5', '15.6'):
            with self.subTest(release=release):
                selected = matrix(self.catalog, 'incus_images', distro='opensuse', kind='vm',
                                  architecture='arm64', exact_release=release)
                self.assertEqual(selected['include'], [{
                    'distro': 'opensuse', 'release': release, 'arch': 'arm64',
                    'runner': 'ubuntu-24.04-arm', 'kind': 'vm',
                }])
                configured = selection(self.catalog, 'opensuse', release)
                self.assertEqual(configured['releases'], [{'release': release, 'version': release}])

    def test_unknown_manual_release_and_duplicate_entries_are_rejected(self):
        with self.assertRaises(ValueError):
            selection(self.catalog, 'opensuse', '15.4')
        duplicate = deepcopy(self.catalog)
        duplicate['distros']['opensuse']['manual_releases'].append({'release': '15.5', 'version': '15.5'})
        with self.assertRaises(ValueError):
            validate(duplicate)
        with self.assertRaises(ValueError):
            matrix(self.catalog, 'incus_images', distro='opensuse', kind='vm',
                   architecture='arm64', exact_release='15.5', include_manual_releases=False)

    def test_source_refresh_preserves_retired_releases_and_drops_reintroduced_ones(self):
        fresh = deepcopy(self.catalog)
        previous = deepcopy(self.catalog)
        fresh['distros']['opensuse']['releases'].append({'release': '15.6', 'version': '15.6'})
        fresh['distros']['opensuse']['manual_releases'] = []
        updated = validate(preserve_manual_releases(fresh, previous))
        self.assertEqual(updated['distros']['opensuse']['manual_releases'], [
            {'release': '15.5', 'version': '15.5'},
        ])


if __name__ == '__main__':
    unittest.main()
