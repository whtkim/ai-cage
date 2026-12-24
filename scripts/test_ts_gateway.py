import json
import os
from pathlib import Path
import subprocess as sp
import tempfile
import unittest
from unittest.mock import patch

from scripts import console, console_network as net, instances as core, network, ts_gateway as ts


NODE = '100.70.20.1'
PEER = dict(ID='peer1', HostName='office', TailscaleIPs=[NODE, 'fd7a:115c:a1e0::1'],
            Online=True, ExitNode=True, ExitNodeOption=True)
STATUS = dict(BackendState='Running', Self={'Online': True}, Peer={'p': PEER},
              ExitNodeStatus={'ID': 'peer1', 'Online': True})


class ExitTests(unittest.TestCase):
    def test_selection(self):
        data = ts.summarize(STATUS, NODE)
        self.assertTrue(data['ready'])
        self.assertEqual([n['address'] for n in data['nodes']], [NODE])
        for raw in [dict(STATUS, BackendState='NeedsLogin'), dict(STATUS, Peer=None),
                    dict(STATUS, ExitNodeStatus={'ID': 'wrong', 'Online': True}),
                    dict(STATUS, Peer={'p': dict(PEER, Online=False)}),
                    dict(STATUS, Peer={'p': dict(PEER, ExitNode=False)}),
                    dict(STATUS, Peer={'p': dict(PEER, ExitNode=False, ExitNodeOption=False)})]:
            self.assertFalse(ts.summarize(raw, NODE)['ready'])
        self.assertFalse(ts.summarize(STATUS, '100.70.20.2')['ready'])

    def test_login_url_is_opt_in(self):
        raw = dict(BackendState='NeedsLogin', AuthURL='https://login.tailscale.com/a/example',
                   User={'id': 'private'}, Peer=None)
        self.assertNotIn('private', json.dumps(ts.summarize(raw)))
        self.assertNotIn('authURL', ts.summarize(raw))
        self.assertEqual(ts.summarize(raw, login=True)['authURL'], raw['AuthURL'])
        raw['AuthURL'] = 'https://login.tailscale.com.invalid/a/example'
        self.assertNotIn('authURL', ts.summarize(raw, login=True))

    def test_reapply_persisted_exit(self):
        with patch.object(ts,'container',return_value='cid'), patch.object(ts,'docker') as run, \
                patch.object(ts,'read_status',side_effect=[
                    ts.summarize(dict(STATUS,Peer={'p':dict(PEER,ExitNode=False)}),NODE),
                    ts.summarize(STATUS,NODE)]), patch.object(ts.time,'sleep'):
            ts.wait_ready('project',NODE)
            self.assertIn('--exit-node='+NODE,run.call_args.args)
            self.assertIn('--exit-node-allow-lan-access=false',run.call_args.args)

    def test_validation(self):
        for value in ['127.0.0.1', '100.128.0.1', '1.1.1.1', '100.100.100.100',
                      NODE+' --reset', '::1', 123, None, '']:
            with self.assertRaises(ValueError):
                ts.address(value)
        for invalid in [dict(upstream='unknown'), dict(allowLAN=True), dict(killSwitch=False),
                        dict(profile='test'), dict(proxyPort=1080)]:
            with self.assertRaises(ValueError):
                ts.options({'upstream':'tailscale', 'exitNode':NODE, **invalid},'gateway')
        with self.assertRaises(ValueError):
            ts.options({'upstream':'tailscale'}, 'direct')

    def test_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ['alpha','beta']:
                project = 'ac8-'+name+'-123456789abc'
                env = dict(NETWORK_MODE='gateway', AC_UPSTREAM='tailscale',
                           AC_REGISTRY=tmp, AC_EXIT_NODE=NODE)
                desktop = dict(hostname=name, networks={'default':None}, sysctls={},
                               ports=[dict(published='3001')], environment={'DNS_IPV4_ONLY':'true'})
                cfg = dict(name=project, services={'desktop':desktop}, volumes={})
                self.assertEqual(network.configure(cfg, env, Path(tmp)), 'net')
                proxy = cfg['services']['tailscale']
                self.assertNotIn('ports', proxy)
                self.assertNotIn('cap_add', proxy)
                self.assertEqual(proxy['environment']['TS_SOCKS5_SERVER'], ':1055')
                self.assertIn('--exit-node='+NODE, proxy['environment']['TS_EXTRA_ARGS'])
                self.assertEqual(cfg['volumes']['tailscale-state']['name'], project+'-tailscale')
                self.assertEqual(desktop['network_mode'], 'service:net')
                self.assertNotIn('tailscale-state', str(desktop))
                self.assertEqual(cfg['services']['net']['environment']['PROXY_HOST'],'tailscale')
                settings = json.loads((Path(tmp)/'gateway.json').read_text())
                self.assertEqual(settings['outbounds'][0]['server_port'],1055)
                self.assertTrue(any(r.get('ip_is_private') for r in settings['route']['rules']))

    def test_cli_legacy_and_clone(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(core,'HOME',Path(tmp)), \
                patch.object(core,'STORE',Path(tmp)), patch.object(core,'allocate',return_value=5001):
            parser = core.parser()
            old = core.create(parser.parse_args(['create','alpha','--network','gateway']))
            self.assertNotIn('AC_UPSTREAM', core.environment(old))
            before = net.settings(old)
            net.configure(old,dict(mode='gateway',before=before,upstream='tailscale',exitNode=NODE))
            c = core.records()['alpha']
            self.assertEqual(core.environment(c)['AC_EXIT_NODE'], NODE)
            self.assertNotIn('profile', net.settings(c))
            self.assertNotIn('proxy', c)
            with self.assertRaises(ValueError):
                net.configure(c,dict(mode='direct',before=net.settings(c)))
            with self.assertRaises(ValueError):
                net.configure(c,dict(mode='gateway',before=before,upstream='tailscale'))
            with patch.object(ts,'close_login') as stop:
                net.configure(c,dict(mode='gateway',before=net.settings(c),upstream='socks5',
                                     host='host.docker.internal',port=10808))
                stop.assert_called_once_with(c['project'])
            self.assertEqual(net.settings(core.records()['alpha']),before)
            args=parser.parse_args(['clone','alpha','beta','--network','gateway',
                                    '--upstream','tailscale','--exit-node',NODE])
            args.name=args.destination
            other=core.create(args,dict(c,image='mock'))
            self.assertNotEqual(ts.volume(c['project']),ts.volume(other['project']))

    def test_probe_and_partial_state(self):
        c=dict(name='test',project='test',network='gateway',upstream='tailscale',exit_node=NODE)
        live=dict(test={'net':'running','desktop':'running'})
        self.assertEqual(core.status(c,live),'partial')
        live['test']['tailscale']='running'
        self.assertEqual(core.status(c,live),'running')
        with patch.object(ts,'status',return_value={'ready':False}), patch.object(sp,'check_output') as run:
            self.assertEqual(net.probe(c,True),{'exitNode':False})
            run.assert_not_called()

    def test_api(self):
        data=dict(action='create',name='temp',network='gateway',template='base',
                  upstream='tailscale',exitNode=NODE,port=3010,cpu=2,memory=4)
        with patch.object(core,'records',return_value={}), patch.object(console.defaults,'creation_args',return_value=[]):
            args=console.command(data)
            self.assertEqual(args[args.index('--exit-node')+1],NODE)
            self.assertNotIn('--proxy-port',args)
            with self.assertRaises(ValueError):
                console.command(dict(data,network='direct'))
            with self.assertRaises(ValueError):
                console.command(dict(data,exitNode='127.0.0.1'))


@unittest.skipUnless(os.environ.get('AICAGE_TS_SMOKE')=='1','requires Docker and Tailscale login endpoint')
class DockerSmoke(unittest.TestCase):
    def test_no_login(self):
        with tempfile.TemporaryDirectory() as root:
            env = dict(os.environ, AICAGE_HOME=root)
            def cli(*args, success=True):
                result=sp.run([str(core.ROOT/'aicage'), *args], env=env, text=True,
                              timeout=200,capture_output=True)
                self.assertEqual(result.returncode==0, success, result.stderr[-600:])
                return result.stdout if success else result.stderr
            name='ts-validation'
            cli('create',name,'--network','gateway','--upstream','tailscale')
            project=json.loads(cli('inspect',name))['project']
            try:
                self.assertIn('exit node required',cli('start',name,success=False))
                result=json.loads(cli('tailscale','login',name))
                print('Temporary login state:',result['state'],'authorization URL:',bool(result.get('authURL')))
                self.assertFalse(result['ready'])
                self.assertNotIn('authURL',json.loads(cli('tailscale','status',name)))
                cli('tailscale','select',name,NODE)
                err=cli('start',name,success=False)
                self.assertIn('Tailscale',err)
                self.assertFalse(core.services().get(project))
                self.assertFalse(json.loads(cli('inspect',name))['has_started'])
                self.assertTrue(result.get('authURL'))
                self.check_bridge(Path(root)/'runtime'/project/'runtime.json')
            finally:
                cli('stop',name)
                cli('remove',name)
                cli('purge',name,'--confirm',name)
                self.assertFalse(ts.container(project,auth=True))
                self.assertFalse(ts.docker('volume','ls','-q','--filter','label=io.aicage.project='+project))

    def check_bridge(self, plan):
        # A sleeping upstream has no credentials, no listener and no desktop traffic.
        config=json.loads(plan.read_text())
        config['services']['tailscale']=dict(image=ts.IMAGE,entrypoint=['sleep','180'])
        config['services']['net']['ports']=[]
        temp=plan.with_name('bridge-check.json')
        temp.write_text(json.dumps(config))
        args=['docker','compose','-f',str(temp)]
        try:
            check=sp.run([*args,'up','-d','--wait','--wait-timeout','35','net'],
                         text=True,capture_output=True,timeout=90)
            if check.returncode:
                logs=sp.run([*args,'logs','net'],capture_output=True,text=True)
                self.fail(check.stderr[-500:]+logs.stdout[-500:])
            for service in ('net','tailscale'):
                cid=sp.check_output([*args,'ps','-q',service],text=True).strip()
                self.assertFalse(ts.docker('port',cid))
            rules=sp.check_output([*args,'exec','-T','net','nft','list','chain','inet','cage','lockdown'],text=True)
            self.assertIn('policy drop',rules)
            self.assertIn('tcp dport 1055',rules)
        finally:
            sp.run([*args,'down'],check=True,capture_output=True)
