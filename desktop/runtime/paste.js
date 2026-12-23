// Scoped to Selkies' clipboard policy and current session transport.
// Never poll the clipboard or paste stale content on permission failure.
let pasteTicket=0, pendingKey=null, ignoreVUp=false;
function reportPaste(message) {
    const tip=document.createElement('div');
    tip.textContent=message;
    tip.style.cssText='position:fixed;top:42px;left:50%;transform:translateX(-50%);padding:10px 16px;background:#17314b;color:white;border-radius:8px;z-index:2147483647;pointer-events:none';
    document.body.appendChild(tip);
    setTimeout(()=>tip.remove(),4200);
}
async function pasteFiles(files) {
    if (files.length>64 || files.reduce((sum,file)=>sum+file.size,0)>134217728)
        throw Error('Use the Files panel for large transfers');
    const folder='Paste-'+crypto.randomUUID();
    const names=new Set();
    for (const file of files) {
        if (!file.name || /[\\/\x00-\x1f]/.test(file.name) || ['.','..'].includes(file.name) || names.has(file.name))
            throw Error('Invalid or duplicate filename');
        names.add(file.name);
        const res=await fetch(new URL('api/upload',location.href),{
            method:'POST',redirect:'error',body:file,
            headers:{'Content-Type':'application/octet-stream','X-Upload-Path':encodeURIComponent(folder+'/'+file.name)}
        });
        if (!res.ok) throw Error('Upload failed: '+res.status);
    }
    reportPaste('✓ '+files.length+' → ~/Transfers/'+folder.slice(0,14)+'…');
}
async function forwardPaste(ticket,text,files,shift) {
    if(ticket!==pasteTicket || !r() || !i() || d())return;
    const image=files.length===1 && /^image\/(png|jpeg|webp)$/.test(files[0].type);
    if(files.length&&!image)return pasteFiles(files);
    if(image&&!o())throw Error('Image clipboard disabled');
    if(!image&&!text)return;
    const value=image?await files[0].arrayBuffer():text;
    const mime=image?files[0].type:'text/plain';
    let failed=false;
    await n(value,mime,(_,why)=>{if(why!=='clipboardSkipUnchanged')failed=true});
    if(failed) throw Error('Clipboard transfer failed');
    // The clipboard worker and input queue are independent.
    await new Promise(done=>setTimeout(done,image?125:45));
    if(ticket!==pasteTicket || !r() || !i() || d() || !document.hasFocus())return;
    const keys=shift?[65507,65505]:[65507];
    for(const key of keys) pasteSend('kd,'+key);
    pasteSend('kd,118');pasteSend('ku,118');
    for(const key of keys.reverse()) pasteSend('ku,'+key);
}
function b(ev) {
    if (!ev.isTrusted || ev.__selkiesClipReplay || !y(ev)) return;
    if(ev.type==='keyup' && ignoreVUp){ignoreVUp=false;ev.stopImmediatePropagation();return}
    if(ev.type!=='keydown'||ev.altKey||!(ev.metaKey||ev.ctrlKey)||ev.isComposing||d()||!r()||!i())return;
    ev.stopImmediatePropagation();
    ignoreVUp=true;
    if(ev.repeat){ev.preventDefault();return}
    const key={ticket:++pasteTicket,shift:ev.shiftKey};
    pendingKey=key;
    // Let the native paste event win, including Finder file lists.
    setTimeout(async()=>{
        if(pendingKey!==key)return;
        try {
            let text='',files=[];
            if(o() && navigator.clipboard.read){
                const items=await navigator.clipboard.read();
                for(const item of items) {
                    if(item.types.includes('image/png')){files.push(await item.getType('image/png'));break}
                    if(item.types.includes('text/plain'))text=await (await item.getType('text/plain')).text();
                }
            }else text=await navigator.clipboard.readText();
            if(pendingKey!==key)return;
            pendingKey=null;
            await forwardPaste(key.ticket,text,files,key.shift);
        }catch{if(pendingKey===key){pendingKey=null;reportPaste('Clipboard access unavailable')}}
    },120);
}
function S(ev) {
    if(!ev.isTrusted||!r()||!i()||d())return;
    const data=ev.clipboardData;
    if(!data)return;
    ev.preventDefault();ev.stopImmediatePropagation();
    const key=pendingKey||{ticket:++pasteTicket,shift:false};
    pendingKey=null;
    forwardPaste(key.ticket,data.getData('text/plain'),Array.from(data.files||[]),key.shift)
        .catch(err=>reportPaste(err.message));
}
