import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import console_files as files


class FileTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(files, 'ROOT', root))
        self.folder = root / 'docs'
        self.folder.mkdir()
        self.mount = dict(path=str(self.folder), mode='rw')
        self.c = dict(mounts={'work': self.mount})
        self.data = dict(alias='work', folder='docs', filename='sample', content='AAE=')

    def call(self, action, **options):
        return files.transfer(self.c, self.data | dict(action=action) | options)

    def test_no_overwrite(self):
        self.call('upload')
        with self.assertRaises(ValueError):
            self.call('upload', content='YWJj')
        self.assertEqual(self.call('download'), 'AAE=')

    def test_read_only(self):
        self.mount['mode'] = 'ro'
        with self.assertRaises(ValueError):
            self.call('upload')
        self.assertEqual(self.call('browse'), [])

    def test_path_bounds(self):
        for value in ('..', '.', '/tmp', 'a/b', ''):
            with self.assertRaises(ValueError):
                self.call('browse', parts=[value])
            with self.assertRaises(ValueError):
                self.call('upload', filename=value)

    def test_links(self):
        (self.folder/'link').symlink_to(self.folder.parent)
        self.assertEqual(self.call('browse'), [])
        with self.assertRaises(OSError):
            self.call('browse', parts=['link'])

    @patch.object(files, 'LIMIT', 1)
    def test_size(self):
        with self.assertRaises(ValueError):
            self.call('upload')
        self.assertEqual(self.call('browse'), [])
