#!/usr/bin/env python3
"""Offline, copy-on-restore lifecycle. No deletion of managed volumes."""
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess as sp
import sys
import network
import ts_gateway as ts
import registry as releases

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
os.umask(0o077)
VERSION = (ROOT / 'VERSION').read_text().strip()
COMPOSE = ['docker', 'compose', '-f', 'compose.yaml']
ROLES = ('home','identity')
PARTS = ('manifest.json','home.tar.gz','identity.tar.gz')


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def output(*args):
    return sp.check_output(args, text=True).strip()


def run(*args, **kwargs):
    sp.run(args, check=True, **kwargs)


def progress(step):
    if os.getenv('AC_CONSOLE_PROGRESS')=='1':
        print('aicage-stage:'+step,file=sys.stderr,flush=True)


def nonce():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + secrets.token_hex(4)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def volumes():
    return set(output('docker','volume','ls','-q').splitlines())


def offline(names):
    for name in names:
        require(not output('docker','ps','-q','--filter','volume='+name),
                name+' is active. Save your work and run make down first.')


def label(name, key):
    return output('docker','volume','inspect','--format',
                  '{{index .Labels "'+key+'"}}',name)


def owned(name, role):
    require(label(name,'io.aicage.project') == project and
            label(name,'io.aicage.role') == role, 'Unexpected volume owner: '+name)


def create(name, role):
    require(name not in volumes(),'Volume already exists: '+name)
    run('docker','volume','create','--label','io.aicage.project='+project,
        '--label','io.aicage.role='+role,name)
    owned(name,role)


def save(new):
    temp = directory / ('state-'+nonce())
    temp.write_text(json.dumps(new,indent=2)+'\n')
    temp.replace(pointer)
    state.update(new)
    os.environ.update(AC_HOME=state['home'],AC_IDENTITY=state['identity'],AC_IMAGE=state['image'])


def initialize():
    existing=volumes()
    for role in ROLES:
        name=state[role]
        if name not in existing:
            require(not pointer.exists(), 'Missing managed volume: '+name)
            create(name,role)
        owned(name,role)
    save(state)


def image_id(image):
    return output('docker','image','inspect','--format','{{.Id}}',image)


def select_image(replace_current=False):
    registry=Path(os.environ['AC_REGISTRY'])
    with (registry/'image.lock').open('a') as guard:
        try:
            fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            progress('image-lock')
            fcntl.flock(guard,fcntl.LOCK_EX)
        progress('image')
        expected=None if replace_current else os.getenv('AC_SEED_IMAGE')
        source=os.getenv('AC_IMAGE_SOURCE','local')
        template=os.getenv('AC_SOFTWARE','base')
        if expected:
            require(re.fullmatch('sha256:[0-9a-f]{64}',expected) and image_id(expected)==expected,
                    'Requested local image is missing')
        elif source in ('ghcr','native'):
            expected=releases.prepare(VERSION,template,source,progress)
        else:
            h=hashlib.sha256((VERSION+':'+template).encode())
            for path in sorted((ROOT/'desktop').rglob('*')):
                if not path.is_file() or '__pycache__' in path.parts:
                    continue
                h.update(json.dumps([str(path.relative_to(ROOT)),path.stat().st_mode,digest(path)]).encode())
            shared='aicage-desktop:'+VERSION+'-'+h.hexdigest()[:20]
            if replace_current or not output('docker','image','ls','-q',shared):
                progress('build')
                run('docker','compose','-f','compose.yaml','build','desktop',env=dict(os.environ,AC_IMAGE=shared))
            expected=image_id(shared)
        target=state['image']
        changes={}
        if replace_current:
            previous=os.environ.get('AC_PREVIOUS_ID')
            if previous:
                require(image_id(target)==previous and state.get('image_id',previous)==previous,
                        'Current image changed')
                if previous==expected:
                    return
                changes.update(previous_image=target,previous_id=previous)
            else:
                require(not state.get('pinned') and not output('docker','image','ls','-q',target),
                        'Current image changed')
            target=project+':'+source+'-'+nonce().lower()
        run('docker','tag',expected,target)
        save(dict(state,pinned=True,image=target,image_id=expected,**changes))


def archive(volume, path, extract=False):
    # Only a named volume is mounted. No host directory, Docker socket or network.
    mount='type=volume,src='+volume+',dst=/data,volume-nocopy'
    flags=['--numeric-owner','--xattrs','--acls','-C','/data']
    cmd=['docker','run','--rm','-i','--network','none','--read-only','--mount',
         mount+('' if extract else ',readonly'),'--entrypoint','tar',state['image'],*flags]
    if extract:
        with path.open('rb') as f:
            run(*cmd,'-xzpf','-',stdin=f)
    else:
        with path.open('xb') as f:
            run(*cmd,'-czpf','-','.',stdout=f)


def verify(path):
    require(path.is_dir() and not path.is_symlink(),'Invalid backup directory')
    for item in (*PARTS,'checksums.txt'):
        f=path/item
        require(f.is_file() and not f.is_symlink(),'Missing or invalid backup part: '+item)
    expected=''.join(digest(path/f)+'  '+f+'\n' for f in PARTS)
    require(expected==(path/'checksums.txt').read_text(),'Backup checksum mismatch')
    manifest=json.loads((path/'manifest.json').read_text())
    require(manifest['format']==1 and manifest['project']==project,'Wrong project or backup version')
    return manifest


def backup(names):
    require(set(names.values()) <= volumes(),'Missing volume; not creating an empty backup')
    offline(names.values())
    ident=nonce()
    path=backups/('.partial-'+ident)
    path.mkdir(parents=True,mode=0o700)
    manifest=dict(format=1,project=project,version=VERSION,created=ident,
                  volumes=names,archive_tool_image=image_id(state['image']))
    for role in ROLES:
        archive(names[role],path/(role+'.tar.gz'))
    if os.getenv('AC_AUTO_DAY') and os.getenv('AC_REGISTRY'):
        manifest['auto_day']=os.environ['AC_AUTO_DAY']
    (path/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (path/'checksums.txt').write_text(''.join(digest(path/f)+'  '+f+'\n' for f in PARTS))
    verify(path)
    path.rename(backups/ident)
    print('Backup:',backups/ident,flush=True)
    return backups/ident


def replace(path=None):
    if path:
        verify(path)
    new=state.copy()
    suffix=nonce()
    for role in (ROLES if path else ('home',)):
        name=project+'-'+role+'-'+suffix
        create(name,role)
        if path:
            archive(name,path/(role+'.tar.gz'),extract=True)
        new[role]=name
    if path:
        run('docker','run','--rm','--network','none','--read-only','--mount',
            'type=volume,src='+new['identity']+',dst=/id,readonly,volume-nocopy',
            '--entrypoint','grep',state['image'],'-qxE','[0-9a-f]{32}','/id/machine-id')
    new['previous_volumes']={key:state[key] for key in ROLES}
    save(new)
    print('Volume selection saved. Original volumes retained. Start with make up.')


def config():
    return json.loads(output(*COMPOSE,'config','--format','json'))


def mount_plan(env):
    keys = {name: 'AICAGE_'+name for name in ('SHARED','WORKSPACE','REFERENCE')}
    for key in env:
        match = re.fullmatch(r'AICAGE_MOUNT_([A-Z][A-Z0-9_]{0,39})_DIR',key)
        if match:
            name = match[1]
            require(name not in keys, 'Reserved mount: '+name)
            keys[name] = key[:-4]
    result = []
    for name,key in keys.items():
        value = env.get(key+'_DIR')
        if not value:
            continue
        mode = env.get(key+'_MODE','rw' if name=='SHARED' else 'ro')
        require(mode in ('rw','ro') and (name!='REFERENCE' or mode=='ro'), 'Invalid mode: '+key)
        path = Path(value)
        require(path.is_absolute() and path.is_dir() and not path.is_symlink(), 'Expected existing absolute directory: '+value)
        path = path.resolve(strict=True)
        if os.getenv('AC_REGISTRY'):
            registry=Path(os.environ['AC_REGISTRY']).resolve()
            require(path!=registry and path not in registry.parents and registry not in path.parents,
                    'Cannot share the instance registry')
        home = Path.home().resolve()
        require(path != home and path not in home.parents and path not in (ROOT,*ROOT.parents)
                and '$' not in str(path), 'Unsafe shared root: '+value)
        for item in result:
            other = Path(item['source'])
            require(path!=other and path not in other.parents and other not in path.parents,
                    'Overlapping directories: '+value)
        require(os.access(path,os.R_OK|os.X_OK|(os.W_OK if mode=='rw' else 0)), 'Access denied: '+value)
        result.append(dict(type='bind',source=str(path),target='/mnt/'+name.lower(),
                           read_only=mode=='ro',bind={'create_host_path':False}))
    return result


def configure_mounts(action):
    env = dict(line.split('=',1) for line in output(*COMPOSE,'config','--environment').splitlines()
               if line.startswith('AICAGE_') and '=' in line)
    mounts = mount_plan(env)
    if action=='shared':
        path = next((m['source'] for m in mounts if m['target']=='/mnt/shared'),None)
        require(path,'Set AICAGE_SHARED_DIR first')
        run('open',path)
        return
    if action in ('mounts','mounts-check'):
        if not mounts:
            print('No shared directories configured')
        for m in mounts:
            print(m['source'],'->',m['target'],'ro' if m['read_only'] else 'rw')
    if mounts:
        override = directory/'mounts.json'
        override.write_text(json.dumps({'services':{'desktop':{'volumes':mounts}}}))
        COMPOSE.extend(['-f',str(override)])
        actual = [m for m in config()['services']['desktop']['volumes'] if m['type']=='bind']
        def signature(m):
            return m['source'],m['target'],m.get('read_only',False)
        require(sorted(map(signature,actual))==sorted(map(signature,mounts)), 'Unexpected bind configuration')
    if action=='mounts-check':
        cid = output(*COMPOSE,'ps','-q','desktop')
        if not cid:
            print('Offline: host checks only')
            return
        actual = json.loads(output('docker','inspect','-f','{{json .Mounts}}',cid))
        live = {(m['Source'],m['Destination'],not m['RW']) for m in actual if m['Type']=='bind' and m['Destination'].startswith('/mnt/')}
        require(live=={(m['source'],m['target'],m['read_only']) for m in mounts},'Mounts changed; run make up')
        for m in mounts:
            run(*COMPOSE,'exec','-T','-u','abc','desktop','sh','-ec',
                'test -r "$1" && test -x "$1" || exit 1; if [ "$2" = rw ]; then test -w "$1"; fi',
                'check',m['target'],'ro' if m['read_only'] else 'rw')
        print('Live mounts verified')


def main(action):
    global project, directory, pointer, backups, state
    profile=os.getenv('PROFILE','')
    if profile:
        require(re.fullmatch('[a-z0-9_-]+',profile),'Invalid profile')
        path=ROOT/('.env.'+profile)
        require(path.is_file(),'Missing profile: '+str(path))
        os.environ['COMPOSE_ENV_FILES']=str(path)
        COMPOSE.extend(['--env-file',str(path)])
    project=config()['name']
    require(re.fullmatch('[a-z0-9][a-z0-9_-]{0,50}',project) and project!='aicage',
            'Reserved legacy or invalid project name. Use a distinct COMPOSE_PROJECT_NAME.')
    directory=ROOT/'.aicage'/project
    backups=ROOT/'backups'/project
    if os.getenv('AC_REGISTRY'):
        registry=Path(os.environ['AC_REGISTRY'])
        require(registry.is_absolute() and project==os.environ['COMPOSE_PROJECT_NAME'],
                'Unexpected instance registry or project')
        directory=registry/'runtime'/project
        backups=registry/'backups'/project
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    pointer=directory/'state.json'
    lock=(directory/'lock').open('w')
    if action not in ('logs','shell','status','version','check','backup-list'):
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    state=json.loads(pointer.read_text()) if pointer.exists() else {
        'home':project+'-home','identity':project+'-identity','image':project+':'+VERSION}
    for role in ROLES:
        require(state[role].startswith(project+'-'+role),'Invalid state file')
    os.environ.update(AC_HOME=state['home'],AC_IDENTITY=state['identity'],
                      COMPOSE_PROJECT_NAME=project,AC_IMAGE=state['image'],APP_VERSION=VERSION,
                      COMPOSE_FILE=str(ROOT/'compose.yaml'))
    cfg=config()
    service=cfg['services']['desktop']
    require(state['image'].startswith(project+':'), 'Image must belong to the selected project')
    require(service['image']==state['image'] and cfg['name']==project,'Unexpected Compose configuration')
    for role,alias in [('home','desktop-data'),('identity','desktop-identity')]:
        require(cfg['volumes'][alias]['external'] and cfg['volumes'][alias]['name']==state[role], 'Volume mismatch')
    names={key:state[key] for key in ROLES}
    if action in ('mounts','mounts-check','shared','up'):
        configure_mounts(action)
        if action!='up':
            return
    env=dict(line.split('=',1) for line in output(*COMPOSE,'config','--environment').splitlines()
             if '=' in line)
    mode=env.get('NETWORK_MODE','direct')
    use_ts=os.getenv('AC_UPSTREAM')=='tailscale'
    if use_ts:
        require(mode=='gateway' and os.getenv('AC_REGISTRY'),'Tailscale requires a registered gateway')
        env.update(AC_UPSTREAM='tailscale', AC_REGISTRY=os.environ['AC_REGISTRY'],
                   AC_EXIT_NODE=os.environ.get('AC_EXIT_NODE',''))
        if action=='up':
            ts.address(env['AC_EXIT_NODE'])
    if os.getenv('AC_PROXY_FILE') and mode=='gateway':
        credentials=json.loads(Path(os.environ['AC_PROXY_FILE']).read_text())
        env.update(PROXY_USERNAME=credentials.get('username',''),
                   PROXY_PASSWORD=credentials.get('password',''))
    if profile:
        require('NETWORK_MODE' in env and 'DESKTOP_PORT' in env and project!='aicage-v07',
                'Set a unique COMPOSE_PROJECT_NAME, NETWORK_MODE and DESKTOP_PORT')
    if state.get('network_mode',mode)!=mode:
        match=re.fullmatch(r'ac8-([a-z][a-z0-9-]{0,29})-[a-f0-9]{12}',project)
        require(os.getenv('AC_REGISTRY') and match and mode in ('direct','gateway'),
                'Use a separate project for each mode')
        record=json.loads((registry/'instances'/match.group(1)/'instance.json').read_text())
        require(record['project']==project and record['network']==mode and not record.get('removed'),
                'Network mode differs from registered instance')
        require(not output('docker','ps','-aq','--filter','label=com.docker.compose.project='+project).strip(),
                'Remove old containers before switching network mode')
    if action=='up':
        progress('network')
        state['network_mode']=mode
    owner='desktop'
    if mode!='direct' or env.get('EXPOSE_PORTS'):
        plan=config()
        owner=network.configure(plan,env,directory)
        rendered=directory/'runtime.json'
        tmp=directory/('runtime-'+nonce())
        tmp.write_text(json.dumps(plan).replace('$','$$'))
        tmp.replace(rendered)
        COMPOSE[:]=['docker','compose','--project-directory',str(ROOT),'-f',str(rendered)]
        os.environ['COMPOSE_FILE']=str(rendered)
        os.environ['AC_PORT_SERVICE']=owner
        require(config()['name']==project,'Invalid network plan')
    if action in ('network','ports','network-check','dns-check','proxy-check'):
        print(project,mode,owner,flush=True)
        if action=='network':
            for item in config()['services'][owner]['ports']:
                print('127.0.0.1:'+item['published'],'->',item['target'])
        elif action=='ports':
            run(*COMPOSE,'ps',owner)
        elif action=='dns-check':
            run(*COMPOSE,'exec','-T','desktop','getent','ahostsv4','example.com')
        else:
            if action=='proxy-check':
                require(owner=='net','No gateway in direct mode')
            if owner=='net':
                run(*COMPOSE,'exec','-T','net','nft','list','chain','inet','cage','lockdown')
                run(*COMPOSE,'exec','-T','net','ip','route','show','table','107')
            run(*COMPOSE,'exec','-T','-u','abc','desktop','curl','--noproxy','*','-fsS',
                '--max-time','10','-o','/dev/null','-w','HTTPS %{http_code}\\n','https://example.com/')
        return
    if action=='version':
        print('AICage',VERSION,project,state)
        print('Image:',image_id(state['image']))
        run('docker','run','--rm','--network','none','--entrypoint','dpkg-query',
            state['image'],'-W','code','google-chrome-stable','xfce4-panel')
    elif action=='backup-list':
        for path in sorted(backups.glob('2*')):
            print(path.name)
    elif action=='build':
        require(not state.get('pinned'),'Use make update instead of rebuilding a pinned rollback tag')
        run(*COMPOSE,'build','desktop')
    elif action=='prepare-image':
        require(os.getenv('AC_REGISTRY') and os.getenv('CONFIRM')==project,'Confirm registered project')
        require(not output('docker','ps','-aq','--filter','label=com.docker.compose.project='+project),
                'Stop before changing images')
        initialize()
        select_image(replace_current=True)
    elif action=='init':
        initialize()
        if os.getenv('AC_SEED_IMAGE') and not state.get('pinned'):
            select_image()
    elif action=='up':
        if use_ts:
            progress('tailscale')
            ts.ensure_volume(project)
            try:
                run(*COMPOSE,'up','-d','--no-build','tailscale')
                ts.wait_ready(project,env['AC_EXIT_NODE'])
            except (ValueError, RuntimeError, sp.CalledProcessError):
                run(*COMPOSE,'down')
                raise
        # Do not silently replace the installed image when only .env has changed.
        progress('image')
        if os.getenv('AC_REGISTRY') and not state.get('pinned') and not output('docker','image','ls','-q',state['image']):
            select_image()
        if not output('docker','image','ls','-q',state['image']):
            require(not state.get('pinned'), 'Pinned image missing; restore the saved image before starting')
            progress('build')
            run(*COMPOSE,'build','desktop')
        if state.get('pinned'):
            require(image_id(state['image'])==state['image_id'],'Pinned image tag changed')
        progress('volumes')
        initialize()
        if use_ts:
            progress('tailscale')
            if not ts.read_status(ts.container(project),env['AC_EXIT_NODE'])['ready']:
                run(*COMPOSE,'down')
                raise ValueError('Tailscale exit node unavailable before desktop startup')
        progress('compose')
        if os.getenv('AC_CONSOLE_PROGRESS')=='1':
            os.environ['COMPOSE_PROGRESS']='json'
        run(*COMPOSE,'up','-d','--no-build','desktop')
    elif action in ('down','restart','logs','status','shell'):
        args={'down':['down'],'restart':['restart','desktop'],'logs':['logs','-f','desktop'],
              'status':['ps'],'shell':['exec','-u','abc','desktop','bash']}
        run(*COMPOSE,*args[action])
    elif action=='open':
        run('open','http://'+output(*COMPOSE,'port',owner,'3000')+'/')
    elif action=='check':
        run('sh','scripts/check-desktop.sh')
    elif action in ('files-in','files-out'):
        run(sys.executable,'desktop/runtime/fileboard.py',action.split('-')[1])
    else:
        require(action in ('restore','backup','reset','migrate','rollback','update'),'Unknown task')
        require(not output(*COMPOSE,'ps','-aq'),'Run make down before offline operations')
        if action!='backup':
            require(os.getenv('CONFIRM')==project,'Explicit confirmation required: CONFIRM='+project)
        if action=='migrate':
            source=os.getenv('FROM','aicage')
            require(re.fullmatch('[a-z0-9][a-z0-9_-]{0,50}',source) and source!=project,'Invalid source')
            require(not pointer.exists() and not set(names.values()) & volumes(),'Destination already initialized')
            legacy={'home':source+'_desktop-data','identity':source+'_desktop-identity'}
            if os.getenv('AC_FROM_STATE'):
                old=json.loads(Path(os.environ['AC_FROM_STATE']).read_text())
                legacy={role:old[role] for role in ROLES}
                for role,name in legacy.items():
                    require(name.startswith(source+'-'+role) and label(name,'io.aicage.project')==source
                            and label(name,'io.aicage.role')==role,'Unexpected managed source')
            else:
                for name in legacy.values():
                    require(label(name,'com.docker.compose.project')==source,'Not a legacy Compose volume')
            offline(legacy.values())
            if os.getenv('AC_REGISTRY'):
                select_image()
            replace(backup(legacy))
            return
        if action=='restore':
            which=os.getenv('BACKUP','')
            require(re.fullmatch('[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}',which),'Supply BACKUP=<backup-id>')
            for role,name in names.items():
                owned(name,role)
            offline(names.values())
            replace(backups/which)
            return
        for role,name in names.items():
            owned(name,role)
        offline(names.values())
        if action=='backup':
            backup(names)
        elif action=='reset':
            backup(names)
            replace()
        else:
            previous=project+':saved-'+nonce().lower()
            current=image_id(state['image'])
            run('docker','tag',current,previous)
            if action=='update':
                candidate=project+':build-'+nonce().lower()
                flags=[] if os.getenv('UPDATE_MODE')=='cached' else ['--pull','--no-cache']
                run('docker','compose','-f','compose.yaml','build',*flags,'desktop',env=dict(os.environ,AC_IMAGE=candidate))
            else:
                candidate=state.get('previous_image')
                require(candidate and image_id(candidate)==state['previous_id'],'No verified rollback image')
            run('docker','run','--rm','--network','none','--entrypoint','test',candidate,
                '-s','/usr/local/share/aicage/packages.tsv')
            save(dict(state,image=candidate,previous_image=previous,previous_id=current,image_id=image_id(candidate),pinned=True))
            print('Selected',candidate,'for next make up; data volumes unchanged')


if __name__=='__main__':
    try:
        main(sys.argv[1])
    except (sp.CalledProcessError,OSError,ValueError,KeyError,RuntimeError) as error:
        sys.exit(str(error))
