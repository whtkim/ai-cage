// Render the launcher at 4x; antialias its rounded corners by coverage.
const fs = require('node:fs'), z = require('node:zlib')
const u = n => { const b=Buffer.alloc(4); b.writeUInt32BE(n>>>0); return b }
function chunk(id,bytes) {
  const data=Buffer.concat([Buffer.from(id),bytes])
  let c=-1
  for(const byte of data) {
    c ^= byte
    for(let i=0;i<8;i++) c=(c>>>1)^((c&1)?0xedb88320:0)
  }
  return Buffer.concat([u(bytes.length),data,u(~c)])
}
const n=64, raw=Buffer.alloc(n*(4*n+1))
for(let y=0;y<n;y++) for(let x=0;x<n;x++) {
  const diamond=x>=32 && y<32
  let alpha=0
  for(let a=0;a<4;a++) for(let b=0;b<4;b++) {
    let dx=x%32+(a+.5)/4-16,dy=y%32+(b+.5)/4-16
    if(diamond) [dx,dy]=[(dx+dy)/Math.SQRT2,(dx-dy)/Math.SQRT2]
    const h=diamond?6:7
    if(Math.hypot(Math.max(0,Math.abs(dx)-h),Math.max(0,Math.abs(dy)-h))<=5) alpha++
  }
  raw.set([...(diamond?[104,232,216]:[237,247,255]), Math.round(255*alpha/16)],y*(4*n+1)+1+x*4)
}
fs.writeFileSync('desktop/root/usr/local/share/aicage/apps.png',Buffer.concat([
  Buffer.from([137,80,78,71,13,10,26,10]),
  chunk('IHDR',Buffer.concat([u(n),u(n),Buffer.from([8,6,0,0,0])])),
  chunk('IDAT',z.deflateSync(raw)),chunk('IEND',Buffer.alloc(0))]))
