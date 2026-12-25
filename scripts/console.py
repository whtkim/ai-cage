"""Loopback-only AICage console. No generic CLI or shell endpoint."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from collections import deque
import json
import os
import re
import subprocess as sp
import sys
import threading
import logging
from zoneinfo import ZoneInfo
import tarfile
import shutil
from datetime import datetime, timezone
import time
from http.client import HTTPConnection, HTTPException
from scripts import instances as core
from scripts import console_network as net
from scripts import ts_gateway as ts
from scripts import console_diagnostics as diag
from scripts import software
from scripts import images
from scripts import defaults
from scripts import console_files as files

STATIC=core.ROOT/'console'
MUTEX=threading.Lock()
BUSY=set()
STAGES={}
STEPS={
    'network':'配置网络', 'image':'检查桌面镜像', 'image-lock':'等待镜像锁',
    'build':'构建桌面镜像', 'volumes':'准备数据卷', 'compose':'准备容器',
    'tailscale':'连接 Tailscale 出口节点',
    'pull':'拉取桌面镜像', 'verify':'验证桌面镜像',
}


def compose_step(project,line):
    if line.startswith('{'):
        try:
            event=json.loads(line)
        except ValueError:
            return
        if not isinstance(event,dict):
            return
        line=f"{event.get('id')} {event.get('text')}"
    # Older Compose releases emit plain progress on a non-interactive pipe.
    if re.fullmatch(r'(?:Image \S+|net)\s+Pulling',line):
        return '拉取网关镜像'
    if re.fullmatch(r'Network \S+\s+Creating',line):
        return '创建容器网络'
    match=re.fullmatch(r'Container '+re.escape(project)+r'[-_](net|desktop)[-_]\d+\s+(Creating|Recreate|Starting|Waiting)',line)
    if match:
        service,action=match.groups()
        if action=='Waiting':
            return '等待网关就绪' if service=='net' else '等待桌面就绪'
        verb={'Creating':'创建','Recreate':'重建','Starting':'启动'}[action]
        return verb+('网关容器' if service=='net' else '桌面容器')


class StartupProgress:
    def __init__(self,project,first):
        self.project=project
        self.steps=[first]
        self.since=time.monotonic()
        self.phase=None
        self.build_step=None

    def record(self,label):
        if label and label!=self.steps[-1]:
            self.steps.append(label)
            self.since=time.monotonic()
            self.build_step=None

    def consume(self,line):
        key=line.removeprefix('aicage-stage:')
        if line.startswith('aicage-stage:') and key in STEPS:
            self.phase=key
            self.record(STEPS[key])
        elif self.phase=='compose':
            self.record(compose_step(self.project,line))
        elif self.phase=='build':
            match=re.match(r'^#\d+ \[(?:(?:stage-1|public|native)\s+)?(\d+/\d+)\]',line)
            if match:
                self.build_step=match[1]
            elif re.match(r'^#\d+ exporting to image',line):
                self.record('导出桌面镜像')

    def snapshot(self):
        return dict(stage=self.steps[-1],stageSeconds=int(time.monotonic()-self.since),
                    buildStep=self.build_step,steps=self.steps.copy())


def start_instance(progress,*args):
    tail=deque(maxlen=100)
    with sp.Popen([sys.executable,str(core.ROOT/'aicage'),*args],cwd=core.ROOT,
                  env=dict(os.environ,AC_CONSOLE_PROGRESS='1'),stdout=sp.PIPE,
                  stderr=sp.STDOUT,text=True,errors='replace') as process:
        for line in process.stdout:
            line=line.strip()
            tail.append(line[-2048:])
            with MUTEX:
                progress.consume(line)
        if process.wait():
            step=progress.steps[-1]
            if progress.build_step:
                step+=' '+progress.build_step+' '
            raise RuntimeError(step+'失败，'+diag.failure('\n'.join(tail)))


def wait_desktop(port):
    deadline=time.monotonic()+45
    while time.monotonic()<deadline:
        conn=HTTPConnection('127.0.0.1',int(port),timeout=2)
        try:
            conn.request('HEAD','/')
            if conn.getresponse().status==200:
                return
        except (OSError,HTTPException):
            pass
        finally:
            conn.close()
        time.sleep(0.5)
    raise RuntimeError('容器已启动，桌面响应超时，请检查实例日志')


def cli(*args):
    result=sp.run([sys.executable,str(core.ROOT/'aicage'),*args],
                  cwd=core.ROOT,capture_output=True,text=True)
    if result.returncode:
        raise RuntimeError(diag.failure(result.stderr))
    return result.stdout


BACKUP_OPS=('backup','restore','deleteBackup')
MANAGEMENT=('edit','clone','remove','recover','purge','network','probe','software','image','mount','schedule',
            'tailscaleLogin','tailscaleCancel',*BACKUP_OPS)
PARTS=('manifest.json','home.tar.gz','identity.tar.gz','checksums.txt')
BACKUP_ID=r'[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}'


def backup_root(c):
    root=core.HOME/'backups'/c['project']
    if root.is_symlink() or root.parent.is_symlink():
        raise ValueError('备份路径异常')
    return root


def backup_path(c, ident):
    if not isinstance(ident,str) or not re.fullmatch(BACKUP_ID,ident):
        raise ValueError('备份编号无效')
    path=backup_root(c)/ident
    if path.is_symlink() or not path.is_dir() or {p.name for p in path.iterdir()}!=set(PARTS):
        raise ValueError('备份不存在或目录异常')
    for part in path.iterdir():
        if part.is_symlink() or not part.is_file() or part.stat().st_nlink!=1:
            raise ValueError('备份文件异常')
    manifest=json.loads((path/'manifest.json').read_text())
    if not isinstance(manifest,dict) or manifest.get('project')!=c['project'] or manifest.get('created')!=ident:
        raise ValueError('备份与实例不匹配')
    return path


def history(c):
    result=[]
    for folder in sorted(backup_root(c).glob('*'),reverse=True):
        if not re.fullmatch(BACKUP_ID,folder.name):
            continue
        path=backup_path(c,folder.name)
        created=datetime.strptime(path.name[:16],'%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
        auto_day=json.loads((path/'manifest.json').read_text()).get('auto_day')
        result.append(dict(id=path.name,created=created.isoformat(),auto_day=auto_day,
                           size=sum((path/f).stat().st_size for f in PARTS)))
    return result


def backup_action(c,data,auto_day=''):
    action=data['action']
    if action!='backup':
        path=backup_path(c,data.get('backup'))
        if data.get('check')!=path.name[-8:]:
            raise ValueError('备份确认码不匹配')
        if action=='deleteBackup':
            shutil.rmtree(path)
            return
    if core.status(c,core.services())!='stopped':
        raise ValueError('请先停止实例')
    if action=='backup':
        if not core.has_started(c):
            raise ValueError('请先启动一次桌面并正常停止')
        state=core.runtime(c)
        try:
            sp.run(['docker','run','--rm','--network','none','--read-only',
                    '--mount','type=volume,src='+state['identity']+',dst=/id,readonly,volume-nocopy',
                    '--entrypoint','grep',state['image'],'-qxE','[0-9a-f]{32}','/id/machine-id'],
                   check=True,capture_output=True)
        except sp.CalledProcessError as exc:
            raise ValueError('身份卷未通过检查，请确认实例已首次启动并正常停止') from exc
    core.task(c,action,CONFIRM=c['project'],BACKUP=data['backup'] if action=='restore' else '',
              AC_AUTO_DAY=auto_day)


def set_schedule(c,data):
    enabled,at,keep=data.get('enabled'),data.get('at'),data.get('keep')
    if (type(enabled)!=bool or type(keep)!=int or not 1<=keep<=90 or
            not isinstance(at,str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',at)):
        raise ValueError('请检查每日时间和保留份数（1 至 90）')
    plan=c.setdefault('schedule',{})
    plan.update(enabled=enabled,at=at,keep=keep)
    core.save(c)


def due_day(c,now):
    plan=c.get('schedule',{})
    if not plan.get('enabled') or c.get('removed') or c.get('copy_pending'):
        return
    local=now.astimezone(ZoneInfo(c['desktop']['timezone']))
    day=local.date().isoformat()
    if local.strftime('%H:%M')>=plan['at'] and plan.get('done')!=day and core.has_started(c):
        return day


def run_due(c,now):
    day=due_day(c,now)
    if not day:
        return
    plan=c['schedule']
    records=plan.setdefault('events',[])
    def record(state,message):
        event=dict(day=day,time=now.isoformat(),state=state,message=message)
        if records and records[0]['day']==day and records[0]['state']==state:
            return
        records.insert(0,event)
        del records[20:]
        core.save(c)
    try:
        if core.status(c,core.services())!='stopped':
            record('waiting','等待实例停止')
            return
        if not any(row['auto_day']==day for row in history(c)):
            backup_action(c,{'action':'backup'},auto_day=day)
        auto=[row for row in history(c) if row['auto_day']]
        if not auto or auto[0]['auto_day']!=day:
            raise ValueError('备份结果异常')
    except (ValueError,KeyError,OSError,sp.SubprocessError,RuntimeError):
        plan['done']=day
        record('error','自动备份失败，请检查身份卷、磁盘和 Docker')
        return
    plan['done']=day
    try:
        for row in auto[plan['keep']:]:
            shutil.rmtree(backup_path(c,row['id']))
    except (OSError,ValueError):
        record('error','备份成功，旧备份清理失败')
        return
    record('ok','备份成功 · '+auto[0]['id'])


def tick(now):
    for c in core.records().values():
        if not due_day(c,now):
            continue
        name=c['name']
        with MUTEX:
            if name in BUSY:
                continue
            BUSY.add(name)
        try:
            with core.lock(core.STORE/name/'operation.lock'):
                fresh=core.records().get(name)
                if fresh and fresh['project']==c['project']:
                    run_due(fresh,now)
        except Exception:
            logging.exception('Backup scheduler: %s',name)
        finally:
            with MUTEX:
                BUSY.discard(name)


def scheduler(stop):
    while not stop.is_set():
        try:
            tick(datetime.now(timezone.utc))
        except Exception:
            logging.exception('Backup scheduler')
        stop.wait(30)


def manage(data):
    name=data.get('name')
    action=data['action']
    if not isinstance(name,str) or not re.fullmatch('[a-z][a-z0-9-]{0,29}',name):
        raise ValueError('实例名无效')
    if action=='clone':
        source=core.records()[name]
        dest=data.get('destination')
        mode=data.get('mode')
        if not isinstance(dest,str) or not re.fullmatch('[a-z][a-z0-9-]{0,29}',dest) or dest in core.records():
            raise ValueError('新实例名无效或已占用')
        if mode not in ('environment','full') or not data.get('project'):
            raise ValueError('克隆参数无效')
        args=['clone',name,dest,'--mode',mode,'--network',source['network']]
        if mode=='full':
            if data.get('confirm')!=name:
                raise ValueError('请确认复制个人数据')
            args.append('--include-private')
        upstream=ts.cli_args(data,source['network'])
        if upstream:
            args.extend(upstream)
        elif source['network']=='gateway':
            if ts.enabled(source) and data.get('upstream')!='socks5':
                raise ValueError('请指定目标网关类型')
            port=data.get('proxyPort')
            if type(port)!=int or not 1<=port<=65535:
                raise ValueError('目标代理端口无效')
            args.extend(['--proxy-port',str(port)])
        options=core.parser().parse_args(args)
        options.source,options.name=name,dest
        core.clone(options,data['project'])
        return
    if action not in MANAGEMENT or data.get('confirm')!=name:
        raise ValueError('需要确认实例名')
    with core.lock(core.STORE/name/'operation.lock'):
        c=core.records()[name]
        if (data.get('project')!=c['project'] or c.get('copy_pending') or
                bool(c.get('removed'))!=(action in ('recover','purge'))):
            raise ValueError('实例已更改，请刷新')
        if action in BACKUP_OPS:
            return backup_action(c,data)
        if action=='schedule':
            return set_schedule(c,data)
        if action=='probe':
            if core.status(c,core.services())!='running':
                raise ValueError('请先启动实例')
            return net.probe(c,data.get('publicIP') is True)
        if action=='purge':
            if data.get('erase') is not True:
                raise ValueError('请确认永久删除数据卷')
            return core.purge(c)
        if action=='recover':
            del c['removed']
        else:
            if core.services().get(c['project']):
                raise ValueError('请先停止实例')
            if action in ('tailscaleLogin','tailscaleCancel'):
                if not ts.enabled(c):
                    raise ValueError('请先配置 Tailscale 上游')
                return ts.login(c) if action=='tailscaleLogin' else ts.close_login(c['project'])
            if action=='software':
                return software.apply(c,data)
            if action=='image':
                return images.change(c,data)
            if action=='mount':
                return files.configure(c,data)
            if action=='network':
                with core.lock(core.HOME/'registry.lock'):
                    return net.configure(c,data)
            if action=='remove':
                if ts.enabled(c):
                    ts.close_login(c['project'])
                c['removed']=True
            else:
                changes=data.get('changes')
                if not isinstance(changes,dict) or not changes:
                    raise ValueError('没有变更')
                for field,value in changes.items():
                    if field not in core.FIELDS or not isinstance(value,str) or not 1<=len(value)<=80:
                        raise ValueError('配置字段无效')
                    group,key=field.split('.')
                    if (not isinstance(data.get('before'),dict) or
                            data['before'].get(field)!=c[group][key]):
                        raise ValueError('配置已更改，请重新打开详情')
                    c[group][key]=value
        core.save(c)


def command(data):
    name=data.get('name')
    action=data.get('action')
    if not isinstance(name,str) or not re.fullmatch('[a-z][a-z0-9-]{0,29}',name):
        raise ValueError('名称须以小写字母开头，限 30 位小写字母、数字或短横线')
    c=core.records().get(name)
    if action=='create':
        if c:
            raise ValueError('该实例已存在')
        template=data.get('template')
        mode=data.get('network')
        if template not in ('base','developer','ai','full') or mode not in ('direct','gateway'):
            raise ValueError('模板或网络模式无效')
        if core.template_path(template).exists():
            raise ValueError('同名自定义模板已存在，请通过 CLI 创建')
        args=['create',name,'--template',template,'--network',mode]
        upstream=ts.cli_args(data,mode)
        args.extend(upstream)
        for key in ('port','proxy-port','cpu','memory'):
            value=data.get(key)
            if key=='port' and type(value)==int and value==0:
                continue
            if key!='proxy-port' or (mode=='gateway' and not upstream):
                if type(value)!=int or not 1<=value<=65535:
                    raise ValueError('参数超出范围')
                if key=='port' and value<1024:
                    raise ValueError('桌面端口至少为 1024')
                if key in ('cpu','memory') and value>64:
                    raise ValueError('资源限制过大')
                args.extend(['--'+key,str(value)+('g' if key=='memory' else '')])
        return args+defaults.creation_args(data)
    if not c or c.get('removed') or c.get('copy_pending') or data.get('project')!=c['project']:
        raise ValueError('实例已更改，请刷新')
    if action not in ('start','stop','restart'):
        raise ValueError('不支持的操作')
    if action!='start' and data.get('confirm')!=name:
        raise ValueError('需要确认')
    return [action,name]


def display_config(c):
    desktop = c['desktop']
    return dict(timezone=desktop['timezone'], language=desktop['language'],
                scale=desktop['scale'],
                **{k:desktop[k] for k in core.GRAPHICS_DEFAULTS if k in desktop},
                proxy_port=c['proxy_port'] if c['network']=='gateway' and not ts.enabled(c) else None)


def overview(c):
    path=core.HOME/'runtime'/c['project']/'state.json'
    state=core.runtime(c) if path.is_file() else {}
    try:
        count=sum(1 for p in backup_root(c).glob('*') if re.fullmatch(BACKUP_ID,p.name)
                  and p.is_dir() and not p.is_symlink())
    except (ValueError,OSError):
        count=None
    return dict(image=state.get('image') if state.get('image_id') or core.has_started(c) else None,
                imageSource=c.get('image_source','local'),backupCount=count)


class Handler(BaseHTTPRequestHandler):
    def reply(self,status,obj,mime='application/json'):
        data=obj if isinstance(obj,bytes) else json.dumps(obj).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        self.wfile.write(data)

    def valid(self):
        return self.headers.get('Host')==self.server.authority

    def do_GET(self):
        if not self.valid():
            return self.reply(403,{})
        try:
            match=re.fullmatch(r'/api/backups/([a-z][a-z0-9-]{0,29})/(ac8-[a-z0-9-]+)(?:/('+BACKUP_ID+'))?',self.path)
            if match:
                name,project,ident=match.groups()
                c=core.records().get(name)
                if not c or c['project']!=project or c.get('removed') or c.get('copy_pending'):
                    return self.reply(404,{})
                if not ident:
                    return self.reply(200,history(c))
                if self.headers.get('Sec-Fetch-Site')!='same-origin':
                    return self.reply(403,{})
                with core.lock(core.STORE/name/'operation.lock'):
                    c=core.records().get(name)
                    if not c or c['project']!=project or c.get('removed'):
                        return self.reply(404,{})
                    path=backup_path(c,ident)
                    self.send_response(200)
                    self.send_header('Content-Type','application/x-tar')
                    self.send_header('Content-Disposition',f'attachment; filename="{name}-{ident}.tar"')
                    self.send_header('Cache-Control','no-store')
                    self.end_headers()
                    try:
                        with tarfile.open(fileobj=self.wfile,mode='w|') as bundle:
                            for part in PARTS:
                                bundle.add(path/part,arcname=ident+'/'+part,recursive=False)
                    except OSError:
                        self.close_connection=True
                    return
            if self.path=='/api/host':
                arch=sp.check_output(['docker','info','--format','{{.Architecture}}'],text=True,timeout=8).strip()
                return self.reply(200,dict(arch=arch.upper()))
            if self.path=='/api/defaults':
                return self.reply(200,dict(values=defaults.read(),factory=defaults.FACTORY))
            if self.path=='/api/profiles':
                return self.reply(200,sorted(p.stem for p in (core.HOME/'proxies').glob('*.json')
                                             if p.is_file() and not p.is_symlink()))
            if self.path=='/api/instances':
                live=core.services()
                with MUTEX:
                    busy=BUSY.copy()
                    stages={key:progress.snapshot() for key,progress in STAGES.items()}
                rows=[dict(name=c['name'],project=c['project'],network=c['network'],
                           port=c['port'],software=c.get('software','base'),resources=c['resources'],
                           config=display_config(c),net=net.settings(c),**stages.get(c['project'],dict(stage=None)),
                           schedule=c.get('schedule',{}),hasStarted=core.has_started(c),**overview(c),
                           state='busy' if c['name'] in busy else core.status(c,live))
                      for c in core.records().values() if not c.get('copy_pending')]
                return self.reply(200,rows)
            if self.path=='/api/stats':
                return self.reply(200,json.loads(cli('stats','--json')))
            files={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript'),
                   '/app.css':('app.css','text/css'),'/controls.css':('controls.css','text/css'),
                   '/controls.js':('controls.js','text/javascript'),
                   '/aicage.svg':('aicage.svg','image/svg+xml'),
                   '/aicage-dusk.svg':(core.ROOT/'desktop/root/usr/share/backgrounds/aicage-dusk.svg','image/svg+xml')}
            for script in ('configuration.js','management.js','storage.js'):
                files['/'+script]=(script,'text/javascript')
            if self.path in files:
                path,mime=files[self.path]
                return self.reply(200,(STATIC/path).read_bytes(),mime)
            if re.fullmatch(r'/icons/[a-z0-9-]+\.svg',self.path):
                path=STATIC/'node_modules/lucide-static'/self.path[1:]
                if path.is_file():
                    return self.reply(200,path.read_bytes(),'image/svg+xml')
            self.reply(404,{})
        except (OSError,ValueError,RuntimeError,sp.SubprocessError):
            self.reply(503,{'error':'读取失败，请检查 Docker 和实例配置'})

    def do_POST(self):
        if (not self.valid() or self.path!='/api/action' or
            self.headers.get('Origin')!='http://'+self.server.authority or
            self.headers.get('Content-Type')!='application/json' or self.headers.get('X-AICage')!='1'):
            return self.reply(403,{})
        try:
            size=int(self.headers.get('Content-Length','0'))
            upload=self.headers.get('X-Upload')=='1'
            if not 0<size<=(12*1024*1024 if upload else 16384):
                return self.reply(400,{})
            data=json.loads(self.rfile.read(size))
            if isinstance(data,dict) and data.get('action')=='defaults' and not upload:
                defaults.save(data.get('values'),data.get('before'))
                return self.reply(200,{'ok':True})
            if not isinstance(data,dict) or not isinstance(data.get('name'),str):
                return self.reply(400,{})
            if upload and data.get('action')!='upload':
                return self.reply(400,{})
            if data.get('action') in ('shares','browse','upload','download'):
                name=data['name']
                if not re.fullmatch('[a-z][a-z0-9-]{0,29}',name) or name not in core.records():
                    raise ValueError('实例无效')
                with core.lock(core.STORE/name/'operation.lock'):
                    c=core.records()[name]
                    if c.get('removed') or c.get('copy_pending') or c['project']!=data.get('project'):
                        raise ValueError('实例已更改')
                    result=files.shares(c) if data['action']=='shares' else files.transfer(c,data)
                return self.reply(200,{'ok':True,'result':result})
            if data.get('action') in ('logs','health','catalog','images','tailscaleStatus'):
                c=core.records().get(data['name'])
                if not c or c.get('removed') or c.get('copy_pending') or c['project']!=data.get('project'):
                    raise ValueError('实例已更改，请刷新')
                if data['action']=='tailscaleStatus':
                    if not ts.enabled(c):
                        raise ValueError('请先配置 Tailscale 上游')
                    return self.reply(200,{'ok':True,'result':ts.status(c)})
                if data['action']=='catalog':
                    return self.reply(200,{'ok':True,'result':software.catalog(c)})
                if data['action']=='images':
                    return self.reply(200,{'ok':True,'result':images.inventory(c)})
                result=diag.logs(c,data.get('service')) if data['action']=='logs' else diag.health(c)
                return self.reply(200,{'ok':True,'result':result})
            args=None if data.get('action') in MANAGEMENT else command(data)
            name=data['name']
            starting=args and args[0] in ('start','restart')
            with MUTEX:
                if name in BUSY:
                    raise ValueError('该实例正在处理其他请求')
                BUSY.add(name)
                if starting:
                    first='停止旧容器' if args[0]=='restart' else '检查启动配置'
                    progress=StartupProgress(data['project'],first)
                    STAGES[data['project']]=progress
            try:
                result=None
                if args is None:
                    result=manage(data)
                elif starting:
                    start_instance(progress,*args)
                    with MUTEX:
                        progress.record('等待桌面响应')
                    wait_desktop(core.records()[name]['port'])
                else:
                    cli(*args)
            finally:
                with MUTEX:
                    BUSY.discard(name)
                    if starting:
                        STAGES.pop(data['project'],None)
            self.reply(200,{'ok':True,'result':result})
        except (ValueError,RuntimeError) as exc:
            self.reply(400,{'error':str(exc)})
        except KeyError:
            self.reply(400,{'error':'实例不存在或时区无效'})
        except (OSError,sp.SubprocessError):
            self.reply(500,{'error':'操作失败'})


def serve(port):
    if not (STATIC/'node_modules/lucide-static/icons/monitor.svg').is_file():
        raise ValueError('Run npm ci --prefix console')
    with ThreadingHTTPServer(('127.0.0.1',port),Handler) as server:
        server.authority='127.0.0.1:'+str(server.server_port)
        print('http://'+server.authority,flush=True)
        stop=threading.Event()
        worker=threading.Thread(target=scheduler,args=(stop,))
        worker.start()
        try:
            server.serve_forever()
        finally:
            stop.set()
            worker.join()
