from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / '.github/scripts'))
from openwrt_2410 import KERNEL, MODULE, definition, download
from verify_image_definitions import verify


class OpenWrtRetainedVMTests(unittest.TestCase):
    original = (ROOT / 'images_yaml/openwrt.yaml').read_text()

    def test_legacy_recipe_keeps_agent_and_modern_recipe_unchanged(self):
        doc = verify(definition(self.original, Path('/builder')))
        self.assertIn('kmod-vsock-virtio', self.original)
        self.assertNotIn('kmod-vsock-virtio', str(doc['packages']))
        self.assertTrue(any(f['generator'] == 'incus-agent' for f in doc['files']))
        for package in ('kmod-9pvirtio', 'kmod-fs-9p', 'virtio-console-helper'):
            self.assertIn(package, str(doc['packages']))
        paths = {f['path']: f for f in doc['files'] if 'path' in f}
        self.assertEqual(paths['/etc/modules.d/40-vsock-virtio']['content'], MODULE + '\n')
        dest = f'/lib/modules/{KERNEL}/{MODULE}.ko'
        self.assertEqual(paths[dest]['source'], '/builder/' + MODULE + '.ko')
        self.assertEqual(paths[dest]['types'], ['vm'])
        with self.assertRaises(ValueError):
            definition(self.original.replace('kmod-vsock-virtio', 'other'), Path('/builder'))

    def test_abi_guard_rejects_mismatched_release_and_kernel(self):
        doc = verify(definition(self.original, Path('/builder')))
        with tempfile.TemporaryDirectory() as tmp:
            check = doc['actions'][0]['action'].replace('/lib/modules/', tmp + '/').replace('/etc/', tmp + '/')
            def test():
                return subprocess.run(['sh', '-c', check], capture_output=True).returncode
            release = Path(tmp) / 'openwrt_release'
            release.write_text("DISTRIB_RELEASE='24.10.8'\n")
            self.assertNotEqual(test(), 0)
            (Path(tmp) / KERNEL).mkdir()
            self.assertEqual(test(), 0)
            release.write_text("DISTRIB_RELEASE='24.10.9'\n")
            self.assertNotEqual(test(), 0)

    def test_sdk_integrity_failure_stops_build(self):
        with tempfile.TemporaryDirectory() as tmp, patch('openwrt_2410.subprocess.run'):
            archive = Path(tmp) / 'sdk.tar.zst'
            archive.write_bytes(b'broken')
            with self.assertRaises(ValueError):
                download('https://example.invalid', '0' * 64, archive)
