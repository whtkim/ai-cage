"""Instance-scoped network settings and fixed, opt-in connectivity probes."""
import ipaddress
import subprocess as sp
from scripts import instances as core, ts_gateway as ts


def settings(c):
    if ts.enabled(c):
        return dict(mode='gateway', upstream='tailscale', exitNode=c.get('exit_node'),
                    killSwitch=True, allowLAN=False)
    fields=dict(mode=c['network'], profile=c.get('proxy',''),
                host=c['proxy_host'], port=c['proxy_port'])
    if c['network']=='gateway':
        fields['upstream']='socks5'
    return fields


def configure(c, data):
    if data.get('before') != settings(c):
        raise ValueError('网络配置已更改，请重新打开')
    mode=data.get('mode')
    if mode not in ('direct','gateway'):
        raise ValueError('网络模式无效')
    if c['network']=='gateway' and mode=='direct' and data.get('allowDirect') is not True:
        raise ValueError('请确认停用网关保护')
    updated=dict(c,network=mode)
    updated.pop('proxy',None)
    updated.pop('upstream',None)
    updated.pop('exit_node',None)
    selected=ts.options(data,mode)
    if selected:
        updated.update(selected)
    elif mode=='gateway':
        if ts.enabled(c) and data.get('upstream')!='socks5':
            raise ValueError('请明确选择新的上游类型')
        profile=data.get('profile','')
        if not isinstance(profile,str):
            raise ValueError('代理配置无效')
        if profile:
            core.attach(updated,profile)
        else:
            host,port=data.get('host'),data.get('port')
            if not isinstance(host,str) or type(port)!=int or not 1<=port<=65535:
                raise ValueError('代理地址或端口无效')
            if host!='host.docker.internal':
                host=str(ipaddress.IPv4Address(host))
            updated.update(proxy_host=host,proxy_port=port)
    if ts.enabled(c) and not selected:
        ts.close_login(c['project'])
    core.save(updated)


def probe(c, public_ip=False):
    def run(service,*args):
        try:
            ids=sp.check_output(['docker','ps','-q','--filter','label=com.docker.compose.project='+c['project'],
                                 '--filter','label=com.docker.compose.service='+service],text=True,timeout=5).split()
            if len(ids)!=1:
                return ''
            user=['-u','abc'] if service=='desktop' else []
            return sp.check_output(['docker','exec',*user,ids[0],*args],text=True,
                                   stderr=sp.DEVNULL,timeout=12).strip()
        except sp.SubprocessError:
            return ''

    result={}
    if ts.enabled(c):
        result['exitNode']=ts.status(c)['ready']
        if not result['exitNode']:
            return result
    if c['network']=='gateway':
        chain=run('net','nft','list','chain','inet','cage','lockdown')
        route=run('net','ip','route','show','table','107')
        result['lockdown']='policy drop' in chain
        result['route']='default dev tun0' in route
        if not all(result.values()):
            return result
    result['dns']=bool(run('desktop','getent','ahostsv4','example.com'))
    curl=['curl','-q','-4','--noproxy','*','-fsS','--max-time','8']
    result['https']=run('desktop',*curl,'-o','/dev/null','-w','%{http_code}','https://example.com/')=='200'
    if public_ip:
        try:
            result['ip']=str(ipaddress.IPv4Address(run('desktop',*curl,'https://api.ipify.org')))
        except ValueError:
            result['ip']=None
    return result
