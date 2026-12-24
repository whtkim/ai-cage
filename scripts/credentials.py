"""Explicit per-command credentials; no values in the instance manifest."""
import argparse
import getpass
import json
import ctypes as ct
import re
import subprocess as sp
import sys


def register(sub):
    commands = sub.add_parser('secret').add_subparsers(dest='operation', required=True)
    for op in ('set', 'list', 'remove', 'run'):
        item = commands.add_parser(op)
        item.add_argument('name')
        if op != 'list':
            item.add_argument('key', help='Variable name; comma-separated names for run')
        if op == 'run':
            item.add_argument('command', nargs=argparse.REMAINDER)


def keychain(op, project, key, data=b''):
    if sys.platform != 'darwin':
        raise ValueError('Requires macOS Keychain')
    sec = ct.CDLL('/System/Library/Frameworks/Security.framework/Security')
    cf = ct.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    service = ('io.aicage.instance.' + project).encode()
    account = key.encode()
    query = (None,len(service),service,len(account),account)
    item = ct.c_void_p()
    buf = ct.c_void_p()
    size = ct.c_uint32()
    read = op == 'read'
    try:
        status = sec.SecKeychainFindGenericPassword(
            *query,ct.byref(size) if read else None,ct.byref(buf) if read else None,ct.byref(item))
        if status == -25300:  # errSecItemNotFound
            if op == 'remove':
                return
            if op == 'set':
                status = sec.SecKeychainAddGenericPassword(*query,len(data),data,None)
        elif status == 0:
            if read:
                return ct.string_at(buf,size.value)
            if op == 'set':
                status = sec.SecKeychainItemModifyAttributesAndData(item,None,len(data),data)
            elif op == 'remove':
                status = sec.SecKeychainItemDelete(item)
        if status:
            raise ValueError('Keychain error: %d' % status)
    finally:
        if buf:
            sec.SecKeychainItemFreeContent(None,buf)
        if item:
            cf.CFRelease(item)


def inject(container, values, command):
    # Read the secret map over stdin, not via Docker flags or shell expansion.
    runner = ('import json,os,sys; values=json.load(sys.stdin); '
              'os.execvpe(sys.argv[1],sys.argv[1:],dict(os.environ,**values))')
    result = sp.run(['docker','exec','-i','-u','abc',container,
                     '/usr/bin/python3','-I','-c',runner,*command],
                    input=json.dumps(values).encode(),stdout=sp.PIPE,stderr=sp.STDOUT)
    output = result.stdout
    for value in sorted(values.values(),key=len,reverse=True):
        output = output.replace(value.encode(),b'[REDACTED]')
    sys.stdout.buffer.write(output)
    if result.returncode:
        raise SystemExit(result.returncode)


def desktop_id(project):
    ids = sp.check_output(['docker','ps','-q','--no-trunc','--filter',
        'label=com.docker.compose.project='+project,'--filter',
        'label=com.docker.compose.service=desktop'],text=True).splitlines()
    if len(ids)!=1:
        raise ValueError('Expected one running desktop')
    return ids[0]


def handle(c, args, save):
    project = c['project']
    names = set(c.get('secret_names', []))
    op = args.operation
    if op == 'list':
        for key in sorted(names):
            print(key)
        return
    keys = args.key.split(',') if op == 'run' else [args.key]
    for key in keys:
        if not re.fullmatch('[A-Z][A-Z0-9_]{0,79}',key):
            raise ValueError('Invalid variable name')
    if op == 'set':
        if not sys.stdin.isatty():
            raise ValueError('Use an interactive terminal to set a secret')
        data = getpass.getpass('Secret: ').encode()
        if not data or len(data)>16384 or b'\0' in data:
            raise ValueError('Invalid secret')
        keychain('set',project,args.key,data)
        names.add(args.key)
    elif op == 'remove':
        if args.key not in names:
            raise ValueError('Unknown secret')
        keychain('remove',project,args.key)
        names.remove(args.key)
    else:
        if not args.command or not set(keys)<=names:
            raise ValueError('Supply registered keys and a command')
        container = desktop_id(project)
        values = {k:keychain('read',project,k).decode() for k in keys}
        if not all(values.values()):
            raise ValueError('Missing Keychain value')
        return inject(container,values,args.command)
    c['secret_names'] = sorted(names)
    save(c)
