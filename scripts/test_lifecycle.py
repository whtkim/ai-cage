"""Run only against new instances in a private random registry."""
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile
import time

root=Path(__file__).resolve().parents[1]


def cli(*args,fail=False):
    r=sp.run([str(root/'aicage'),*args],env=env,text=True,capture_output=True)
    if (r.returncode==0)==fail:
        raise RuntimeError((args,r.stdout[-500:],r.stderr[-800:]))
    return r.stdout.strip()


def state(project):
    return json.loads((base/'runtime'/project/'state.json').read_text())


def cleanup(name):
    cli('stop',name)
    cli('remove',name)
    cli('purge',name,'--confirm',name)


def test():
    cli('create','fixture','--memory','1536m','--cpu','1.5','--start')
    project=json.loads(cli('inspect','fixture'))['project']
    for _ in range(30):
        try:
            cli('doctor','fixture')
            break
        except RuntimeError:
            time.sleep(1)
    else:
        raise RuntimeError('Desktop readiness timeout')
    print('PASS running doctor',flush=True)
    cli('backup','fixture',fail=True)
    cli('stop','fixture')
    cli('doctor','fixture')
    cli('backup','fixture')
    backup=cli('backup-list','fixture').splitlines()[-1]
    before=state(project)
    cli('reset','fixture','--confirm','invalid',fail=True)
    cli('reset','fixture','--confirm','fixture')
    assert state(project)['identity']==before['identity'] and state(project)['home']!=before['home']
    cli('restore','fixture','--backup',backup,'--confirm','fixture')
    assert state(project)['identity']!=before['identity']
    print('PASS backup, reset, restore',flush=True)
    cli('migrate','destination','--from-project',project,'--confirm',project,'--network','direct',
        '--from-state',str(base/'runtime'/project/'state.json'))
    target=json.loads(cli('inspect','destination'))['project']
    assert state(target)['home']!=state(project)['home']
    cli('doctor','destination')
    cli('remove','destination')
    cli('start','destination',fail=True)
    cli('purge','destination','--confirm','invalid',fail=True)
    cli('recover','destination')
    print('PASS migration and recover',flush=True)
    cleanup('destination')
    cli('doctor','fixture')
    cleanup('fixture')
    assert not json.loads(cli('list','--json'))
    assert (base/'backups'/project/backup/'manifest.json').is_file()
    print('PASS purge and backup retention',flush=True)


if __name__=='__main__':
    (root/'.aicage').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root/'.aicage',prefix='qa084-') as directory:
        base=Path(directory)
        env=dict(os.environ,AICAGE_HOME=directory)
        test()
