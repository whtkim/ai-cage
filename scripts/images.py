"""Instance-local image inventory and offline changes."""
import json
import re
import secrets
import subprocess as sp
from scripts import instances as core, software


def inventory(c):
    if not (core.HOME/'runtime'/c['project']/'state.json').is_file():
        return []
    state = core.runtime(c)
    project = c['project']
    refs = sp.check_output(['docker','image','ls','--format','{{.Repository}}:{{.Tag}}',
                            project], text=True, timeout=15).splitlines()
    refs = sorted({ref for ref in refs if re.fullmatch(
        re.escape(project) + r':[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}', ref)})
    if not refs:
        return []
    rows = []
    fmt = '{{json .Id}} {{.Size}} {{.Created}}'
    lines = sp.check_output(['docker','image','inspect','--format',fmt,*refs],
                            text=True,timeout=30).splitlines()
    for ref,line in zip(refs,lines,strict=True):
        digest,size,created = line.split(maxsplit=2)
        digest = json.loads(digest)
        role = 'other'
        if ref == state['image']:
            role = 'current' if digest == state.get('image_id',digest) else 'invalid'
        elif ref == state.get('previous_image'):
            role = 'previous' if digest == state.get('previous_id') else 'invalid'
        rows.append(dict(tag=ref.split(':')[1],id=digest,size=int(size),created=created,role=role))
    return sorted(rows,key=lambda row: ['current','previous','invalid','other'].index(row['role']))


def change(c,data):
    op = data.get('operation')
    sources={'pull':'ghcr','derive':'native','build':'local'}
    if op in sources:
        rows=inventory(c)
        current=next((row['id'] for row in rows if row['role']=='current'),None)
        if current!=data.get('current') or (rows and not current):
            raise ValueError('当前镜像已变化，请刷新')
        core.task(c,'prepare-image',CONFIRM=c['project'],AC_IMAGE_SOURCE=sources[op],
                  AC_PREVIOUS_ID=current or '')
        return
    if op not in ('switch','rollback','delete'):
        raise ValueError('镜像操作无效')
    state = core.runtime(c)
    current = software.identify(state['image'])
    if current != data.get('current') or current != state.get('image_id',current):
        raise ValueError('当前镜像已变化，请刷新')
    root = core.HOME/'runtime'/c['project']
    with core.lock(root/'lock'):
        if core.runtime(c) != state or core.services().get(c['project']):
            raise ValueError('实例状态已变化')
        row = next((r for r in inventory(c) if r['tag']==data.get('tag')
                    and r['id']==data.get('id')),None)
        required = 'previous' if op=='rollback' else 'other'
        if not row or row['role']!=required:
            raise ValueError('镜像已变化或受保护')
        target = c['project']+':'+row['tag']
        if op=='delete':
            if data.get('check')!=row['tag']:
                raise ValueError('请输入完整标签')
            if sp.check_output(['docker','ps','-aq','--filter','ancestor='+row['id']],timeout=15).strip():
                raise ValueError('该镜像仍有关联容器')
            sp.run(['docker','image','rm','--no-prune',target],check=True,timeout=60)
            return
        sp.run(['docker','run','--rm','--network','none','--read-only','--entrypoint','test',
                row['id'],'-s','/usr/local/share/aicage/packages.tsv'],check=True,timeout=45)
        if software.identify(target)!=row['id'] or software.identify(state['image'])!=current:
            raise ValueError('镜像标签已变化')
        state.update(previous_image=state['image'],previous_id=current,
                     image=target,image_id=row['id'],pinned=True)
        temp = root/('state-'+secrets.token_hex(8))
        temp.write_text(json.dumps(state,indent=2)+'\n')
        temp.replace(root/'state.json')
