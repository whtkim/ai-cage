"""Registry-local defaults for new console desktops."""
import json
import os
import re
import tempfile
from zoneinfo import ZoneInfo
from scripts import instances as core


FACTORY = dict(template='base', network='direct', cpu=2, memory=4, shm=1,
               language='en_US.UTF-8', timezone='Asia/Shanghai', scale='2',
               enabled=False, at='02:00', keep=7)
FACTORY['proxy-port'] = 10808
FACTORY['imageSource'] = 'ghcr'
FACTORY.update(core.GRAPHICS_DEFAULTS)


def validate(values):
    if not isinstance(values, dict) or set(values) != set(FACTORY):
        raise ValueError('默认配置字段不完整或无效')
    for key, maximum in [('cpu',64), ('memory',64), ('shm',64), ('proxy-port',65535), ('keep',90)]:
        if type(values[key]) is not int or not 1 <= values[key] <= maximum:
            raise ValueError('资源、代理端口或保留份数超出范围')
    if (values['imageSource'] not in ('local','native','ghcr') or
            values['template'] not in ('base','developer','ai','full') or
            values['network'] not in ('direct','gateway') or
            values['language'] not in ('en_US.UTF-8','zh_CN.UTF-8') or
            values['scale'] not in ('1','2')):
        raise ValueError('模板、网络、语言或缩放无效')
    if (type(values['enabled']) is not bool or not isinstance(values['at'],str)
            or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',values['at'])):
        raise ValueError('备份计划无效')
    core.validate_graphics(values)
    zone = values['timezone']
    if not isinstance(zone,str) or not 1 <= len(zone) <= 80:
        raise ValueError('时区无效')
    try:
        ZoneInfo(zone)
    except (KeyError,ValueError):
        raise ValueError('时区无效') from None
    return values


def read():
    path = core.HOME/'console-defaults.json'
    if not path.exists():
        return FACTORY.copy()
    values = json.loads(path.read_text())
    if isinstance(values, dict):
        values.setdefault('imageSource', 'local')
        for key,value in core.GRAPHICS_DEFAULTS.items():
            values.setdefault(key,value)
    return validate(values)


def save(values, before):
    validate(values)
    with core.lock(core.HOME/'registry.lock'):
        if before != read():
            raise ValueError('其他窗口已更改设置，请重新打开')
        with tempfile.NamedTemporaryFile(mode='w',dir=core.HOME,delete=False) as tmp:
            json.dump(values,tmp,indent=2)
        os.replace(tmp.name,core.HOME/'console-defaults.json')


def creation_args(data):
    values = validate({k:data.get(k, v) for k,v in FACTORY.items()})
    return ['--image-source',values['imageSource'],'--language',values['language'],'--timezone',values['timezone'],
            '--scale',values['scale'],'--shm-size',str(values['shm'])+'g',
            '--graphics',values['graphics'],'--threads',values['threads'],'--fps',values['fps'],
            '--initial-plan',json.dumps({k:values[k] for k in ('enabled','at','keep')})]
