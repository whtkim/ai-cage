"""Instance-specific Tailscale authentication, exit selection and readiness."""
import ipaddress
import json
import re
import subprocess as sp
import time

IMAGE = 'tailscale/tailscale:stable'
STATE = '/var/lib/tailscale'
SOCKET = '/tmp/tailscaled.sock'
RANGE = ipaddress.IPv4Network('100.64.0.0/10')


def address(value):
    if not isinstance(value, str):
        raise ValueError('Expected Tailscale IPv4 address')
    ip = ipaddress.IPv4Address(value)
    if ip not in RANGE or str(ip) == '100.100.100.100':
        raise ValueError('Expected Tailscale IPv4 address in 100.64.0.0/10')
    return str(ip)


def enabled(c):
    return c.get('upstream', 'socks5') == 'tailscale'


def validate(c):
    if c.get('upstream', 'socks5') not in ('tailscale', 'socks5'):
        raise ValueError('Unknown gateway upstream')
    if enabled(c):
        if c['network'] != 'gateway' or c.get('proxy'):
            raise ValueError('Tailscale requires an independent gateway without a proxy profile')
        if c.get('exit_node') is not None:
            address(c['exit_node'])
    elif 'exit_node' in c:
        raise ValueError('Exit node requires Tailscale')


def options(data, mode):
    upstream = data.get('upstream', 'socks5')
    node = data.get('exitNode')
    if upstream == 'socks5' and node is None:
        return {}
    if upstream != 'tailscale' or mode != 'gateway':
        raise ValueError('请选择独立网关和有效的上游类型')
    if data.get('allowLAN', False) is not False or data.get('killSwitch', True) is not True:
        raise ValueError('Tailscale 强制开启断网保护并禁用本地网络访问')
    if (data.get('profile') or data.get('proxy-port') or data.get('proxyPort') or
            data.get('host') or (data.get('port') and data.get('action') == 'network')):
        raise ValueError('Tailscale 不接受 SOCKS5 配置')
    return dict(upstream=upstream, exit_node=address(node) if node is not None else None)


def cli_args(data, mode):
    selected = options(data, mode)
    if not selected:
        return []
    node = selected['exit_node']
    return ['--upstream', 'tailscale'] + (['--exit-node', node] if node else [])


def summarize(raw, node=None, login=False):
    # Never return a raw netmap, device keys, or an unsolicited authorization URL.
    state = raw.get('BackendState', 'Unknown')
    connected = state == 'Running' and (raw.get('Self') or {}).get('Online') is True
    exit_status = raw.get('ExitNodeStatus') or {}
    nodes = []
    for peer in (raw.get('Peer') or {}).values():
        if not peer.get('ExitNodeOption') and not peer.get('ExitNode'):
            continue
        for value in peer.get('TailscaleIPs') or []:
            try:
                ip = address(value)
            except ValueError:
                continue
            name = peer.get('HostName') or peer.get('DNSName') or ip
            active = (peer.get('ExitNode') is True and
                      (not exit_status or (exit_status.get('ID') == peer.get('ID')
                                          and exit_status.get('Online') is True)))
            nodes.append(dict(name=name[:255], address=ip, online=peer.get('Online') is True,
                              active=active, selected=ip == node))
            break
    result = dict(state=state, connected=connected, exitNode=node,
                  ready=bool(connected and any(n['active'] and n['selected'] and n['online'] for n in nodes)),
                  nodes=sorted(nodes, key=lambda n: n['name'].lower()))
    url = raw.get('AuthURL')
    if login and not connected and isinstance(url, str) and re.fullmatch(
            r'https://login\.tailscale\.com/a/[a-zA-Z0-9_-]+', url):
        result['authURL'] = url
    return result


def docker(*args, timeout=10):
    try:
        return sp.check_output(['docker', *args], text=True, timeout=timeout, stderr=sp.DEVNULL).strip()
    except (OSError, sp.SubprocessError):
        raise RuntimeError('Tailscale 容器操作失败，请检查 Docker 和镜像') from None


def volume(project):
    return project + '-tailscale'


def ensure_volume(project):
    name = volume(project)
    docker('volume', 'create', '--label', 'io.aicage.project=' + project,
           '--label', 'io.aicage.role=tailscale', name)
    labels = json.loads(docker('volume', 'inspect', '--format', '{{json .Labels}}', name))
    if not labels or labels.get('io.aicage.project') != project or labels.get('io.aicage.role') != 'tailscale':
        raise ValueError('Tailscale state volume ownership mismatch')


def container(project, auth=False):
    filters = (['--filter', 'label=io.aicage.auth=' + project] if auth else
               ['--filter', 'label=com.docker.compose.project=' + project,
                '--filter', 'label=com.docker.compose.service=tailscale'])
    ids = docker('ps', '-q', *filters).split()
    if len(ids) > 1:
        raise ValueError('存在重复的 Tailscale 容器')
    return ids[0] if ids else None


def close_login(project):
    session = container(project, auth=True)
    if session:
        docker('stop', '--time', '5', session, timeout=12)


def read_status(cid, node, login=False):
    if not cid:
        return summarize({'BackendState': 'Stopped'}, node)
    try:
        raw = docker('exec', cid, 'tailscale', '--socket=' + SOCKET, 'status', '--json', timeout=5)
        return summarize(json.loads(raw), node, login)
    except (RuntimeError, ValueError):
        return summarize({'BackendState': 'Unavailable'}, node)


def status(c):
    cid = container(c['project']) or container(c['project'], auth=True)
    return read_status(cid, c.get('exit_node'))


def login(c):
    """Only the short lived enrollment container gets a login URL. No SOCKS listener."""
    project = c['project']
    cid = container(project, auth=True)
    if not cid:
        ensure_volume(project)
        cid = docker('run', '--rm', '-d', '--name', project + '-login',
                     '--label', 'io.aicage.auth=' + project, '--log-driver', 'none',
                     '-v', volume(project) + ':' + STATE,
                     '--entrypoint', '/usr/bin/timeout', IMAGE, '900',
                     '/usr/local/bin/tailscaled', '--tun=userspace-networking',
                     '--state='+STATE+'/tailscaled.state', '--socket='+SOCKET, timeout=180)
    requested = False
    for _ in range(30):
        result = read_status(cid, c.get('exit_node'), login=True)
        if result['connected'] or result.get('authURL') or result['state'] == 'NeedsMachineAuth':
            return result
        if not requested and result['state'] in ('NeedsLogin', 'Stopped'):
            docker('exec', '-d', cid, 'tailscale', '--socket='+SOCKET, 'up',
                   '--hostname='+project, '--reset', '--shields-up', '--accept-routes=false')
            requested = True
        time.sleep(.5)
    return result


def wait_ready(project, node):
    address(node)
    cid = container(project)
    if not cid:
        raise RuntimeError('Tailscale container unavailable')
    applied = False
    for _ in range(40):
        info = read_status(cid, node)
        if info['state'] in ('NeedsLogin', 'NeedsMachineAuth'):
            raise ValueError('Tailscale login required')
        if info['connected'] and not applied:
            # TS_AUTH_ONCE can reuse the previous preferences on an existing volume.
            if not any(n['selected'] and n['online'] for n in info['nodes']):
                time.sleep(.5)
                continue
            docker('exec', cid, 'tailscale', '--socket='+SOCKET, 'set',
                   '--exit-node='+node, '--exit-node-allow-lan-access=false',
                   '--accept-routes=false', '--shields-up')
            applied = True
        elif applied and info['ready']:
            return
        time.sleep(.5)
    raise ValueError('Tailscale exit node unavailable or not selected')
