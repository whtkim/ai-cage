"""Bounded transfers for explicitly shared directories."""
import base64
import os
import stat
from contextlib import contextmanager, ExitStack
from pathlib import Path
from types import SimpleNamespace
from scripts import instances as core

ROOT = Path(os.getenv('AICAGE_SHARE_ROOT', '~/AICageShares')).expanduser().absolute()
LIMIT = 8 * 1024 * 1024


def part(value):
    if not isinstance(value, str) or value in ('', '.', '..') or any(
            ch in value for ch in '/\\\0\r\n'):
        raise ValueError('文件名或路径无效')
    return value


def safe(path):
    path = Path(path)
    if path.parent != ROOT or path.is_symlink() or ROOT.is_symlink() or not path.is_dir():
        raise ValueError('共享目录不可用')
    part(path.name)
    return path


def shares(c):
    folders = []
    if ROOT.is_dir() and not ROOT.is_symlink():
        folders = sorted(p.name for p in ROOT.iterdir() if not p.name.startswith('.')
                         and not p.is_symlink() and p.is_dir())
    mounts = {alias: dict(folder=Path(item['path']).name, mode=item['mode'])
              for alias,item in c.get('mounts',{}).items() if Path(item['path']).parent == ROOT}
    return dict(root=str(ROOT), folders=folders, mounts=mounts)


def configure(c, data):
    alias = part(data.get('alias'))
    core.mount_key(alias)
    op = data.get('operation')
    folder = part(data.get('folder'))
    if folder.startswith('.'):
        raise ValueError('请选择共享目录')
    path = ROOT / folder
    if op == 'add':
        return core.edit_mount(c, SimpleNamespace(operation='add', alias=alias,
                                                path=str(safe(path)), rw=False))
    item = c.get('mounts',{}).get(alias)
    if not item or item['path']!=str(path) or item['mode']!=data.get('before'):
        raise ValueError('目录已更改，请刷新')
    if op == 'remove':
        return core.edit_mount(c, SimpleNamespace(operation='remove', alias=alias))
    if op!='mode' or data.get('mode') not in ('ro','rw') or (
            data['mode']=='rw' and (alias=='reference' or data.get('allowWrite') is not True)):
        raise ValueError('请确认读写权限，reference 仅支持只读')
    safe(path)
    item['mode']=data['mode']
    core.task(c,'mounts')
    core.save(c)


@contextmanager
def directory(path, parts):
    if not isinstance(parts,list) or len(parts)>40:
        raise ValueError('路径层级无效')
    with ExitStack() as stack:
        fd = None
        for name in [str(ROOT),safe(path).name,*parts]:
            if fd is not None:
                part(name)
            fd = os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            stack.callback(os.close,fd)
        yield fd


def transfer(c, data):
    item = c.get('mounts',{}).get(part(data.get('alias')))
    if not item or Path(item['path']).name!=data.get('folder'):
        raise ValueError('共享目录已更改')
    with directory(item['path'], data.get('parts',[])) as fd:
        if data['action']=='browse':
            rows=[]
            with os.scandir(fd) as entries:
                for entry in entries:
                    info=entry.stat(follow_symlinks=False)
                    folder=stat.S_ISDIR(info.st_mode)
                    if folder or (stat.S_ISREG(info.st_mode) and info.st_nlink==1):
                        rows.append(dict(name=entry.name,folder=folder,size=info.st_size))
                    if len(rows)>2000:
                        raise ValueError('单个目录最多浏览 2000 项')
            return sorted(rows,key=lambda row:(not row['folder'],row['name']))
        name=part(data.get('filename'))
        if data['action']=='upload':
            if item['mode']!='rw':
                raise ValueError('只读目录')
            raw=data.get('content')
            if not isinstance(raw,str):
                raise ValueError('上传数据无效')
            content=base64.b64decode(raw,validate=True)
            if len(content)>LIMIT:
                raise ValueError('文件超过 8 MiB')
            try:
                out=os.open(name,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o644,dir_fd=fd)
            except FileExistsError:
                raise ValueError('文件已存在，请更名后上传') from None
            with os.fdopen(out,'wb') as f:
                os.fchmod(f.fileno(),0o644)
                f.write(content)
            return None
        if data['action']!='download':
            raise ValueError('文件操作无效')
        with os.fdopen(os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),'rb') as f:
            info=os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
                raise ValueError('仅支持普通文件')
            content=f.read(LIMIT+1)
            if len(content)>LIMIT:
                raise ValueError('文件超过 8 MiB')
            return base64.b64encode(content).decode('ascii')
