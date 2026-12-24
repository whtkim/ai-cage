"""Integration check using an existing local image and no desktop volumes."""
import io
from contextlib import redirect_stdout
import secrets
import subprocess as sp
import sys
from credentials import handle, keychain
from types import SimpleNamespace


def check(image):
    project = 'ac8-qa-' + secrets.token_hex(6)
    cid = sp.check_output(['docker','run','--pull=never','--rm','-d','--network','none',
        '--read-only','--label','com.docker.compose.project='+project,
        '--label','com.docker.compose.service=desktop','--entrypoint','sleep',image,'90'],
        text=True).strip()
    try:
        keychain('set',project,'TEST_TOKEN',secrets.token_hex(20).encode())
        try:
            args = SimpleNamespace(operation='run',key='TEST_TOKEN',command=['printenv','TEST_TOKEN'])
            out = io.BytesIO()
            with redirect_stdout(SimpleNamespace(buffer=out)):
                handle(dict(project=project,secret_names=['TEST_TOKEN']),args,None)
            if out.getvalue()!=b'[REDACTED]\n':
                raise RuntimeError('Redaction failed')
            if sp.run(['docker','exec','-u','abc',cid,'printenv','TEST_TOKEN'],
                      stdout=sp.DEVNULL).returncode!=1:
                raise RuntimeError('Unexpected environment after secret run')
        finally:
            keychain('remove',project,'TEST_TOKEN')
    finally:
        sp.run(['docker','stop',cid],check=True,stdout=sp.DEVNULL)
    print('PASS command scope and redaction')


if __name__=='__main__':
    check(sys.argv[1])
