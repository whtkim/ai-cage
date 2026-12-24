"""Build and validate optional packages without mounting desktop data."""
import json
import re
import secrets
import subprocess as sp
from scripts import instances as core


CATALOG = {'geany':'Geany', 'gimp':'GIMP', 'inkscape':'Inkscape',
           'htop':'htop', 'ripgrep':'ripgrep'}


def identify(image):
    return sp.check_output(['docker','image','inspect','--format','{{.Id}}',image],
                           text=True,timeout=15).strip()


def versions(image):
    lines=sp.check_output(['docker','run','--rm','--network','none','--read-only',
                           '--entrypoint','dpkg-query',image,'-W',
                           '-f='+'$'+'{Package} $'+'{db:Status-Status} $'+'{Version}\\n'],
                          text=True,timeout=45)
    installed={}
    for line in lines.splitlines():
        fields=line.split()
        if len(fields)==3 and fields[1]=='installed':
            installed[fields[0]]=fields[2]
    return installed


def build(image, target, package, operation):
    if operation=='remove':
        command=f'apt-get remove -y {package}'
    else:
        flag='--only-upgrade' if operation=='upgrade' else ''
        command=('apt-get -o APT::Update::Error-Mode=any update && '
                 f'apt-get install -y --no-install-recommends --no-remove {flag} {package}')
    recipe=(f'FROM {image}\nRUN export DEBIAN_FRONTEND=noninteractive && {command} && '
            'rm -rf /var/lib/apt/lists/* && dpkg-query -W > /usr/local/share/aicage/packages.tsv\n')
    proc=sp.run(['docker','build','--no-cache','-t',target,'-'],input=recipe,
                capture_output=True,text=True,timeout=1200)
    if proc.returncode:
        raise ValueError('构建失败，请检查 Docker 网络、软件源和磁盘空间。原镜像未切换。')


def apply(c, data):
    package,operation=data.get('package'),data.get('operation')
    if not isinstance(package,str) or package not in CATALOG or operation not in ('install','upgrade','remove'):
        raise ValueError('软件或操作无效')
    root=core.HOME/'runtime'/c['project']
    with core.lock(root/'lock'):
        state=core.runtime(c)
        image=state['image']
        if not re.fullmatch(re.escape(c['project'])+r':[a-zA-Z0-9_.-]+',image):
            raise ValueError('镜像归属异常')
        current=identify(image)
        if current!=data.get('image') or current!=state.get('image_id',current):
            raise ValueError('镜像已变化，请重新打开软件中心')
        before=versions(current)
        if (package in before)==(operation=='install'):
            raise ValueError('安装状态已变化')
        target=c['project']+':apps-'+secrets.token_hex(8)
        build(image,target,package,operation)
        candidate=identify(target)
        after=versions(candidate)
        removed=before.keys()-after.keys()
        if removed!=({package} if operation=='remove' else set()) or (operation!='remove' and package not in after):
            raise ValueError('软件验证失败或将连带卸载其他软件，已保留原镜像')
        if identify(image)!=current or core.services().get(c['project']):
            raise ValueError('实例已变化，未切换镜像')
        if before!=after:
            state.update(image=target,image_id=candidate,pinned=True,previous_image=image,previous_id=current)
            temp=root/('state-'+secrets.token_hex(8))
            temp.write_text(json.dumps(state,indent=2)+'\n')
            temp.replace(root/'state.json')
        return dict(version=after.get(package),changed=before!=after)


def catalog(c):
    state=core.runtime(c)
    image=identify(state['image'])
    installed=versions(image)
    return dict(image=image,items=[dict(id=p,name=name,version=installed.get(p))
                                  for p,name in CATALOG.items()])
