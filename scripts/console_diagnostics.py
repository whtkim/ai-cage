"""Local-only checks and bounded log snapshots for registered projects."""
import json
import re
import subprocess as sp
from http.client import HTTPConnection, HTTPException
from scripts import instances as core


def failure(stderr):
    text = stderr.lower()
    for matches, message in [
        (('tailscale login required',), '请先完成 Tailscale 登录和设备授权'),
        (('tailscale exit node required',), '请选择 Tailscale 出口节点'),
        (('tailscale exit node unavailable',), 'Tailscale 出口节点离线或未生效'),
        (('tailscale container unavailable',), 'Tailscale 容器不可用'),
        (('curl: (92)',), 'HTTP/2 下载中断，请检查网络后重试'),
        (('port reserved', 'port is already allocated', 'address already in use'), '桌面端口被占用，请检查端口冲突'),
        (('cannot connect to the docker', 'docker daemon'), '请检查 Docker 是否已启动'),
        (('no space left',), 'Docker 存储空间不足'),
        (('no such image', 'pull access denied'), '镜像缺失或拉取失败，请检查镜像配置'),
        (('missing managed volume',), '数据卷缺失，请检查卷或备份'),
        (('unhealthy',), '容器健康检查失败，请查看运行日志'),
        (('permission denied',), '权限不足，请检查挂载路径与 Docker 权限'),
    ]:
        if any(pattern in text for pattern in matches):
            return message
    return '操作失败，请检查实例配置和运行日志'


SENSITIVE = re.compile(r'(?i)authorization|cookie|password|passwd|secret|credential|token|api[_-]?key|bearer\s|://[^/\s]+@|sk-[\w-]{16,}|private key')


def docker(*args):
    return sp.check_output(['docker', *args], text=True, timeout=8, stderr=sp.STDOUT,
                           errors='replace').strip()


def logs(c, service):
    if service!='desktop' and not (service=='net' and c['network']=='gateway'):
        raise ValueError('日志服务无效')
    ids=docker('ps','-aq','--filter','label=com.docker.compose.project='+c['project'],
               '--filter','label=com.docker.compose.service='+service).split()
    if not ids:
        return []
    if len(ids)!=1:
        raise ValueError('检测到重复容器')
    raw=docker('logs','--timestamps','--tail','300',ids[0])
    return ['[敏感行已隐藏]' if SENSITIVE.search(line) else line[:1500]
            for line in raw.splitlines()[-300:]]


def health(c):
    state=core.runtime(c)
    result={}
    for role,title in [('home','个人目录卷'),('identity','身份卷')]:
        try:
            labels=json.loads(docker('volume','inspect','--format','{{json .Labels}}',state[role])) or {}
            ok=labels.get('io.aicage.project')==c['project'] and labels.get('io.aicage.role')==role
        except (sp.SubprocessError,ValueError):
            ok=False
        result[title]='正常' if ok else '归属异常或不可用'
    live=core.services()
    current=core.status(c,live)
    result['容器组']={'stopped':'已停止','running':'正常','partial':'服务不完整'}[current]
    if current=='running':
        conn=HTTPConnection('127.0.0.1',int(c['port']),timeout=3)
        try:
            conn.request('HEAD','/')
            result['桌面 HTTP']='正常' if conn.getresponse().status==200 else '响应异常'
        except (OSError,HTTPException):
            result['桌面 HTTP']='无响应'
        finally:
            conn.close()
        if c['network']=='gateway':
            if core.ts.enabled(c):
                result['Tailscale 出口']='正常' if core.ts.status(c)['ready'] else '未就绪'
            status=docker('ps','--filter','label=com.docker.compose.project='+c['project'],
                          '--filter','label=com.docker.compose.service=net','--format','{{.Status}}')
            result['网关健康检查']='正常' if '(healthy)' in status else '未就绪'
    return result
