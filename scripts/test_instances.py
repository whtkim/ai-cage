import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from scripts import instances as cli


class RegistryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        override = patch.multiple(cli, HOME=root, STORE=root/'instances')
        override.start()
        self.addCleanup(override.stop)
        cli.STORE.mkdir()

    def register(self, name, *args):
        return cli.create(cli.parser().parse_args(['create',name,*args]))

    def test_reservations(self):
        a = self.register('work')
        b = self.register('dev')
        self.assertNotEqual(a['port'], b['port'])
        with self.assertRaises(ValueError):
            self.register('work')
        with self.assertRaises(ValueError):
            self.register('office','--port',str(a['port']))
        self.assertEqual(set(cli.records()),{'work','dev'})

    def test_live_port(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            sock.listen()
            with self.assertRaises(ValueError):
                cli.allocate(set(),sock.getsockname()[1])

    def test_isolation(self):
        with patch.dict(os.environ,PROFILE='other',COMPOSE_PROJECT_NAME='other',
                        AICAGE_SHARED_DIR='/private/tmp',NETWORK_MODE='direct'):
            c = self.register('test','--network','gateway')
            env = cli.environment(c)
            self.assertNotIn('PROFILE',env)
            self.assertNotIn('AICAGE_SHARED_DIR',env)
            self.assertEqual(env['NETWORK_MODE'],'gateway')
            self.assertEqual(env['COMPOSE_PROJECT_NAME'],c['project'])
            self.assertEqual(cli.status(c,{c['project']:{'desktop':'running'}}),'partial')

    def test_edit(self):
        self.register('edit')
        args = cli.parser().parse_args(['config','set','edit','resources.cpu','4'])
        with patch.object(cli,'services',return_value={}):
            cli.execute(args)
        self.assertEqual(cli.records()['edit']['resources']['cpu'],'4')
        args.value='0'
        with patch.object(cli,'services',return_value={}):
            with self.assertRaises(ValueError):
                cli.execute(args)
        self.assertEqual(cli.records()['edit']['resources']['cpu'],'4')
