import unittest
from unittest.mock import patch
from scripts import images


class ImageTests(unittest.TestCase):
    def setUp(self):
        self.c = {'project': 'lab'}
        self.data = dict(operation='delete', current='a', tag='test', id='b', check='test')
        self.row = dict(tag='test', id='b', role='other')
        for name, result in [('core.runtime', dict(image='lab:base', image_id='a')),
                             ('software.identify', 'a'), ('inventory', [self.row]),
                             ('core.services', {})]:
            self.enterContext(patch('scripts.images.'+name, return_value=result))
        self.enterContext(patch.object(images.core, 'lock'))
        self.run = self.enterContext(patch.object(images.sp, 'run'))

    def test_protected_versions(self):
        for role in ('current', 'previous', 'invalid'):
            self.row['role'] = role
            with self.assertRaises(ValueError):
                images.change(self.c, self.data)
        self.run.assert_not_called()

    def test_stale_or_unconfirmed(self):
        for change in (dict(current='changed'), dict(id='changed'), dict(check='wrong')):
            with self.assertRaises(ValueError):
                images.change(self.c, self.data | change)
        self.run.assert_not_called()

    @patch.object(images.sp, 'check_output', return_value=b'container')
    def test_used_image(self, output):
        with self.assertRaises(ValueError):
            images.change(self.c, self.data)
        self.run.assert_not_called()

    @patch.object(images.sp, 'check_output', return_value=b'')
    def test_scoped_deletion(self, output):
        images.change(self.c, self.data)
        self.run.assert_called_once_with(['docker','image','rm','--no-prune','lab:test'],
                                         check=True,timeout=60)
