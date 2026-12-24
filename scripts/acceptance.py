"""Destructive tests run only in a randomly named, disposable project."""
from pathlib import Path
import json
import os
import re
import secrets
import shutil
import socket
import subprocess as sp
import sys
import tempfile
import tarfile
import time

src=Path(__file__).resolve().parents[1]
project='ac07test-'+secrets.token_hex(6)
legacy=project+'-legacy'
env={k:v for k,v in os.environ.items() if not k.startswith(('COMPOSE_', 'AC_', 'AICAGE_'))}
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1]
env.update(COMPOSE_PROJECT_NAME=project, NETWORK_MODE='direct', EXPOSE_PORTS='', DESKTOP_PORT=str(port), DESKTOP_HOSTNAME=project,
           CPU_LIMIT='1.5', MEM_LIMIT='1536m',SHM_SIZE='512m',RESTART_POLICY='no',
           TZ='Asia/Shanghai',DESKTOP_LANG='en_US.UTF-8',INPUT_MODE='host',DESKTOP_SCALE='2',
           DNS_IPV4_ONLY='true',CLIPBOARD_ENABLED='true',CLIPBOARD_IMAGES='true',
           FILE_TRANSFERS='upload,download',CONFIRM=project,FROM=legacy)
compose=['docker','compose','-f','compose.yaml','-p',project]


def command(*args, expect=True, **extra):
    result=sp.run(args,cwd=root,env=dict(env,**extra),text=True,stdout=sp.PIPE,stderr=sp.STDOUT)
    if (result.returncode==0)!=expect:
        raise RuntimeError(f'{args}: {result.returncode}\n{result.stdout[-2000:]}')
    return result.stdout.strip()


def task(name,**kw):
    return command(sys.executable,'scripts/manage.py',name,**kw)


def state():
    return json.loads((root/'.aicage'/project/'state.json').read_text())


def check(condition, label):
    if not condition:
        raise RuntimeError(label)
    print('PASS',label,flush=True)


def x(script):
    return command(*compose,'exec','-T','desktop','bash','-ec',script)


def start():
    task('up')
    for _ in range(60):
        if sp.run([*compose,'exec','-T','desktop','test','-f','/config/.config/aicage/launchers-v1'],
                  cwd=root,env=env,capture_output=True).returncode==0:
            time.sleep(3)
            task('check')
            return
        time.sleep(1)
    raise RuntimeError('desktop initialization timeout')


def fixture():
    # A hand-built legacy fixture. Never select or mount any pre-existing volume.
    image=state()['image']
    for suffix,file,value in [('data','fixture','legacy-ok'),('identity','machine-id',secrets.token_hex(16))]:
        name=legacy+'_desktop-'+suffix
        command('docker','volume','create','--label','io.aicage.test='+project,
                '--label','com.docker.compose.project='+legacy,name)
        command('docker','run','--rm','--network','none','-v',name+':/fixture',
                '--entrypoint','sh',image,'-ec','echo "$1" > /fixture/"$2"','fixture',value,file)
    target=project+'-dest'
    opts=dict(COMPOSE_PROJECT_NAME=target,CONFIRM=target)
    command('docker','tag',image,target+':'+(root/'VERSION').read_text().strip())
    task('migrate',**opts)
    migrated=json.loads((root/'.aicage'/target/'state.json').read_text())
    for name in [migrated['home'],legacy+'_desktop-data']:
        check(command('docker','run','--rm','--network','none','-v',name+':/data:ro',
                      '--entrypoint','cat',image,'/data/fixture')=='legacy-ok','migration '+name)


def test():
    print('Isolated project:',project,'port:',port,flush=True)
    shared = root/'Shared'
    ref = root/'Reference'
    shared.mkdir()
    ref.mkdir()
    env.update(AICAGE_SHARED_DIR=str(shared), AICAGE_REFERENCE_DIR=str(ref))
    (shared/'host-only.txt').write_text('host')
    (ref/'中文 #1.txt').write_text('reference')
    check('Overlapping' in task('mounts',AICAGE_WORKSPACE_DIR=str(ref),expect=False),'reject overlap')
    check('Invalid mode' in task('mounts',AICAGE_REFERENCE_MODE='rw',expect=False),'lock reference mode')
    start()
    task('mounts-check')
    command(*compose,'exec','-T','-u','abc','desktop','sh','-ec',
            'test "$(cat /config/Desktop/Shared/host-only.txt)" = host; '
            'test "$(cat "/mnt/reference/中文 #1.txt")" = reference; '
            'if touch /mnt/reference/blocked; then exit 1; fi; printf linux > /mnt/shared/reply')
    check((shared/'reply').read_text()=='linux' and not (ref/'blocked').exists(),'bidirectional bind + read-only')
    cid=command(*compose,'ps','-q','desktop')
    desc=json.loads(command('docker','inspect',cid))[0]
    limits=desc['HostConfig']
    check({m['Name'] for m in desc['Mounts'] if m['Type']=='volume'}==
          {project+'-home',project+'-identity'},'isolated external volumes')
    check((limits['NanoCpus'],limits['Memory'],limits['ShmSize'],limits['RestartPolicy']['Name'])==
          (1500000000,1536*1024**2,512*1024**2,'no'),'runtime limits')
    check(x('hostname')==project,'hostname and settings')
    mid=x('cat /etc/machine-id')
    layout=x('cat /config/.config/xfce4/desktop/icons.screen0.yaml')
    for row,key in enumerate(['/config','/config/Desktop/google-chrome.desktop',
                             '/config/Desktop/code.desktop','/config/Desktop/xfce4-terminal.desktop']):
        check(re.search(re.escape('"'+key+'":')+r'\s+row: '+str(row)+r'\s+col: 0',layout),
              'desktop row '+str(row))
    x('test -x /usr/bin/xfce4-terminal; google-chrome-stable --version; test -x /usr/bin/code; '
      'test -s /usr/local/share/aicage/packages.tsv; test -z "$(cat /proc/net/if_inet6)"')
    check('Run make down' in task('backup',expect=False),'live backup refusal')
    command(*compose,'exec','-T','-u','abc','desktop','bash','-ec',r"""
export HOME=/config XAUTHORITY=/config/.XDG/Xauthority
set -o pipefail
printf 'AICage 中文测试\n  text' > /tmp/sample
for pair in 'UTF8_STRING /tmp/sample' 'image/png /usr/local/share/aicage/apps.png'; do
    read -r mime file <<<"$pair"
    xclip -selection clipboard -target "$mime" -in <"$file" 2>/tmp/clipboard-log
    xclip -selection clipboard -target "$mime" -out | cmp - "$file"
done
printf '["sample.txt",5]\nhello[]\n' | python3 /usr/local/bin/aicage-fileboard receive
python3 /usr/local/bin/aicage-fileboard send | grep -q hello
echo saved > /config/fixture
echo '/* user preference */' >> /config/.config/gtk-3.0/gtk.css
""")
    print('PASS packages, X11 text/image/file clipboard',flush=True)
    command(*compose,'down','-v')
    start()
    check(x('cat /config/fixture')=='saved' and x('cat /etc/machine-id')==mid,'down -v and recreate')
    task('down')
    task('backup')
    ident=task('backup-list').splitlines()[-1]
    backup=root/'backups'/project/ident
    with tarfile.open(backup/'home.tar.gz') as archive:
        check(not any(m.name.endswith('/host-only.txt') for m in archive),'host data excluded')
    check(backup.stat().st_mode & 0o077 == 0,'private backup')
    before=state()
    manifest=backup/'manifest.json'
    old=manifest.read_bytes()
    manifest.write_bytes(old+b' ')
    check('checksum mismatch' in task('restore',BACKUP=ident,expect=False) and state()==before,
          'reject modified backup without changing state')
    manifest.write_bytes(old)
    check('confirmation' in task('reset',CONFIRM='',expect=False),'reset confirmation')
    task('reset')
    start()
    check(x('test ! -e /config/fixture; cat /etc/machine-id')==mid,'reset retains identity')
    check(x('cat /config/Desktop/Shared/reply')=='linux','reset preserves shared data')
    task('down')
    task('restore',BACKUP=ident)
    start()
    check(x('grep -q "user preference" /config/.config/gtk-3.0/gtk.css; cat /config/fixture')=='saved'
          and x('cat /etc/machine-id')==mid,'restore data, preferences and identity')
    task('down')
    fixture()
    image=lambda:command('docker','image','inspect','--format','{{.Id}}',state()['image'])
    original=image()
    version=(root/'VERSION').read_text().strip()
    check(version in command('docker','image','inspect','--format','{{.Config.Labels}}',state()['image']),'original version')
    # Change the version label in the private copy, not the source checkout.
    (root/'VERSION').write_text(version+'-test\n')
    task('update',UPDATE_MODE='cached')
    check(image()!=original,'independent update image')
    task('rollback')
    check(image()==original,'rollback to original image ID')
    start()
    check(x('cat /config/fixture')=='saved','rollback startup')
    rolled=command(*compose,'ps','-q','desktop')
    check(command('docker','inspect','--format','{{.Image}}',rolled)==desc['Image'],
          'running container matches first deployment')
    print('PASS isolated acceptance suite',flush=True)


def cleanup():
    command(*compose,'down')
    for owner in [project, project+'-dest']:
        names=command('docker','volume','ls','-q','--filter','label=io.aicage.project='+owner).splitlines()
        for name in names:
            if name.startswith(owner+'-'):
                command('docker','volume','rm',name)
    for name in command('docker','volume','ls','-q','--filter','label=io.aicage.test='+project).splitlines():
        if name.startswith(legacy+'_desktop-'):
            command('docker','volume','rm',name)
    for tag in command('docker','image','ls','--format','{{.Repository}}:{{.Tag}}').splitlines():
        if tag.startswith((project+':',project+'-dest:')):
            command('docker','image','rm',tag)


(src/'.aicage').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(prefix=project,dir=src/'.aicage') as tmp:
    root=Path(tmp).resolve()
    for name in ['docker','desktop','scripts']:
        shutil.copytree(src/name,root/name)
    for name in ['VERSION','compose.yaml']:
        shutil.copyfile(src/name,root/name)
    try:
        test()
    finally:
        cleanup()
