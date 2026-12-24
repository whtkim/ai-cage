"""Desktop-side helper, sent over stdin. No host mounts required."""
import json
import os
from pathlib import Path
import re
import shutil
import sys

ROOT = Path('/config/Projects')
NAME = re.compile('[a-z][a-z0-9_-]{0,62}')


def template(name, kind):
    if kind == 'python':
        return 'python3','python3 main.py','python3 -m unittest',{
            'main.py': 'def greeting():\n    return "Hello, AICage!"\n\n\nif __name__ == "__main__":\n    print(greeting())\n',
            'test_main.py': 'import unittest\nfrom main import greeting\n\n\nclass TestGreeting(unittest.TestCase):\n    def test_message(self):\n        self.assertEqual(greeting(), "Hello, AICage!")\n',
        }
    if kind == 'node':
        return 'node','node main.js','node --test',{
            'package.json': json.dumps(dict(name=name,private=True,scripts=dict(start='node main.js',test='node --test')),indent=2)+'\n',
            'main.js': "exports.greeting = () => 'Hello, AICage!';\nif (require.main === module) console.log(exports.greeting());\n",
            'main.test.js': "const test = require('node:test');\nconst assert = require('node:assert/strict');\ntest('greeting', () => assert.equal(require('./main').greeting(), 'Hello, AICage!'));\n",
        }
    if kind == 'go':
        return 'go','go run .','go test ./...',{
            'go.mod': 'module example.com/'+name+'\n\ngo 1.21\n',
            'main.go': 'package main\n\nimport "fmt"\n\nfunc greeting() string { return "Hello, AICage!" }\nfunc main() { fmt.Println(greeting()) }\n',
            'main_test.go': 'package main\n\nimport "testing"\n\nfunc TestGreeting(t *testing.T) {\n\tif greeting() != "Hello, AICage!" {\n\t\tt.Fatal("unexpected greeting")\n\t}\n}\n',
        }
    raise ValueError('Unknown template')


def execute(op, name='', option=''):
    if ROOT.is_symlink():
        raise ValueError('Projects directory must not be a symlink')
    if op == 'list':
        if ROOT.exists():
            for path in sorted(ROOT.iterdir()):
                if NAME.fullmatch(path.name) and path.is_dir() and not path.is_symlink():
                    print(path.name)
        return
    if not NAME.fullmatch(name):
        raise ValueError('Invalid project name')
    dest = ROOT/name
    if op == 'init':
        tool,start,test,files = template(name,option)
        if not shutil.which(tool):
            raise ValueError('Missing '+tool+'; use a developer or full desktop')
        ROOT.mkdir(exist_ok=True)
        dest.mkdir()
        (dest/'scripts').mkdir()
        files['README.md'] = '# '+name+'\n\nRun: ./scripts/start.sh\n\nTest: ./scripts/test.sh\n'
        files['.gitignore'] = '.env\n.venv/\n__pycache__/\nnode_modules/\n'
        for task,cmd in [('start',start),('test',test)]:
            files['scripts/'+task+'.sh'] = '#!/bin/sh\nset -eu\ncd "$(dirname "$0")/.."\nexec '+cmd+'\n'
        for filename,data in files.items():
            path = dest/filename
            with path.open('x',encoding='utf8') as out:
                out.write(data)
            if filename.endswith('.sh'):
                path.chmod(0o700)
        print(dest)
        return
    if op != 'run' or not NAME.fullmatch(option):
        raise ValueError('Invalid task')
    script = dest/'scripts'/(option+'.sh')
    if any(p.is_symlink() for p in (dest,script.parent,script)) or not script.is_file():
        raise ValueError('Expected a regular project script')
    os.chdir(dest)
    os.execl('/bin/sh','sh',str(script))


if __name__ == '__main__':
    os.umask(0o077)
    try:
        execute(*sys.argv[1:])
    except (OSError,ValueError) as exc:
        sys.exit(str(exc))
