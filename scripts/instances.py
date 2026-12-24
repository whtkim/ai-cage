"""Local instance registry and CLI for AICage."""
import argparse
from contextlib import contextmanager
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess as sp
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.getenv('AICAGE_HOME', '~/.aicage')).expanduser().resolve()
STORE = HOME / 'instances'
FIELDS = {'resources.cpu':'CPU_LIMIT', 'resources.memory':'MEM_LIMIT',
          'resources.shm_size':'SHM_SIZE', 'desktop.scale':'DESKTOP_SCALE',
          'desktop.timezone':'TZ', 'desktop.language':'DESKTOP_LANG'}
ACTIONS = {'start':'up', 'stop':'down', 'open':'open', 'shell':'shell',
           'logs':'logs', 'doctor':'check', 'network-check':'network-check'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


@contextmanager
def lock(path):
    with path.open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def validate(c):
    require(re.fullmatch('[a-z][a-z0-9-]{0,29}', c['name']), 'Invalid name')
    require(re.fullmatch('ac8-'+c['name']+'-[0-9a-f]{12}',c['project']), 'Invalid project')
    require(c['network'] in ('direct','gateway'), 'Invalid mode')
    require(1024 <= c['port'] <= 65535 and 1 <= c['proxy_port'] <= 65535, 'Invalid port')
    if c['proxy_host'] != 'host.docker.internal':
        ipaddress.IPv4Address(c['proxy_host'])
    r,d = c['resources'],c['desktop']
    require(re.fullmatch(r'\d+(\.\d+)?',r['cpu']) and 0 < float(r['cpu']) <= 256, 'Invalid CPU')
    for key in ('memory','shm_size'):
        require(re.fullmatch('[1-9][0-9]*[mg]',r[key]), 'Expected size like 512m or 4g')
    require(d['scale'] in ('1','2'), 'Scale must be 1 or 2')
    require(d['language'] in ('en_US.UTF-8','zh_CN.UTF-8'), 'Unsupported language')
    ZoneInfo(d['timezone'])


def save(c):
    validate(c)
    dest = STORE / c['name']
    dest.mkdir(exist_ok=True)
    tmp = dest / ('tmp-'+secrets.token_hex(6))
    tmp.write_text(json.dumps(c,indent=2)+'\n')
    tmp.replace(dest/'instance.json')


def records():
    result = {}
    for path in sorted(STORE.glob('*/instance.json')):
        c = json.loads(path.read_text())
        validate(c)
        require(path.parent.name == c['name'], 'Instance name mismatch')
        result[c['name']] = c
    return result


def allocate(used, requested=None):
    for port in ([requested] if requested is not None else range(3001, 65536)):
        require(1024 <= port <= 65535,'Invalid desktop port')
        if port in used:
            continue
        with socket.socket() as sock:
            try:
                sock.bind(('127.0.0.1',port))
            except OSError:
                continue
        return port
    raise ValueError('Port reserved or unavailable: '+str(requested))


def create(a):
    with lock(HOME/'registry.lock'):
        all_cfg = records()
        require(a.name not in all_cfg,'Instance already exists: '+a.name)
        c = dict(name=a.name,project='ac8-'+a.name+'-'+secrets.token_hex(6),
                 port=allocate({v['port'] for v in all_cfg.values()},a.port),
                 network=a.network,proxy_host=a.proxy_host,proxy_port=a.proxy_port,
                 resources=dict(cpu=a.cpu,memory=a.memory,shm_size=a.shm_size),
                 desktop=dict(timezone=a.timezone,language=a.language,scale=a.scale))
        save(c)
        return c


def environment(c):
    env = {k:v for k,v in os.environ.items() if k in
           ('PATH','HOME','USER','TMPDIR','LANG','SSH_AUTH_SOCK','TERM','DOCKER_HOST',
            'DOCKER_CONFIG','DOCKER_CONTEXT','DOCKER_TLS_VERIFY','DOCKER_CERT_PATH')}
    env.update(COMPOSE_DISABLE_ENV_FILE='1', COMPOSE_PROJECT_NAME=c['project'],
               AC_REGISTRY=str(HOME), DESKTOP_HOSTNAME='aicage-'+c['name'],
               NETWORK_MODE=c['network'], DESKTOP_PORT=str(c['port']),
               PROXY_HOST=c['proxy_host'], PROXY_PORT=str(c['proxy_port']),
               RESTART_POLICY='no')
    for field,key in FIELDS.items():
        section,sub = field.split('.')
        env[key] = c[section][sub]
    return env


def task(c, action):
    sp.run([sys.executable,str(ROOT/'scripts/manage.py'),action],
           env=environment(c),cwd=ROOT,check=True)


def services():
    fmt = '{{.Label "com.docker.compose.project"}} {{.Label "com.docker.compose.service"}} {{.State}}'
    lines = sp.check_output(['docker','ps','-a','--filter','label=com.docker.compose.project',
                             '--format',fmt], text=True)
    result = {}
    for line in lines.splitlines():
        parts = line.split()
        if len(parts)==3:
            project, service, status = parts
            result.setdefault(project,{})[service] = status
    return result


def status(c, live):
    states = live.get(c['project'],{})
    if not states:
        return 'stopped'
    required = ['desktop','net'] if c['network']=='gateway' else ['desktop']
    return 'running' if all(states.get(k)=='running' for k in required) else 'partial'


def display(items, as_json):
    live = services()
    rows = [dict(name=c['name'],status=status(c,live),port=c['port'],network=c['network'],
                 cpu=c['resources']['cpu'],memory=c['resources']['memory']) for c in items]
    if as_json:
        print(json.dumps(rows,indent=2))
        return
    print('NAME                            STATUS    PORT   NETWORK   CPU    MEMORY')
    for row in rows:
        print('{name:31} {status:9} {port:<6} {network:9} {cpu:6} {memory}'.format(**row))


def parser():
    p = argparse.ArgumentParser(prog='aicage')
    sub = p.add_subparsers(dest='op',required=True)
    create_parser = sub.add_parser('create')
    create_parser.add_argument('name')
    create_parser.add_argument('--network',choices=['direct','gateway'],default='direct')
    create_parser.add_argument('--port',type=int)
    create_parser.add_argument('--proxy-host',default='host.docker.internal')
    create_parser.add_argument('--proxy-port',type=int,default=10808)
    create_parser.add_argument('--cpu',default='2')
    create_parser.add_argument('--memory',default='4g')
    create_parser.add_argument('--shm-size',default='1g')
    create_parser.add_argument('--scale',default='2')
    create_parser.add_argument('--timezone',default='Asia/Shanghai')
    create_parser.add_argument('--language',default='en_US.UTF-8')
    create_parser.add_argument('--start',action='store_true')
    sub.add_parser('list').add_argument('--json',action='store_true')
    for cmd in [*ACTIONS,'restart','status','inspect']:
        sub.add_parser(cmd).add_argument('name')
    config = sub.add_parser('config')
    config.add_argument('operation',choices=['set'])
    config.add_argument('name')
    config.add_argument('field',choices=FIELDS)
    config.add_argument('value')
    return p


def execute(a):
    STORE.mkdir(parents=True,exist_ok=True)
    if a.op=='list':
        return display(records().values(),a.json)
    require(re.fullmatch('[a-z][a-z0-9-]{0,29}',a.name),'Invalid name')
    if a.op=='create':
        c = create(a)
        print('Registered',a.name,c['network'],c['port'],flush=True)
    c = records().get(a.name)
    require(c,'Unknown instance: '+a.name)
    if a.op=='inspect':
        print(json.dumps(c,indent=2))
        return
    if a.op=='status':
        return display([c],False)
    if a.op in ('logs','shell','open','doctor','network-check'):
        return task(c,ACTIONS[a.op])
    with lock(STORE/a.name/'operation.lock'):
        c = records()[a.name]
        if a.op=='config':
            require(status(c,services())=='stopped','Stop this instance before changing configuration')
            section,key = a.field.split('.')
            c[section][key] = a.value
            save(c)
            print(a.field,'=',a.value)
            return
        if a.op=='create':
            task(c,'init')
            if not a.start:
                return
        if a.op=='restart':
            task(c,'down')
        if a.op=='stop':
            return task(c,'down')
        if status(c,services())=='stopped':
            allocate(set(),c['port'])
        task(c,'up')
        print('http://127.0.0.1:%d/' % c['port'])


def main():
    os.umask(0o077)
    try:
        execute(parser().parse_args())
    except (ValueError,OSError,KeyError,sp.CalledProcessError) as exc:
        sys.exit(str(exc))
