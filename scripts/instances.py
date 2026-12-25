"""Local instance registry and CLI for AICage."""
import argparse
from scripts import credentials, projects, ts_gateway as ts
from contextlib import contextmanager
import fcntl
import getpass
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess as sp
import sys
import time
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.getenv('AICAGE_HOME', '~/.aicage')).expanduser().resolve()
STORE = HOME / 'instances'
GRAPHICS_DEFAULTS = dict(graphics='auto', threads='1', fps='30')
FIELDS = {'resources.cpu':'CPU_LIMIT', 'resources.memory':'MEM_LIMIT',
          'desktop.graphics':'GRAPHICS_MODE', 'desktop.threads':'SOFTWARE_RENDER_THREADS',
          'desktop.fps':'DESKTOP_FPS',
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


def validate_graphics(d):
    require(d['graphics'] in ('auto','software','hardware','default'), 'Invalid graphics mode')
    for key,low,high in [('threads',1,16),('fps',8,120)]:
        value=d[key]
        require(isinstance(value,str) and re.fullmatch('[1-9][0-9]{0,2}',value)
                and low <= int(value) <= high, f'Invalid {key} ({low}-{high})')


def validate(c):
    require(re.fullmatch('[a-z][a-z0-9-]{0,29}', c['name']), 'Invalid name')
    require(re.fullmatch('ac8-'+c['name']+'-[0-9a-f]{12}',c['project']), 'Invalid project')
    require(c['network'] in ('direct','gateway'), 'Invalid mode')
    ts.validate(c)
    require(c.get('image_source','local') in ('local','native','ghcr'), 'Invalid image source')
    require(1024 <= c['port'] <= 65535 and 1 <= c['proxy_port'] <= 65535, 'Invalid port')
    if c['proxy_host'] != 'host.docker.internal':
        ipaddress.IPv4Address(c['proxy_host'])
    r,d = c['resources'],c['desktop']
    for key,value in GRAPHICS_DEFAULTS.items():
        d.setdefault(key,value)
    validate_graphics(d)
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


def wait_port(port):
    for attempt in range(21):
        try:
            return allocate(set(),port)
        except ValueError:
            if attempt==20:
                raise
            time.sleep(0.25)


def allocate(used, requested=None):
    for port in ([requested] if requested is not None else range(3001, 65536)):
        require(1024 <= port <= 65535,'Invalid desktop port')
        if port in used:
            continue
        with socket.socket() as sock:
            try:
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                sock.bind(('127.0.0.1',port))
                sock.listen(1)
            except OSError:
                continue
        return port
    raise ValueError('Port reserved or unavailable: '+str(requested))


def create(a, seed=None):
    with lock(HOME/'registry.lock'):
        all_cfg = records()
        require(a.name not in all_cfg,'Instance already exists: '+a.name)
        c = dict(name=a.name,project='ac8-'+a.name+'-'+secrets.token_hex(6),
                 port=allocate({v['port'] for v in all_cfg.values()},a.port),
                 network=a.network,proxy_host=a.proxy_host,proxy_port=a.proxy_port,
                 resources=dict(cpu=a.cpu or '2',memory=a.memory or '4g',shm_size=a.shm_size or '1g'),
                 desktop=dict(timezone=a.timezone or 'Asia/Shanghai',language=a.language or 'en_US.UTF-8',scale=a.scale or '2'))
        for key,value in GRAPHICS_DEFAULTS.items():
            c['desktop'][key]=getattr(a,key,None) or value
        if getattr(a,'software',None):
            c['software']=a.software
        if getattr(a,'image_source',None):
            c['image_source']=a.image_source
        if seed:
            if 'software' in seed:
                c['software']=seed['software']
            c['seed_image']=seed['image']
            c['network']=a.network or seed['network']
            if c['network']=='gateway' and a.upstream!='tailscale':
                require(a.proxy or a.proxy_port is not None,'Specify a destination --proxy or --proxy-port')
            for field in FIELDS:
                group,key=field.split('.')
                if getattr(a,key,None) is None and key in seed[group]:
                    c[group][key]=seed[group][key]
            if getattr(a,'mode',None)=='full':
                c['copy_pending']=True
        c['network']=c['network'] or 'direct'
        if a.upstream=='tailscale':
            require(not a.proxy and a.proxy_port is None and a.proxy_host=='host.docker.internal',
                    'Do not combine Tailscale with a SOCKS5 proxy')
            c.update(upstream='tailscale',exit_node=a.exit_node)
        else:
            require(a.exit_node is None,'Specify --upstream tailscale')
        c['proxy_port']=10808 if c['proxy_port'] is None else c['proxy_port']
        if a.op=='migrate':
            c['copy_pending']=True
        else:
            c['has_started']=False
        if a.proxy:
            attach(c,a.proxy)
        if a.op=='create' and getattr(a,'initial_plan',None):
            from scripts.defaults import validate as validate_defaults, FACTORY
            plan=json.loads(a.initial_plan)
            require(isinstance(plan,dict) and set(plan)=={'enabled','at','keep'},'Invalid initial plan')
            validate_defaults(FACTORY | plan)
            c['schedule']=plan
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
        env[key] = c[section][sub] if sub in c[section] else GRAPHICS_DEFAULTS[sub]
    env['AC_SOFTWARE']=c.get('software','base')
    env['AC_IMAGE_SOURCE']=c.get('image_source','local')
    if ts.enabled(c):
        ts.validate(c)
        env.update(AC_UPSTREAM='tailscale',AC_EXIT_NODE=c.get('exit_node') or '')
    if c.get('seed_image'):
        env['AC_SEED_IMAGE']=c['seed_image']
    if c.get('proxy'):
        profile = read_proxy(c['proxy'])
        require(c['network']=='gateway','Named proxies require gateway mode')
        env.update(PROXY_HOST=profile['host'],PROXY_PORT=str(profile['port']),
                   AC_PROXY_FILE=str(proxy_path(c['proxy'])))
    for name,item in c.get('mounts',{}).items():
        key=mount_key(name)
        env[key+'_DIR']=item['path']
        env[key+'_MODE']=item['mode']
    return env


def proxy_path(name):
    require(re.fullmatch('[a-z][a-z0-9-]{0,39}',name),'Invalid proxy name')
    return HOME/'proxies'/(name+'.json')


def read_proxy(name):
    path=proxy_path(name)
    require(path.is_file() and not path.is_symlink(),'Unknown proxy: '+name)
    return json.loads(path.read_text())


def attach(c,name):
    require(c['network']=='gateway','Use --network gateway for a named proxy')
    profile=read_proxy(name)
    c.pop('upstream',None)
    c.pop('exit_node',None)
    c.update(proxy=name,proxy_host=profile['host'],proxy_port=profile['port'])


def proxy_command(a):
    with lock(HOME/'registry.lock'):
        if a.operation=='list':
            for path in sorted((HOME/'proxies').glob('*.json')):
                data=read_proxy(path.stem)
                print(path.stem,data['host'],data['port'],'auth' if data.get('username') else '-')
            return
        path=proxy_path(a.name)
        if a.operation=='remove':
            require(not any(c.get('proxy')==a.name for c in records().values()),'Proxy in use')
            path.unlink()
            return
        require(not path.exists(),'Proxy already exists')
        if a.host!='host.docker.internal':
            ipaddress.IPv4Address(a.host)
        require(1<=a.port<=65535,'Invalid proxy port')
        data=dict(host=a.host,port=a.port)
        if a.username:
            password=getpass.getpass('SOCKS5 password: ')
            require(password and '@UPSTREAM@' not in a.username+password,'Invalid credentials')
            data.update(username=a.username,password=password)
        path.parent.mkdir(mode=0o700,exist_ok=True)
        with path.open('x') as handle:
            os.fchmod(handle.fileno(),0o600)
            json.dump(data,handle)


def mount_key(name):
    require(re.fullmatch('[a-z][a-z0-9_]{0,39}',name),'Invalid mount name')
    prefix='AICAGE_' if name in ('shared','workspace','reference') else 'AICAGE_MOUNT_'
    return prefix+name.upper()


def edit_mount(c,a):
    mounts=c.setdefault('mounts',{})
    mount_key(a.alias)
    if a.operation=='remove':
        require(a.alias in mounts,'Unknown mount')
        del mounts[a.alias]
    else:
        require(a.alias not in mounts,'Mount already exists')
        path=Path(a.path).expanduser()
        require(not path.is_symlink() and path.is_dir(),'Expected a directory, not a symlink')
        path=path.resolve()
        require(not any(ch in str(path) for ch in '\r\n$'),'Unsupported mount path')
        registry=HOME.resolve()
        require(path!=registry and path not in registry.parents and registry not in path.parents,
                'Cannot share the instance registry')
        mounts[a.alias]=dict(path=str(path),mode='rw' if a.rw else 'ro')
        task(c,'mounts')
    save(c)


def task(c, action, **options):
    if ts.enabled(c) and action in ('up','down'):
        if action=='up':
            require(c.get('exit_node'),'Tailscale exit node required. Run aicage tailscale login and select.')
        ts.close_login(c['project'])
    if action=='up' and 'has_started' not in c:
        c['has_started']=has_started(c)
        save(c)
    if action=='up' and os.getenv('AC_CONSOLE_PROGRESS')=='1':
        options['AC_CONSOLE_PROGRESS']='1'
    sp.run([sys.executable,str(ROOT/'scripts/manage.py'),action],
           env=dict(environment(c),**options),cwd=ROOT,check=True)
    if action=='up' and not c['has_started']:
        c['has_started']=True
        save(c)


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
    if c.get('removed'):
        return 'removed'
    states = live.get(c['project'],{})
    if not states:
        return 'stopped'
    required = ['desktop','net'] if c['network']=='gateway' else ['desktop']
    if ts.enabled(c):
        required.append('tailscale')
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


def stats(name,as_json):
    projects={c['project']:c['name'] for c in records().values() if not name or c['name']==name}
    require(not name or projects,'Unknown instance')
    fmt='{{.ID}} {{.Label "com.docker.compose.project"}} {{.Label "com.docker.compose.service"}}'
    containers={}
    for line in sp.check_output(['docker','ps','--format',fmt],text=True).splitlines():
        parts=line.split()
        if len(parts)==3 and parts[1] in projects:
            containers[parts[0]]=(projects[parts[1]],parts[2])
    rows=[]
    if containers:
        output=sp.check_output(['docker','stats','--no-stream','--format','{{json .}}',*containers],text=True)
        gateways={instance for instance,service in containers.values() if service=='net'}
        for line in output.splitlines():
            item=json.loads(line)
            instance,service=containers[item['ID'][:12]]
            rows.append(dict(name=instance,service=service,cpu=item['CPUPerc'],
                             memory=item['MemUsage'],block_io=item['BlockIO'],
                             network_io='-' if instance in gateways and service=='desktop' else item['NetIO']))
    if as_json:
        print(json.dumps(rows,indent=2))
        return
    print('INSTANCE / SERVICE     CPU     MEMORY     NET I/O     BLOCK I/O')
    for row in rows:
        print('{name}/{service}  {cpu}  {memory}  {network_io}  {block_io}'.format(**row))


def runtime(c):
    path=HOME/'runtime'/c['project']/'state.json'
    require(path.is_file(),'No runtime state; start the source first')
    return json.loads(path.read_text())


def has_started(c):
    if 'has_started' in c:
        return c['has_started']
    # Older registrations only have runtime metadata. Init alone creates volumes.
    path=HOME/'runtime'/c['project']/'state.json'
    if not path.is_file():
        return False
    state=json.loads(path.read_text())
    return 'network_mode' in state or 'previous_volumes' in state


def snapshot(c):
    state=runtime(c)
    image=sp.check_output(['docker','image','inspect','--format','{{.Id}}',state['image']],text=True).strip()
    require(image==state.get('image_id',image),'Source image changed')
    data=dict(image=image,network=c['network'],resources={},desktop={})
    if 'software' in c:
        data['software']=c['software']
    for field in FIELDS:
        group,key=field.split('.')
        data[group][key]=c[group][key]
    return data


def template_path(name):
    require(re.fullmatch('[a-z][a-z0-9-]{0,39}',name),'Invalid template name')
    return HOME/'templates'/(name+'.json')


def template(a):
    if a.operation=='list':
        print('base\ndeveloper\nai\nfull')
        for path in sorted((HOME/'templates').glob('*.json')):
            print(path.stem)
        return
    path=template_path(a.template)
    if a.operation=='inspect':
        print(path.read_text())
        return
    source=records()[a.source]
    with lock(STORE/a.source/'operation.lock'):
        data=snapshot(records()[a.source])
        path.parent.mkdir(exist_ok=True)
        with path.open('x') as f:
            json.dump(data,f,indent=2)


def copy_home(src,dst):
    names=[]
    for c in (src,dst):
        volume=runtime(c)['home']
        labels=json.loads(sp.check_output(['docker','volume','inspect','--format','{{json .Labels}}',volume]))
        require(labels.get('io.aicage.project')==c['project'] and labels.get('io.aicage.role')=='home',
                'Unexpected home volume')
        require(not sp.check_output(['docker','ps','-q','--filter','volume='+volume]).strip(),'Active volume')
        names.append(volume)
    sp.run(['docker','run','--rm','--network','none','--read-only',
            '--mount','type=volume,src='+names[0]+',dst=/src,readonly,volume-nocopy',
            '--mount','type=volume,src='+names[1]+',dst=/dst,volume-nocopy',
            '--entrypoint','sh',dst['seed_image'],'-ec',
            'test -z "$(ls -A /dst)" && cp -a /src/. /dst/'],check=True)
    del dst['copy_pending']
    save(dst)


def clone(a, expected_project=None):
    require(a.source in records(),'Unknown source')
    require(a.mode!='full' or a.include_private,'Full copy includes credentials; confirm with --include-private')
    with lock(STORE/a.source/'operation.lock'):
        src=records()[a.source]
        if expected_project is not None:
            require(src['project']==expected_project and not src.get('removed') and
                    not src.get('copy_pending') and src['network']==a.network,
                    'Source has changed')
        if a.mode=='full':
            require(status(src,services())=='stopped','Stop source before full clone')
        dst=create(a,snapshot(src))
        with lock(STORE/a.name/'operation.lock'):
            task(dst,'init')
            if a.mode=='full':
                copy_home(src,dst)
            if a.start:
                task(dst,'up')
        print('Cloned',a.name,dst['port'])


def purge(c):
    require(not c.get('secret_names'),'Recover and remove registered secrets before purge')
    project=c['project']
    require(c.get('removed'),'Run remove first')
    require(not services().get(project),'Containers still exist')
    volumes=sp.check_output(['docker','volume','ls','-q','--filter',
                             'label=io.aicage.project='+project],text=True).splitlines()
    for volume in volumes:
        role=sp.check_output(['docker','volume','inspect','--format',
                              '{{index .Labels "io.aicage.role"}}',volume],text=True).strip()
        require((role=='tailscale' and volume==ts.volume(project)) or (role in ('home','identity') and re.fullmatch(
            re.escape(project+'-'+role)+r'(?:-\d{8}T\d{6}Z-[a-f0-9]{8})?',volume)),'Unexpected volume')
        require(not sp.check_output(['docker','ps','-aq','--filter','volume='+volume]).strip(),
                'Volume still in use: '+volume)
    if volumes:
        sp.run(['docker','volume','rm',*volumes],check=True)
    with lock(HOME/'registry.lock'):
        (STORE/c['name']/'instance.json').unlink()
    print('Backups retained:',HOME/'backups'/project)


def diagnose(c):
    state=runtime(c)
    for role in ('home','identity'):
        labels=json.loads(sp.check_output(['docker','volume','inspect','--format','{{json .Labels}}',state[role]]))
        require(labels.get('io.aicage.project')==c['project'] and labels.get('io.aicage.role')==role,
                'Invalid volume: '+role)
    if state.get('pinned'):
        snapshot(c)
    print('Volume ownership OK',flush=True)
    task(c,'mounts-check')
    current=status(c,services())
    require(current!='partial','Incomplete service group')
    if current=='running':
        task(c,'check')
        if c['network']=='gateway':
            task(c,'network-check')
    else:
        print('Stopped: runtime checks skipped')


def parser():
    p = argparse.ArgumentParser(prog='aicage')
    sub = p.add_subparsers(dest='op',required=True)
    credentials.register(sub)
    web=sub.add_parser('console')
    web.add_argument('--port',type=int,default=16000)
    projects.register(sub)
    create_parser = sub.add_parser('create')
    create_parser.add_argument('name')
    create_parser.add_argument('--network',choices=['direct','gateway'])
    create_parser.add_argument('--port',type=int)
    create_parser.add_argument('--image-source',choices=['local','native','ghcr'])
    create_parser.add_argument('--proxy-host',default='host.docker.internal')
    create_parser.add_argument('--proxy-port',type=int)
    create_parser.add_argument('--proxy')
    create_parser.add_argument('--upstream',choices=['socks5','tailscale'],default='socks5')
    create_parser.add_argument('--exit-node',type=ts.address)
    tail=sub.add_parser('tailscale').add_subparsers(dest='operation',required=True)
    for op in ('login','status','select','cancel','probe'):
        cmd=tail.add_parser(op)
        cmd.add_argument('name')
        if op=='select':
            cmd.add_argument('address',type=ts.address)
        if op=='probe':
            cmd.add_argument('--public-ip',action='store_true')
    monitor=sub.add_parser('stats')
    monitor.add_argument('name',nargs='?')
    monitor.add_argument('--json',action='store_true')
    proxy=sub.add_parser('proxy').add_subparsers(dest='operation',required=True)
    proxy.add_parser('list')
    proxy.add_parser('remove').add_argument('name')
    add=proxy.add_parser('add')
    add.add_argument('name')
    add.add_argument('--host',default='host.docker.internal')
    add.add_argument('--port',type=int,required=True)
    add.add_argument('--username')
    bind=proxy.add_parser('use')
    bind.add_argument('name')
    bind.add_argument('proxy')
    mount=sub.add_parser('mount').add_subparsers(dest='operation',required=True)
    for operation in ('list','check','add','remove'):
        cmd=mount.add_parser(operation)
        cmd.add_argument('name')
        if operation in ('add','remove'):
            cmd.add_argument('alias')
        if operation=='add':
            cmd.add_argument('path')
            cmd.add_argument('--rw',action='store_true')
    create_parser.add_argument('--cpu')
    create_parser.add_argument('--memory')
    create_parser.add_argument('--shm-size')
    create_parser.add_argument('--scale')
    create_parser.add_argument('--graphics',choices=['auto','software','hardware','default'])
    create_parser.add_argument('--threads')
    create_parser.add_argument('--fps')
    create_parser.add_argument('--timezone')
    create_parser.add_argument('--language')
    create_parser.add_argument('--start',action='store_true')
    sub.add_parser('list').add_argument('--json',action='store_true')
    for cmd in [*ACTIONS,'restart','status','inspect']:
        sub.add_parser(cmd).add_argument('name')
    config = sub.add_parser('config')
    config.add_argument('operation',choices=['set'])
    config.add_argument('name')
    config.add_argument('field',choices=FIELDS)
    config.add_argument('value')
    migrate=sub.add_parser('migrate',parents=[create_parser],add_help=False)
    migrate.add_argument('--from-project',required=True)
    migrate.add_argument('--from-state')
    migrate.add_argument('--confirm',required=True)
    for op in ('backup','backup-list','restore','reset','remove','recover','purge'):
        item=sub.add_parser(op)
        item.add_argument('name')
        if op=='restore':
            item.add_argument('--backup',required=True)
        if op in ('restore','reset','purge'):
            item.add_argument('--confirm',required=True)
    clone_parser=sub.add_parser('clone',parents=[create_parser],add_help=False)
    clone_parser.add_argument('destination')
    clone_parser.add_argument('--mode',choices=['environment','full'],default='environment')
    clone_parser.add_argument('--include-private',action='store_true')
    create_parser.add_argument('--template')
    create_parser.add_argument('--initial-plan',help=argparse.SUPPRESS)
    tpl=sub.add_parser('template').add_subparsers(dest='operation',required=True)
    tpl.add_parser('list')
    tpl.add_parser('inspect').add_argument('template')
    new=tpl.add_parser('create')
    new.add_argument('source')
    new.add_argument('template')
    return p


def execute(a):
    STORE.mkdir(parents=True,exist_ok=True)
    if a.op=='console':
        from scripts.console import serve
        return serve(a.port)
    if a.op=='template':
        return template(a)
    if a.op=='project' and a.operation=='templates':
        print('\n'.join(projects.TEMPLATES))
        return
    if a.op=='clone':
        a.source,a.name=a.name,a.destination
        return clone(a)
    if a.op=='stats':
        return stats(a.name,a.json)
    if a.op=='proxy' and a.operation!='use':
        return proxy_command(a)
    if a.op=='list':
        return display(records().values(),a.json)
    require(re.fullmatch('[a-z][a-z0-9-]{0,29}',a.name),'Invalid name')
    if a.op=='migrate':
        require(a.confirm==a.from_project and re.fullmatch('[a-z0-9][a-z0-9_-]{0,50}',a.from_project),
                'Confirm source project name')
        require(a.network,'Choose destination --network explicitly')
        require(not a.start,'Start separately after migration')
        options={'FROM':a.from_project}
        if a.from_state:
            options['AC_FROM_STATE']=str(Path(a.from_state).resolve(strict=True))
        c=create(a)
        with lock(STORE/a.name/'operation.lock'):
            task(c,'migrate',CONFIRM=c['project'],**options)
            del c['copy_pending']
            save(c)
        return
    if a.op=='create':
        if a.template in ('base','developer','ai','full') and not template_path(a.template).exists():
            a.software,a.template=a.template,None
        c = create(a,json.loads(template_path(a.template).read_text()) if a.template else None)
        print('Registered',a.name,c['network'],c['port'],flush=True)
    c = records().get(a.name)
    require(c,'Unknown instance: '+a.name)
    if a.op=='inspect':
        print(json.dumps(c,indent=2))
        return
    if a.op=='status':
        return display([c],False)
    if a.op in ('logs','shell','open','network-check'):
        return task(c,ACTIONS[a.op])
    with lock(STORE/a.name/'operation.lock'):
        c = records()[a.name]
        if a.op=='backup-list':
            return task(c,'backup-list')
        if a.op=='purge':
            require(a.confirm==a.name,'Confirm instance name')
            return purge(c)
        if a.op=='remove':
            require(not services().get(c['project']),'Stop this instance first')
            if ts.enabled(c):
                ts.close_login(c['project'])
            c['removed']=True
            return save(c)
        if a.op=='recover':
            require(c.get('removed'),'Instance is not removed')
            del c['removed']
            return save(c)
        require(not c.get('removed'),'Run recover first')
        require(not c.get('copy_pending'),'Incomplete copy: startup blocked')
        if a.op=='tailscale':
            if a.operation=='select':
                require(status(c,services())=='stopped','Stop this instance first')
                with lock(HOME/'registry.lock'):
                    c.pop('proxy',None)
                    c.update(network='gateway',upstream='tailscale',exit_node=a.address)
                    save(c)
                return
            require(ts.enabled(c),'Use --network gateway --upstream tailscale or tailscale select')
            if a.operation=='cancel':
                return ts.close_login(c['project'])
            if a.operation=='probe':
                from scripts.console_network import probe
                require(status(c,services())=='running','Start the desktop before probing')
                print(json.dumps(probe(c,a.public_ip),indent=2))
                return
            if a.operation=='login':
                require(status(c,services())=='stopped','Stop this instance before login')
                print(json.dumps(ts.login(c),indent=2))
            else:
                print(json.dumps(ts.status(c),indent=2))
            return
        if a.op=='secret':
            return credentials.handle(c,a,save)
        if a.op=='project':
            return projects.handle(c,a)
        if a.op=='doctor':
            return diagnose(c)
        if a.op in ('restore','reset','backup'):
            require(status(c,services())=='stopped','Stop this instance first')
            if a.op!='backup':
                require(a.confirm==a.name,'Confirm instance name')
            return task(c,a.op,CONFIRM=c['project'],BACKUP=getattr(a,'backup',''))
        if a.op=='mount' and a.operation=='list':
            print(json.dumps(c.get('mounts',{}),indent=2))
            return
        if a.op=='mount' and a.operation=='check':
            return task(c,'mounts-check')
        if a.op in ('mount','proxy'):
            require(status(c,services())=='stopped','Stop this instance before changing configuration')
            if a.op=='mount':
                return edit_mount(c,a)
            with lock(HOME/'registry.lock'):
                if ts.enabled(c):
                    ts.close_login(c['project'])
                attach(c,a.proxy)
                return save(c)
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
        if ts.enabled(c):
            require(status(c,services())=='stopped','Stop this Tailscale instance before starting again')
        if status(c,services())=='stopped':
            wait_port(c['port'])
        task(c,'up')
        print('http://127.0.0.1:%d/' % c['port'])


def main():
    os.umask(0o077)
    try:
        execute(parser().parse_args())
    except (ValueError,OSError,KeyError,RuntimeError,sp.CalledProcessError) as exc:
        sys.exit(str(exc))
