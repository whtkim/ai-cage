"""Run the project helper inside the selected desktop, never on the host."""
from pathlib import Path
import subprocess as sp
from scripts.credentials import desktop_id

TEMPLATES = ('python','node','go')


def register(sub):
    commands = sub.add_parser('project').add_subparsers(dest='operation',required=True)
    commands.add_parser('templates')
    for op in ('init','list','run'):
        parser = commands.add_parser(op)
        parser.add_argument('name', help='Desktop instance')
        if op != 'list':
            parser.add_argument('project')
        if op == 'init':
            parser.add_argument('--template', choices=TEMPLATES, required=True)
        if op == 'run':
            parser.add_argument('task', help='Script name without .sh')


def handle(c, args):
    cid = desktop_id(c['project'])
    cmd = ['docker','exec','-i','-u','abc','-e','HOME=/config',cid,
           '/usr/bin/python3','-I','-',args.operation]
    if args.operation == 'init':
        cmd.extend([args.project,args.template])
    if args.operation == 'run':
        cmd.extend([args.project,args.task])
    helper = Path(__file__).with_name('project_worker.py')
    result = sp.run(cmd,input=helper.read_bytes())
    if result.returncode:
        raise SystemExit(result.returncode)
