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

    @patch.object(cli.sp,'run')
    def test_only_successful_up_enables_backups(self,run):
        c=self.register('lab')
        cli.task(c,'init')
        self.assertFalse(cli.has_started(cli.records()['lab']))
        run.side_effect=cli.sp.CalledProcessError(1,'up')
        with self.assertRaises(cli.sp.CalledProcessError):
            cli.task(c,'up')
        self.assertFalse(cli.has_started(cli.records()['lab']))
        run.side_effect=None
        cli.task(c,'up')
        cli.task(c,'down')
        self.assertTrue(cli.has_started(cli.records()['lab']))

    def test_legacy_start_state(self):
        c=self.register('lab')
        del c['has_started']
        path=cli.HOME/'runtime'/c['project']/'state.json'
        self.assertFalse(cli.has_started(c))
        path.parent.mkdir(parents=True)
        path.write_text('{"image":"seed","pinned":true}')
        self.assertFalse(cli.has_started(c))
        path.write_text('{"network_mode":"direct"}')
        self.assertTrue(cli.has_started(c))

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

    def test_software_templates(self):
        with patch.object(cli,'task'):
            for name in ('base','developer','ai','full'):
                cli.execute(cli.parser().parse_args(['create',name,'--template',name]))
                c=cli.records()[name]
                self.assertEqual(cli.environment(c)['AC_SOFTWARE'],name)

    def test_seed(self):
        src=self.register('seed','--cpu','3','--memory','1536m')
        src.update(mounts={'shared':{}},proxy='private')
        with patch.object(cli,'runtime',return_value={'image':'seed'}),patch.object(
                cli.sp,'check_output',return_value='sha256:'+'a'*64):
            data=cli.snapshot(src)
        self.assertEqual(set(data),{'image','network','desktop','resources'})
        args=cli.parser().parse_args(['create','copy','--cpu','1'])
        dst=cli.create(args,data)
        self.assertEqual(dst['resources']['cpu'],'1')
        self.assertEqual(dst['resources']['memory'],'1536m')
        self.assertNotEqual(dst['project'],src['project'])
        data['network']='gateway'
        with self.assertRaises(ValueError):
            cli.create(cli.parser().parse_args(['create','bad']),data)

    def test_private_confirmation(self):
        self.register('seed')
        with self.assertRaisesRegex(ValueError,'include-private'):
            cli.execute(cli.parser().parse_args(['clone','seed','copy','--mode','full']))
        self.assertNotIn('copy',cli.records())

    def test_proxy(self):
        with patch.object(cli.getpass,'getpass',return_value='test-password'):
            cli.execute(cli.parser().parse_args(['proxy','add','lab','--port','10808','--username','test']))
        c=self.register('office','--network','gateway','--proxy','lab')
        self.assertNotIn('test-password',str(cli.environment(c)))
        self.assertNotIn('test-password',str(cli.records()))
        self.assertEqual(cli.proxy_path('lab').stat().st_mode & 0o777,0o600)
        with self.assertRaises(ValueError):
            cli.execute(cli.parser().parse_args(['proxy','remove','lab']))
        with self.assertRaises(ValueError):
            self.register('direct','--proxy','lab')

    def test_mount(self):
        c=self.register('demo')
        with tempfile.TemporaryDirectory() as folder, patch.object(cli,'task'):
            cli.edit_mount(c,cli.parser().parse_args(['mount','add','demo','docs',folder]))
            self.assertEqual(cli.environment(c)['AICAGE_MOUNT_DOCS_MODE'],'ro')
            with self.assertRaises(ValueError):
                cli.edit_mount(c,cli.parser().parse_args(['mount','add','demo','private',str(cli.HOME)]))
            cli.edit_mount(c,cli.parser().parse_args(['mount','remove','demo','docs']))
            self.assertTrue(Path(folder).exists())

    def test_network_counted_once(self):
        c=self.register('demo','--network','gateway')
        lines='a '+c['project']+' desktop\nb '+c['project']+' net'
        output='\n'.join(cli.json.dumps(dict(ID=i,CPUPerc='0%',MemUsage='1m',NetIO='42kB',BlockIO='0'))
                         for i in 'ab')
        with patch.object(cli.sp,'check_output',side_effect=[lines,output]),patch('builtins.print') as show:
            cli.stats(None,True)
            self.assertEqual(show.call_args.args[0].count('42kB'),1)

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
