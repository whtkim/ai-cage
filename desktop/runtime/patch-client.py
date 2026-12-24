"""Fail build on incompatible Selkies changes rather than patch an unknown client."""
from pathlib import Path
root=Path('/usr/share/selkies/web')
core=root/'selkies-core.js'
s=core.read_text()
# Keep stream geometry and input coordinates in the same XFCE scale.
# Browser UI and resolution change listeners need the native pixel ratio.
if 'window.devicePixelRatio' not in s:
    raise SystemExit('Unsupported Selkies display density')
s=s.replace('window.devicePixelRatio','aicageStreamScale')
s=s.replace('resolution: ${aicageStreamScale','resolution: ${window.devicePixelRatio')
s="""const aicageStreamScale = Number(document.querySelector('meta[name="aicage-scale"]')?.content) || window.devicePixelRatio || 1;
""" + s
start=s.index('function Kr({isChromium:e,clipboardSync:t,sendClipboardData:n')
end=s.index('function qr()',start)
part=s[start:end]
for anchor in ['function ee(){return e&&!_}', 'function S(e){if(h=performance.now()', 'function C(){window.addEventListener(`keydown`,b,!0)', 'function ne(){p=!1;', 'function re(){for(let e=f.length-1;', 'let f=[],p=!1,m=null,h=']:
    if part.count(anchor)!=1: raise SystemExit('Unsupported clipboard handler: '+anchor)
part=part.replace('Kr({isChromium:e','Kr({pasteSend,isChromium:e')
a=part.index('function b(e){if(e.__selkiesClipReplay')
b=part.index('function x(e){',a)
c=part.index('function S(e){if(h=performance.now()')
d=part.index('function C(){window.addEventListener',c)
part=part[:a]+Path('/tmp/paste.js').read_text()+part[b:c]+part[d:]
s=s[:start]+part+s[end:]
for fn,send in [('Vl','msg=>m.send(msg)'),('ui','msg=>k.sendDataChannelMessage(msg)')]:
    anchor='sendClipboardData:(e,t)=>'+fn+'(e,t),canSync:'
    if s.count(anchor)!=1: raise SystemExit('Unsupported Selkies transport: '+fn)
    s=s.replace(anchor,'pasteSend:'+send+',sendClipboardData:(e,t,n)=>'+fn+'(e,t,n),canSync:')
s=Path('/tmp/fullscreen.js').read_text()+'\n'+Path('/tmp/transfers.js').read_text()+'\n'+s
core.write_text(s)
for scale in (1,2):
    dest=Path('/opt/aicage/web-'+str(scale))/core.name
    if not dest.samefile(core): dest.write_bytes(core.read_bytes())
