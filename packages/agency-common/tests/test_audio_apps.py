"""Portable parsing and desktop quoting for the external-drive installer."""
import importlib.util
from pathlib import Path
import struct
import unittest

spec = importlib.util.spec_from_file_location('audio_apps', Path(__file__).resolve().parents[3] / 'scripts/audio_apps.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class AudioAppsTests(unittest.TestCase):
    def test_runtime_magic_is_not_a_filesystem(self):
        data = bytearray(256)
        data[4:8] = b'hsqs'
        data[128:132] = b'hsqs'
        struct.pack_into('<H', data, 156, 4)
        self.assertEqual(module.squashfs_offset(data), 128)

    def test_truncated_header_is_rejected(self):
        with self.assertRaises(ValueError):
            module.squashfs_offset(b'ELFhsqs')

    def test_desktop_reserved_characters(self):
        self.assertEqual(module.desktop_quote('a %F $b'), '"a %%F \\$b"')


if __name__ == '__main__':
    unittest.main()
