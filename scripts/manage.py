#!/usr/bin/env python3
"""V0.5 offline, copy-on-restore lifecycle. No deletion of managed volumes."""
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


def main(action):
    global project, directory, pointer, backups, state
    project=config()['name']
    require(re.fullmatch('[a-z0-9][a-z0-9_-]{0,50}',project) and project!='aicage',
            'Reserved legacy or invalid project name. Use a distinct COMPOSE_PROJECT_NAME.')
    directory=ROOT/'.aicage'/project
    backups=ROOT/'backups'/project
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
    elif action=='up':
        # Do not silently replace the installed image when only .env has changed.
        if not output('docker','image','ls','-q',state['image']):
            require(not state.get('pinned'), 'Pinned image missing; restore the saved image before starting')
            run(*COMPOSE,'build','desktop')
        if state.get('pinned'):
            require(image_id(state['image'])==state['image_id'],'Pinned image tag changed')
        initialize()
        run(*COMPOSE,'up','-d','--no-build','desktop')
    elif action in ('down','restart','logs','status','shell'):
        args={'down':['down'],'restart':['restart','desktop'],'logs':['logs','-f','desktop'],
              'status':['ps'],'shell':['exec','-u','abc','desktop','bash']}
        run(*COMPOSE,*args[action])
    elif action=='open':
        run('open','http://'+output(*COMPOSE,'port','desktop','3000')+'/')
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
            for name in legacy.values():
                require(label(name,'com.docker.compose.project')==source,'Not a legacy Compose volume')
            replace(backup(legacy))
            return
        if action=='restore':
            which=os.getenv('BACKUP','')
            require(re.fullmatch('[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}',which),'Supply BACKUP=<backup-id>')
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
                run(*COMPOSE,'build',*flags,'desktop',env=dict(os.environ,AC_IMAGE=candidate))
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
    except (sp.CalledProcessError,OSError,ValueError,KeyError) as error:
        sys.exit(str(error))
