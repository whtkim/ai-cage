function download(file,name){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(file)
  a.download=name
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
function archives(r){
  const off=r.state==='off',canCreate=r.started&&off
  const hint=!r.started?t('首次启动成功前跳过备份','Waiting for first successful start'):
    off?t('已停止','Stopped'):t('创建或恢复前请先停止实例','Stop to create or restore backups')
  const date=time=>time.toLocaleString(en?'en-US':'zh-CN',{timeZone:r.zone})

  const path='backups/'+r.name+'/'+r.id
  const events=(r.schedule?.events||[]).map(b=>esc(date(new Date(b.time))+' · '+local(b.message)))
  dialog(title('snap'),`<div id="plans">
    <div class="line"><p>${hint}</p>${viewButton('saveBackup',!canCreate)}</div>
    <label class="tick"><input name="auto" type="checkbox" ${r.auto?'checked':''}>${title('auto')}</label>
    <small>${esc(r.zone)} · ${t('停机时执行','While stopped')}</small>
    <fieldset><label>${title('at')}<input type="time" name="at" required value="${r.at}"></label>
    <label>${title('keep')}<input type="number" name="keep" required min="1" max="90" value="${r.keep}"></label></fieldset>
    <div class="line"><details ${r.schedule?.events?.[0]?.state==='error'?'open':''}><summary>${t('执行记录','Run history')}</summary><small>${events.join('<br>')||t('暂无记录','No runs')}</small></details>
    <button type="button" id="schedule" class="border">${title('save')}</button></div>
    <section>${`<p>${t('读取中…','Loading…')}</p>`}</section></div>`)

  const root=$('#plans'),form=modal.querySelector('form'),list=root.querySelector('section')
  async function load(){
    const entries=await request(path)
    list.innerHTML=entries.map((b,i)=>entryRow((b.auto_day?t('自动','Auto'):t('手动','Manual'))+' · '+date(new Date(b.created))+' · '+
      (b.size<1048576?(b.size/1024).toFixed(1)+' KiB':(b.size/1048576).toFixed(1)+' MiB'),esc(b.id),
      viewButton('downloadBackup',false,i)+viewButton('restoreBackup',!off,i)+viewButton('deleteBackup',false,i))).join('')||`<p>${t('暂无备份','No backups')}</p>`
    root.onclick=e=>{
      const button=e.target.closest('[data-act]')
      if(!button)return
      const {act,id}=button.dataset,b=entries[id]
      if(act==='downloadBackup'){
        const a=document.createElement('a')
        a.href='/api/'+path+'/'+b.id
        a.download=''
        return a.click()
      }
      const restoring=act==='restoreBackup',creating=act==='saveBackup'
      const message=creating?t('备份包含个人目录和身份数据，可能含登录凭据。','Home and identity data may contain credentials.'):
        restoring?t('恢复个人目录与身份数据，实例保持停止。建议先备份当前状态。','Restore home and identity data and stay stopped. Back up first.'):t('备份将被永久删除。','Permanently delete this backup.')
      confirmAction(act,creating?r.name:r.name+' · '+b.id,message,()=>busy(async()=>{
        await api(r,creating?'backup':restoring?'restore':'deleteBackup',creating?{}:{backup:b.id,check:b.id.slice(-8)})
        await refresh()
        await load()
        root.querySelector('p').textContent=title(act)+' · '+t('已完成','Done')
      }),creating?null:b.id.slice(-8))
    }
  }
  const save=$('#schedule')
  form.oninput=()=>{save.textContent=title('save')}
  save.onclick=()=>{
    if(!form.reportValidity())return
    const fields=form.elements
    const enabled=fields.auto.checked,keep=Number(fields.keep.value),at=fields.at.value
    const apply=()=>busy(async()=>{
      await api(r,'schedule',{enabled,keep,at})
      await refresh()
      r=byId(r.id)||r
      save.textContent=t('已保存','Saved')
    })
    if(enabled&&(!r.auto||keep<r.keep))confirmAction('save',r.name,t('自动备份成功后保留最近 '+keep+' 份，手动备份不受影响。','Keep the last '+keep+' successful automatic backups. Manual backups are unaffected.'),apply)
    else apply()
  }
  busy(load)
}

function files(r){
  let dirs=[],folders=[],current,path=[]
  const editable=r.state==='off'
  dialog(title('files'),`<div id="mount"></div>
    <div class="fileManager">
      <div class="fileNav"><small></small><div id="dirs"></div></div>
      <div class="filePane" id="browser"></div>
    </div>
    <input type="file" id="pick" hidden>
    <div class="fileFooter"><small id="fileCount"></small><small>${t('单文件上限 8 MiB','8 MiB per file')}</small></div>`)
  const error=modal.querySelector('[role="alert"]')

  const browser=$('#browser')
  const transfer=(action,extra={})=>api(r,action,{alias:current.alias,folder:current.folder,parts:path,...extra})
  async function load(alias=current?.alias){
    const data=await api(r,'shares')
    dirs=Object.entries(data.mounts).map(([alias,v])=>({alias,folder:v.folder,writable:v.mode==='rw'}))
    current=dirs.find(d=>d.alias===alias)||dirs[0]
    if(current?.alias!==alias)path=[]
    folders=data.folders
    $('.fileNav small').textContent=data.root
    await draw()
  }
  async function draw(){
    browser.replaceChildren()
    const available=folders.filter(k=>!dirs.some(d=>d.folder===k))
    $('#mount').innerHTML=editable&&available.length?`
      <select id="folder" aria-label="${t('共享目录','Shared folder')}">${available.map(k=>`<option>${esc(k)}</option>`).join('')}</select>
      <input id="alias" maxlength="40" aria-label="${t('挂载名称','Mount name')}" placeholder="${t('挂载名称','Mount name')}">${tool('mount','',true,'border')}`:''
    mountPickers($('#mount'))
    $('#dirs').innerHTML=dirs.map((d,i)=>`<div>
      <button type="button" aria-pressed="${d===current}" data-dir="${i}" title="${esc(d.folder)} → /mnt/${d.alias}">${icon(d===current?'folder-open':'folder')}<span>${d.alias}</span></button>
      ${editable&&d.alias!=='reference'?tool(d.writable?'lock':'unlock',i):''}${editable?tool('unmount',i):''}</div>`).join('')

    $('#fileCount').textContent=''
    if(!current){browser.innerHTML=`<p>${t('暂无共享目录','No mounted folders')}</p>`;return}
    const items=await transfer('browse')
    $('#fileCount').textContent=current.folder+' · '+items.length+t(' 项',items.length===1?' item':' items')
    browser.innerHTML=`<div class="fileHead">${viewButton('up',!path.length)}<b>/mnt/${esc([current.alias,...path].join('/'))}</b>
      <span class="access ${current.writable?'writable':''}">${current.alias==='reference'?t('固定只读','Read only'):title(current.writable?'rw':'ro')}</span>
      ${tool('refresh')}${current.writable?tool('upload'):''}</div>`
    if(!items.length)browser.insertAdjacentHTML('beforeend',`<p>${t('空文件夹','Empty folder')}</p>`)
    for(const file of items){
      const row=document.createElement('div')
      row.className='fileEntry'
      if(file.folder){
        row.innerHTML=`<button type="button">${icon('folder-open')}${esc(file.name)}</button>`
        row.firstChild.onclick=()=>{path.push(file.name);busy(draw)}
      }else{
        row.innerHTML=`<span>${icon('file-text')}<span></span></span><small>${file.size<1024?file.size+' B':(file.size/1024).toFixed(1)+' KiB'}</small>${tool('download')}`
        row.querySelector('span span').textContent=file.name
        const button=row.querySelector('button')
        button.disabled=file.size>8388608
        if(button.disabled)button.setAttribute('aria-label',t('超过 8 MiB','Over 8 MiB'))
        button.onclick=()=>busy(async()=>{
          const raw=atob(await transfer('download',{filename:file.name}))
          download(new Blob([Uint8Array.from(raw,c=>c.charCodeAt(0))]),file.name)
        })
      }
      browser.append(row)
    }
    browser.querySelector('[data-act=up]').onclick=()=>{path.pop();busy(draw)}
    browser.querySelector('[data-act=refresh]').onclick=()=>busy(()=>load())
    if(current.writable)browser.querySelector('[data-act=upload]').onclick=()=>$('#pick').click()
  }
  function open(dir){
    current=dir
    path=[]
    busy(draw)
  }
  $('#mount').onclick=e=>{
    if(!editable||!e.target.closest('[data-act=mount]'))return
    const alias=$('#alias').value
    if(!/^[a-z][a-z0-9_]{0,39}$/.test(alias)||dirs.some(d=>d.alias===alias)){
      error.textContent=t('挂载名称重复或无效。使用小写字母开头，仅限小写字母、数字和下划线。','Use a unique name starting with a lowercase letter. Use lowercase letters, numbers or underscores.')
      return
    }
    change('add',{alias,folder:$('#folder').value})
  }
  function change(operation,d,mode){
    busy(async()=>{
      await api(r,'mount',{operation,alias:d.alias,folder:d.folder,mode,before:d.writable?'rw':'ro',allowWrite:mode==='rw'})
      path=[]
      await load(d.alias)
    })
  }
  $('#dirs').onclick=e=>{
    const b=e.target.closest('button')
    if(!b)return
    const {dir,id,act}=b.dataset
    if(dir!==undefined)return open(dirs[dir])
    if(!editable)return
    const target=dirs[id]
    if(act==='unmount'){
      confirmAction(act,'/mnt/'+target.alias,t('保留宿主目录和文件。','Host files are preserved.'),()=>{
        change('remove',target)
      })
    }else if(target.alias!=='reference'){
      if(act==='unlock')confirmAction(act,target.folder,t('允许桌面修改共享文件？','Allow changes to shared files?'),()=>{
        change('mode',target,'rw')
      })
      else{change('mode',target,'ro')}
    }
  }
  $('#pick').onchange=e=>{
    const file=e.target.files[0]
    e.target.value=''
    if(!file||!current?.writable)return
    if(file.size>8388608){error.textContent=t('文件超过 8 MiB','File exceeds 8 MiB');return}

    busy(async()=>{
      const bytes=new Uint8Array(await file.arrayBuffer())
      let raw=''
      for(let i=0;i<bytes.length;i+=32768)raw+=String.fromCharCode(...bytes.subarray(i,i+32768))
      await transfer('upload',{filename:file.name,content:btoa(raw)})
      await draw()
    })
  }
  busy(()=>load())
}
