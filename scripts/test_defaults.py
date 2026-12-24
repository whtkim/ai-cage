import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import defaults, instances


class DefaultsTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(instances, 'HOME', root))
        self.enterContext(patch.object(instances, 'STORE', root / 'instances'))
        instances.STORE.mkdir()

    def test_save_reset(self):
        original = defaults.read()
        self.assertEqual(original, defaults.FACTORY)
        updated = original | dict(cpu=3, network='gateway')
        defaults.save(updated, original)
        self.assertEqual(defaults.read(), updated)
        defaults.save(original, updated)
        self.assertEqual(defaults.read(), original)

    def test_stale_save(self):
        original = defaults.read()
        defaults.save(original | dict(memory=6), original)
        with self.assertRaises(ValueError):
            defaults.save(original, original)
        self.assertEqual(defaults.read()['memory'], 6)

    def test_invalid_settings(self):
        for change in [dict(cpu=True), dict(memory=0), dict(shm=65), dict(at='24:01'),
                       dict(keep=91), dict(timezone='../bad'), dict(enabled='true'),
                       dict(network='other'), {'proxy-port': 65536}, dict(extra='value')]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                defaults.validate(defaults.FACTORY | change)

    def test_new_desktop_and_cli_isolation(self):
        values = defaults.FACTORY | dict(enabled=True, keep=2, language='zh_CN.UTF-8', scale='1')
        defaults.save(values, defaults.read())
        parser = instances.parser()
        web = instances.create(parser.parse_args(['create','web',*defaults.creation_args(values)]))
        self.assertEqual(web['schedule'], dict(enabled=True,keep=2,at='02:00'))
        self.assertEqual(web['desktop']['scale'], '1')
        cli = instances.create(parser.parse_args(['create','cli']))
        self.assertNotIn('schedule', cli)
        self.assertEqual(cli['desktop']['language'], 'en_US.UTF-8')
