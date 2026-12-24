"""Render a private Compose override for a single desktop project."""
import ipaddress
import json
from pathlib import Path

IMAGE = 'ghcr.io/sagernet/sing-box@sha256:2b3c5449f5cae0268a28853193f40ed8a7d8943c241bc47d1f3218cc9be914c7'


def port(value):
    if not value.isdecimal() or not 1 <= int(value) <= 65535:
        raise ValueError('Invalid TCP port')
    return int(value)


def settings(env):
    server = str(ipaddress.IPv4Address(env.get('DNS_DOH_SERVER','1.1.1.1')))
    outbound = dict(type='socks', tag='proxy', server='@UPSTREAM@',
                    server_port=port(env['PROXY_PORT']), version='5', routing_mark=77)
    user, pwd = env.get('PROXY_USERNAME',''), env.get('PROXY_PASSWORD','')
    if bool(user) != bool(pwd) or '@UPSTREAM@' in user+pwd:
        raise ValueError('Invalid proxy credentials')
    if user:
        outbound.update(username=user,password=pwd)
    return {
        'log': {'level':'warn'},
        'dns': {'servers':[dict(type='https',tag='remote',server=server,detour='proxy')],
                'strategy':'ipv4_only','final':'remote'},
        'inbounds':[dict(type='tun',interface_name='tun0',address=['198.18.0.1/30'],
                         stack='gvisor',auto_route=False)],
        'outbounds':[outbound],
        'route': {'rules':[{'port':53,'action':'hijack-dns'}],'final':'proxy'}
    }


def configure(cfg, env, directory):
    mode = env.get('NETWORK_MODE','direct')
    if mode not in ('direct','gateway'):
        raise ValueError('NETWORK_MODE must be direct or gateway')
    desktop = cfg['services']['desktop']
    ports = desktop['ports']
    seen = {int(ports[0]['published'])}
    for pair in filter(None,env.get('EXPOSE_PORTS','').split(',')):
        host, target = map(port,pair.strip().split(':'))
        if host in seen:
            raise ValueError('Duplicate host port')
        seen.add(host)
        ports.append(dict(target=target,published=str(host),protocol='tcp',host_ip='127.0.0.1'))
    if mode=='direct':
        return 'desktop'
    host = env.get('PROXY_HOST','host.docker.internal')
    if host != 'host.docker.internal':
        host = str(ipaddress.IPv4Address(host))
    if desktop['environment']['DNS_IPV4_ONLY']!='true':
        raise ValueError('Gateway requires DNS_IPV4_ONLY=true')
    data = settings(env)
    secret = directory/'gateway.json'
    if not secret.exists() or json.loads(secret.read_text()) != data:
        tmp = directory/'gateway.tmp'
        tmp.write_text(json.dumps(data))
        tmp.replace(secret)
    script = Path(__file__).with_name('gateway.sh').resolve()
    net = {key:desktop.pop(key) for key in ('hostname','ports','sysctls','networks')}
    net.update(image=IMAGE,entrypoint=['/bin/sh','/gateway.sh'],restart='no',
               labels={'io.aicage.config':str(secret.stat().st_mtime_ns)+'-'+str(script.stat().st_mtime_ns)},
               extra_hosts=['host.docker.internal:host-gateway'],cap_add=['NET_ADMIN'],
               devices=['/dev/net/tun:/dev/net/tun'],tmpfs=['/run'],
               environment=dict(PROXY_HOST=host,PROXY_PORT=env['PROXY_PORT']),
               volumes=[str(script)+':/gateway.sh:ro',str(secret)+':/settings.json:ro'],
               healthcheck=dict(test=['CMD-SHELL','nft list chain inet cage lockdown | grep -q "policy drop" && ip route show table 107 | grep -q tun0'],
                                interval='3s',timeout='2s',retries=10))
    cfg['services']['net']=net
    desktop.update(network_mode='service:net',restart='no',cap_drop=['NET_RAW'],
                   depends_on={'net':{'condition':'service_healthy'}})
    desktop['environment']['AC_DNS']='1.1.1.1'
    return 'net'
