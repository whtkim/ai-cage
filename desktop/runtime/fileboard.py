"""Explicit Finder <-> Thunar file clipboard transfer. No daemon, host mount or HTTP endpoint."""
import json, os, stat, subprocess as sp, sys, tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

LIMIT = 128 * 1024 * 1024
URI = 'x-special/gnome-copied-files'
def check(condition, reason):
    if not condition:
        raise ValueError(reason)

def send(paths, stream):
    check(0 < len(paths) <= 64, 'Copy 1–64 regular files first')
    total = 0
    for path in map(Path,paths):
        check(path.is_absolute() and not path.is_symlink(), 'Only regular local files supported')
        with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
            info=os.fstat(f.fileno())
            total += info.st_size
            check(stat.S_ISREG(info.st_mode) and total<=LIMIT, 'Regular files only; max 128 MiB')
            data=f.read(info.st_size)
            check(len(data)==info.st_size, 'File changed while copying')
            stream.write(json.dumps([path.name,len(data)]).encode()+b'\n')
            stream.write(data)
    stream.write(b'[]\n')

def receive(root, stream):
    root.mkdir(parents=True,exist_ok=True)
    dest=Path(tempfile.mkdtemp(prefix='Paste-',dir=root))
    result=[]
    remaining=LIMIT
    while True:
        header=json.loads(stream.readline(4096))
        if header==[]: break
        name,size=header
        check(isinstance(name,str) and name not in ('','.','..') and not any(c in '/\\:' or ord(c)<32 for c in name), 'Invalid filename')
        check(len(result)<64 and type(size)==int and 0<=size<=remaining,'Transfer too large')
        target=dest/name
        data=stream.read(size)
        check(len(data)==size, 'Incomplete file')
        with target.open('xb') as out:
            out.write(data)
        remaining-=size
        result.append(target)
    check(result,'No files')
    return result

def linux(action):
    check(os.getenv('SELKIES_ENABLE_CLIPBOARD','true')=='true','Clipboard disabled')
    modes=os.getenv('SELKIES_FILE_TRANSFERS','upload,download').split(',')
    check(('upload' if action=='receive' else 'download') in modes,'File transfer disabled')
    os.environ.update(HOME='/config',XAUTHORITY='/config/.XDG/Xauthority')
    clip=['xclip','-selection','clipboard','-target']
    if action=='receive':
        paths=receive(Path('/config/Transfers'),sys.stdin.buffer)
        data='copy\n'+'\n'.join(p.as_uri() for p in paths)
        sp.run(clip+[URI,'-in'],input=data.encode(),stdout=sp.DEVNULL,stderr=sp.DEVNULL,check=True,timeout=10)
        print('Copied to Linux clipboard:',len(paths),paths[0].parent)
    else:
        paths=[]
        for mime in (URI,'text/uri-list'):
            proc=sp.run(clip+[mime,'-out'],capture_output=True,timeout=5)
            if proc.returncode: continue
            for line in proc.stdout.decode().splitlines():
                if not line.startswith('file://'): continue
                uri=urlsplit(line)
                check(uri.netloc in ('','localhost'),'Remote URI refused')
                path=Path(unquote(uri.path)).resolve(strict=True)
                check(Path('/config') in path.parents,'Files must be under /config')
                paths.append(path)
            if paths: break
        send(paths,sys.stdout.buffer)

def mac(action):
    import io
    with tempfile.TemporaryDirectory() as tmp:
        binary=str(Path(tmp)/'fileboard')
        sp.run(['clang','-fobjc-arc','-framework','AppKit',str(Path(__file__).with_name('fileboard.m')),'-o',binary],check=True)
        transfer(action,[binary])

def transfer(action,helper):
    docker=['docker','compose','exec','-T','-u','abc','desktop','/usr/bin/python3','/usr/local/bin/aicage-fileboard']
    if action=='in':
        paths=json.loads(sp.check_output(helper+['read']))
        stream=io.BytesIO()
        send(paths,stream)
        sp.run(docker+['receive'],input=stream.getvalue(),check=True)
    elif action=='out':
        root=Path.home()/'Downloads'/'AICage'
        with sp.Popen(docker+['send'],stdout=sp.PIPE) as proc:
            paths=receive(root,proc.stdout)
            check(proc.wait(timeout=10)==0,'Transfer failed')
        sp.run(helper+['write'],input=json.dumps(list(map(str,paths))).encode(),check=True)
        print('Copied to Finder clipboard:',len(paths),paths[0].parent)
    else: raise ValueError('Use make files-in or make files-out')

if __name__=='__main__':
    try:
        action=sys.argv[1]
        if action in ('receive','send'): linux(action)
        else: mac(action)
    except (ValueError,OSError,sp.SubprocessError) as error:
        sys.exit(str(error))
