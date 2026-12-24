"""Offline smoke test: existing developer/full image, disposable tmpfs only."""
import secrets
import subprocess as sp
import sys
from scripts import instances, projects


def check(image):
    project = 'ac8-test-' + secrets.token_hex(6)
    cid = sp.check_output(['docker','run','--pull=never','--rm','-d','--network','none',
        '--read-only','--tmpfs','/config:mode=0700,size=512m',
        '--tmpfs','/tmp:exec,size=512m','--label','com.docker.compose.project='+project,
        '--label','com.docker.compose.service=desktop','--entrypoint','sleep',image,'180'],
        text=True).strip()

    def call(op,*args):
        parsed=instances.parser().parse_args(['project',op,'fixture',*args])
        projects.handle({'project':project},parsed)

    def reject(*args):
        try:
            call(*args)
        except SystemExit as error:
            if error.code == 1:
                return
            raise
        raise AssertionError(args)

    try:
        sp.run(['docker','exec',cid,'chown','abc','/config'],check=True)
        for kind in projects.TEMPLATES:
            call('init',kind,'--template',kind)
            call('run',kind,'test')
            call('run',kind,'start')
        call('list')
        reject('init','go','--template','python')
        reject('init','../bad','--template','node')
        reject('run','go','../start')
        sp.run(['docker','exec','-u','abc',cid,'ln','-s','start.sh',
                '/config/Projects/go/scripts/alias.sh'],check=True)
        reject('run','go','alias')
        print('PASS templates and project boundaries')
    finally:
        sp.run(['docker','stop',cid],check=True,stdout=sp.DEVNULL)


if __name__ == '__main__':
    check(sys.argv[1])
