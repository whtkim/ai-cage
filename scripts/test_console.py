import unittest
from unittest.mock import Mock, patch
from scripts import console


class StartupTests(unittest.TestCase):
    def test_build(self):
        p=console.StartupProgress('lab','检查启动配置')
        for line in ['aicage-stage:image','aicage-stage:image-lock','aicage-stage:image',
                     'aicage-stage:build','#30 [stage-1 23/25] RUN private',
                     '#8 [builder 3/4] COPY file','aicage-stage:unknown']:
            p.consume(line)
        snapshot=p.snapshot()
        self.assertEqual(snapshot['buildStep'],'23/25')
        self.assertEqual(snapshot['stage'],'构建桌面镜像')
        self.assertNotIn('private',str(snapshot))
        p.consume('#32 exporting to image')
        self.assertIsNone(p.snapshot()['buildStep'])
        self.assertEqual(p.snapshot()['stage'],'导出桌面镜像')
        self.assertEqual(snapshot['steps'][-1],'构建桌面镜像')

    def test_gateway(self):
        p=console.StartupProgress('lab','停止旧容器')
        for line in ['aicage-stage:image','aicage-stage:volumes','aicage-stage:compose',
                     '{"id":"Image gateway","text":"Pulling"}',
                     '{"id":"Container lab-net-1","text":"Creating"}',
                     '{"id":"Container lab-net-1","text":"Creating"}',
                     '{"id":"Container lab-desktop-1","text":"Creating"}',
                     '{"id":"Container lab-net-1","text":"Starting"}',
                     '{"id":"Container lab-net-1","text":"Waiting"}',
                     '{"id":"Container lab-desktop-1","text":"Starting"}']:
            p.consume(line)
        self.assertEqual(p.snapshot()['steps'],['停止旧容器','检查桌面镜像','准备数据卷','准备容器',
                         '拉取网关镜像','创建网关容器','创建桌面容器','启动网关容器','等待网关就绪','启动桌面容器'])

    def test_direct(self):
        p=console.StartupProgress('lab','检查启动配置')
        for line in ['aicage-stage:compose','Container lab-desktop-1  Creating',
                     'Container other-net-1 Starting','{bad json','Container lab-desktop-1  Starting']:
            p.consume(line)
        self.assertEqual(p.snapshot()['steps'],['检查启动配置','准备容器','创建桌面容器','启动桌面容器'])

    @patch('scripts.console.sp.Popen')
    def test_failure(self,popen):
        proc=popen.return_value.__enter__.return_value
        proc.stdout=['aicage-stage:build\n','#31 [stage-1 24/25] RUN private\n','curl: (92) private\n']
        proc.wait.return_value=1
        with self.assertRaisesRegex(RuntimeError,'^构建桌面镜像 24/25 失败，HTTP/2 下载中断，请检查网络后重试$'):
            console.start_instance(console.StartupProgress('lab','检查启动配置'),'start','lab')


class ConsoleTests(unittest.TestCase):
    @patch.object(console.diag, 'docker')
    def test_log_scope(self, docker):
        c = dict(project='lab', network='direct')
        with self.assertRaises(ValueError):
            console.diag.logs(c, 'net')
        docker.assert_not_called()
        docker.side_effect = ['abc', 'ready\nAuthorization: Bearer demo\nhttps://a:b@example.com']
        self.assertEqual(console.diag.logs(c, 'desktop'),
                         ['ready', '[敏感行已隐藏]', '[敏感行已隐藏]'])
        self.assertIn('label=com.docker.compose.project=lab', docker.call_args_list[0].args)

    @patch.object(console.diag, 'docker', return_value='one\ntwo')
    def test_ambiguous_container(self, docker):
        with self.assertRaises(ValueError):
            console.diag.logs(dict(project='lab', network='gateway'), 'net')
        docker.assert_called_once()

    def test_failure_hides_raw_output(self):
        message = console.diag.failure('Port reserved or unavailable: 16001 password=hidden')
        self.assertIn('端口', message)
        self.assertNotIn('hidden', message)

    @patch.object(console.net.sp, 'check_output')
    def test_ip_requires_opt_in(self, run):
        c = dict(project='lab', network='direct')
        run.side_effect = ['desktop', '192.0.2.2', 'desktop', '200']
        self.assertEqual(console.net.probe(c), dict(dns=True, https=True))
        self.assertNotIn('ipify', str(run.call_args_list))
        run.side_effect = ['desktop', '192.0.2.2', 'desktop', '200', 'desktop', '192.0.2.3']
        self.assertEqual(console.net.probe(c, True)['ip'], '192.0.2.3')
        self.assertIn('https://api.ipify.org', run.call_args.args[0])

    @patch.object(console.net.sp, 'check_output')
    def test_gateway_checks_before_probing(self, run):
        run.side_effect = ['net', 'policy accept', 'net', 'default dev tun0']
        result = console.net.probe(dict(project='lab', network='gateway'), True)
        self.assertEqual(result, dict(lockdown=False, route=True))
        self.assertNotIn('curl', str(run.call_args_list))

    @patch.object(console.core, 'save')
    def test_direct_requires_confirmation(self, save):
        c = dict(network='gateway', proxy_host='host.docker.internal', proxy_port=10808, proxy='lab')
        data = dict(mode='direct', before=console.net.settings(c))
        with self.assertRaises(ValueError):
            console.net.configure(c, data)
        save.assert_not_called()
        console.net.configure(c, data | dict(allowDirect=True))
        self.assertNotIn('proxy', save.call_args.args[0])
        self.assertEqual(save.call_args.args[0]['network'], 'direct')

    def test_invalid_backup_id(self):
        for ident in ('../other', None, '20261224T043515Z-11182d45/..'):
            with self.assertRaises(ValueError):
                console.backup_path({}, ident)

    @patch.object(console.shutil, 'rmtree')
    def test_delete_confirmation(self, remove):
        ident = '20261224T043515Z-11182d45'
        with patch.object(console, 'backup_path', return_value=console.core.ROOT/ident):
            with self.assertRaises(ValueError):
                console.backup_action({}, dict(action='deleteBackup', backup=ident, check='wrong'))
        remove.assert_not_called()

    @patch.object(console.core, 'services', return_value={})
    @patch.object(console.core, 'runtime', return_value=dict(identity='id', image='test'))
    @patch.object(console.sp, 'run', side_effect=console.sp.CalledProcessError(1, 'grep'))
    @patch.object(console.core, 'task')
    def test_missing_identity_blocks_backup(self, task, run, runtime, services):
        with self.assertRaisesRegex(ValueError, '身份卷'):
            console.backup_action(dict(project='test',has_started=True), dict(action='backup'))
        task.assert_not_called()

    @patch.object(console.core, 'services', return_value={})
    @patch.object(console.sp, 'run')
    def test_first_start_required(self, run, services):
        with self.assertRaisesRegex(ValueError, '启动一次'):
            console.backup_action(dict(project='test',has_started=False),dict(action='backup'))
        run.assert_not_called()

    def test_management_guards(self):
        c = dict(project='p', network='direct', resources={'cpu': '2'})
        data = dict(name='lab', project='p', confirm='lab', action='edit',
                    before={'resources.cpu': '1'}, changes={'resources.cpu': '3'})
        with (patch.object(console.core, 'records', return_value={'lab': c}),
              patch.object(console.core, 'lock'),
              patch.object(console.core, 'services', return_value={}) as services,
              patch.object(console.core, 'save') as save,
              patch.object(console.core, 'purge') as purge,
              patch.object(console.core, 'clone') as clone):
            for change in ({}, dict(project='old', action='remove'),
                           dict(action='clone', mode='full', destination='new', confirm=''),
                           dict(changes={'network': 'direct'})):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    console.manage(data | change)
            services.return_value = {'p': {'desktop': 'running'}}
            with self.assertRaises(ValueError):
                console.manage(data | dict(action='remove'))
            c['removed'] = True
            with self.assertRaises(ValueError):
                console.manage(data | dict(action='purge'))
            save.assert_not_called()
            purge.assert_not_called()
            clone.assert_not_called()

    def test_display_config(self):
        desktop = dict(scale='2', language='zh_CN.UTF-8', timezone='Asia/Shanghai')
        record = dict(desktop=desktop | {'secret': 'hidden'}, network='direct', proxy_port=10808)
        self.assertEqual(console.display_config(record), desktop | {'proxy_port': None})
        record['network'] = 'gateway'
        self.assertEqual(console.display_config(record), desktop | {'proxy_port': 10808})

    @patch.object(console.core, 'records', return_value={'lab': {'project': 'p'}})
    def test_actions(self, records):
        data = dict(name='lab', project='p', action='restart', confirm='lab')
        self.assertEqual(console.command(data), ['restart', 'lab'])
        for change in (dict(action='delete'), dict(project='old'), dict(confirm='')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                console.command(data | change)

    @patch.object(console.core, 'records', return_value={})
    @patch.object(console.core, 'template_path')
    def test_create(self, path, records):
        path.return_value.exists.return_value = False
        data = dict(action='create', name='lab', network='direct', template='base',
                    cpu=2, memory=4, port=0)
        self.assertNotIn('--port', console.command(data))
        for change in (dict(cpu=False), dict(memory=65), dict(cpu=0), dict(port=80),
                       dict(network='gateway')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                console.command(data | change)

    def test_request_origin(self):
        host = '127.0.0.1:16000'
        for key in ('Host', 'Origin', 'X-AICage'):
            handler = object.__new__(console.Handler)
            handler.path = '/api/action'
            handler.server = Mock(authority=host)
            handler.headers = {'Host': host, 'Origin': 'http://' + host,
                               'X-AICage': '1', 'Content-Type': 'application/json'}
            handler.headers[key] = 'invalid'
            handler.reply = Mock()
            handler.do_POST()
            handler.reply.assert_called_once_with(403, {})

    @patch.object(console.core.time, 'sleep')
    @patch.object(console.core, 'allocate', side_effect=[ValueError(), 16001])
    def test_port_retry(self, allocate, sleep):
        self.assertEqual(console.core.wait_port(16001), 16001)
        allocate.assert_called_with(set(), 16001)
