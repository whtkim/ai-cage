"""Fault injection for the two named V0.7 labs only, never the host proxy."""
import subprocess as sp
from urllib.request import urlopen

net = 'ac07-gateway-net-1'


def gateway(*args):
    sp.run(['docker','exec',net,*args],check=True)


def online(name, expected=True):
    result=sp.run(['docker','exec','-u','abc','ac07-'+name+'-desktop-1',
                   'curl','--noproxy','*','-fsS','--max-time','5','-o','/dev/null',
                   'https://1.1.1.1/'])
    if result.returncode not in ((0,) if expected else (7,28,35,52,56)):
        raise RuntimeError((name,expected,result.returncode))
    print('PASS',name,'online' if expected else 'blocked',flush=True)


def isolated():
    online('gateway',False)
    online('direct')
    with urlopen('http://127.0.0.1:15308/',timeout=4) as response:
        if response.status != 200:
            raise RuntimeError('Desktop unavailable')
    print('PASS local desktop',flush=True)


online('direct')
online('gateway')
gateway('nft','add','table','inet','ac07_test')
try:
    gateway('nft','add','chain','inet','ac07_test','wan',
            '{ type filter hook output priority 10; policy accept; }')
    gateway('nft','add','rule','inet','ac07_test','wan','meta','mark','77',
            'ct','direction','original','drop')
    isolated()
finally:
    gateway('nft','delete','table','inet','ac07_test')
online('gateway')
gateway('ip','route','del','default','dev','tun0','table','107')
try:
    isolated()
finally:
    gateway('ip','route','replace','default','dev','tun0','table','107')
online('gateway')
