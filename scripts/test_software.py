import unittest
from unittest.mock import patch
from scripts import software


class SoftwareTests(unittest.TestCase):
    def setUp(self):
        self.c = {'project': 'lab'}
        self.data = dict(package='ripgrep', operation='remove', image='old')
        state = dict(image='lab:base', image_id='old')
        for target, value in [('core.lock', None), ('core.runtime', state),
                              ('identify', 'old'), ('build', None)]:
            mock = self.enterContext(patch('scripts.software.'+target))
            if target != 'core.lock':
                mock.return_value = value
            if target == 'build':
                self.build = mock

    def test_invalid_package(self):
        with self.assertRaises(ValueError):
            software.apply(self.c, self.data | dict(package='ripgrep; true'))
        self.build.assert_not_called()

    def test_stale_image(self):
        with self.assertRaisesRegex(ValueError, '镜像已变化'):
            software.apply(self.c, self.data | dict(image='other'))
        self.build.assert_not_called()

    @patch.object(software, 'versions', side_effect=[{'ripgrep':'1', 'other':'1'}, {}])
    def test_rejects_other_removals(self, versions):
        with self.assertRaisesRegex(ValueError, '连带卸载'):
            software.apply(self.c, self.data)

    @patch.object(software.core, 'services', return_value={})
    @patch.object(software, 'versions', side_effect=[{'ripgrep':'1'}, {'ripgrep':'2'}])
    @patch.object(software.core, 'HOME')
    def test_upgrade(self, home, versions, services):
        result = software.apply(self.c, self.data | dict(operation='upgrade'))
        self.assertEqual(result, dict(version='2', changed=True))
        self.build.assert_called_once()
