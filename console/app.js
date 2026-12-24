const $ = id => document.getElementById(id)
const form=$('create'), modal=form.closest('dialog'), pending=new Set()
const details=$('details')
const operation=$('operation')
const trash=el('button','','回收站')
trash.value='removed'
$('tabs').append(trash)
$('back').onclick=()=>operation.close()
const titles={edit:'编辑配置',clone:'克隆',remove:'移入回收站',recover:'恢复',purge:'永久删除'}
Object.assign(titles,{backup:'创建备份',restore:'恢复备份',deleteBackup:'删除备份'})
const historyModal=$('history')
$('closeHistory').onclick=()=>historyModal.close()
async function backups(r){
  const path='backups/'+r.name+'/'+r.project
  const list=$('archives')
  historyModal.dataset.project=r.project
  $('historyTitle').textContent='备份 · '+r.name
  const plan=r.schedule||{}
  $('enabled').checked=!!plan.enabled
  $('at').value=plan.at||'02:00'
  $('keep').value=plan.keep||7
  $('zone').textContent=r.config.timezone+' · 停机时执行'
  $('planResult').textContent=''
  $('events').replaceChildren()
  $('runs').open=plan.events?.[0]?.state==='error'
  for(const event of plan.events||[]){
    $('events').append(el('small',event.state==='error'?'danger':'',
      new Date(event.time).toLocaleString('zh-CN',{timeZone:r.config.timezone})+' · '+event.message))
  }
  if(!plan.events?.length)$('events').textContent='暂无记录'
  $('schedule').onsubmit=async e=>{
    e.preventDefault()
    const btn=e.target.querySelector('button')
    const enabled=$('enabled').checked,keep=Number($('keep').value)
    if(enabled&&(!plan.enabled||keep<plan.keep)&&!confirm('新备份成功后仅保留最近 '+keep+' 份自动备份，手动备份不受影响。'))return
    btn.disabled=true
    try{
      await postAction({action:'schedule',name:r.name,project:r.project,confirm:r.name,enabled,keep,at:$('at').value})
      await refresh()
      Object.assign(plan,{enabled,keep,at:$('at').value})
      $('planResult').textContent=enabled?'计划已保存':'自动备份已关闭'
    }catch(err){$('planResult').textContent=err.message}
    finally{btn.disabled=false}
  }
  $('snapshot').disabled=r.state!=='stopped'
  $('offline').textContent=r.state==='stopped'?'已停止':'创建或恢复前请先停止实例'
  $('snapshot').onclick=()=>configure(r,'backup')
  list.textContent='读取中…'
  if(!historyModal.open)historyModal.showModal()
  try{
    const entries=await request(path)
    if(historyModal.dataset.project!==r.project)return
    list.textContent=entries.length?'':'暂无备份'
    for(const item of entries){
      const row=el('div','archive')
      const size=item.size<1048576?(item.size/1024).toFixed(1)+' KiB':(item.size/1048576).toFixed(1)+' MiB'
      const actions=el('div','actions')
      const download=el('a')
      download.href='/api/'+path+'/'+item.id
      download.download=''
      download.title='下载备份'
      download.setAttribute('aria-label',download.title)
      download.append(icon('download'))
      actions.append(download)
      for(const [action,img] of [['restore','history'],['deleteBackup','trash-2']]){
        const btn=el('button',action==='deleteBackup'?'danger':'')
        btn.title=titles[action]
        btn.setAttribute('aria-label',btn.title)
        btn.append(icon(img))
        btn.disabled=action==='restore'&&r.state!=='stopped'
        btn.onclick=()=>configure(r,action,item.id)
        actions.append(btn)
      }
      row.append(pair((item.auto_day?'自动':'手动')+' · '+new Date(item.created).toLocaleString('zh-CN',{timeZone:r.config.timezone})+' · '+size,item.id),actions)
      list.append(row)
    }
  }catch(err){list.textContent=err.message}
}
Object.assign(titles,{network:'网络设置',probe:'网络检测'})
function configure(r,action,backup){
  const inputs=$('inputs'), diff=$('diff'), apply=$('apply')
  const data={name:r.name,project:r.project,action,confirm:r.name}
  inputs.replaceChildren()
  $('opTitle').textContent=titles[action]+' · '+r.name
  diff.textContent=$('opError').textContent=''
  apply.classList.toggle('danger',['purge','deleteBackup'].includes(action))
  apply.textContent=titles[action]
  apply.disabled=false
  function field(title,key,value='',options){
    const label=el('label','',title)
    const input=el(options?'select':'input')
    if(options)for(const [v,text] of Object.entries(options))input.add(new Option(text,v))
    input.name=key
    input.required=true
    input.value=value
    label.append(input)
    inputs.append(label)
    return input
  }
  let check
  inputs.oninput=null
  function toggle(text,key){
    const input=field(text,key)
    input.type='checkbox'
    input.required=false
    input.parentElement.className='toggle'
    return input
  }
  if(action==='network'){
    data.before=r.net
    const mode=field('网络模式','mode',r.net.mode,{direct:'直连',gateway:'独立网关'})
    const profile=field('SOCKS5 代理','profile','',{'':'手动配置'})
    profile.required=false
    if(r.net.profile)profile.add(new Option(r.net.profile,r.net.profile,true,true))
    request('profiles').then(names=>{
      for(const name of names)if(name!==r.net.profile)profile.add(new Option(name,name))
    }).catch(()=>{$('opError').textContent='代理列表读取失败'})
    const host=field('代理地址','host',r.net.host)
    const port=field('端口','port',r.net.port)
    port.type='number'
    port.min=1
    port.max=65535
    const allow=toggle('确认关闭网关断网保护并使用直连','allowDirect')
    inputs.oninput=()=>{
      const direct=mode.value==='direct'
      profile.disabled=profile.parentElement.hidden=direct
      for(const input of [host,port])input.disabled=input.parentElement.hidden=direct||!!profile.value
      allow.required=direct&&r.network==='gateway'
      allow.disabled=allow.parentElement.hidden=!allow.required
      if(allow.disabled)allow.checked=false
      diff.textContent='下次启动生效'
    }
    inputs.oninput()
    apply.textContent='保存'
  }else if(action==='probe'){
    toggle('查询出口 IPv4（api.ipify.org）','publicIP')
    diff.textContent='检测目标：example.com'
    apply.textContent='开始检测'
  }else if(action==='edit'){
    const fields=[
      ['CPU 核数','resources.cpu'],['内存（如 4g）','resources.memory'],
      ['共享内存（如 512m）','resources.shm_size'],['时区','desktop.timezone'],
      ['语言','desktop.language',{'zh_CN.UTF-8':'简体中文','en_US.UTF-8':'英语'}],
      ['缩放','desktop.scale',{'1':'1×','2':'2×'}]
    ]
    const controls=fields.map(([title,key,options])=>{
      const [group,k]=key.split('.')
      const old=(group==='resources'?r.resources:r.config)[k]
      return {title,key,old,input:field(title,key,old,options)}
    })
    inputs.oninput=()=>{
      data.changes={}
      data.before={}
      const lines=[]
      for(const {title,key,old,input} of controls){
        const value=input.value.trim()
        if(value===old)continue
        data.changes[key]=value
        data.before[key]=old
        lines.push(title+'：'+old+' → '+value)
      }
      apply.disabled=!lines.length
      diff.textContent=[...lines,'下次启动时生效，不会自动启动。'].join('\n')
    }
    inputs.oninput()
  }else{
    inputs.oninput=null
    if(backup){
      data.backup=backup
      check=field('输入备份编号末八位：'+backup.slice(-8),'check')
      diff.textContent=backup+'\n'+(action==='restore'?'将切换到备份中的个人目录和身份数据。建议先备份当前状态。':'此备份将被永久删除。')
    }else if(action==='backup'){
      diff.textContent='备份包含个人目录和身份数据，可能含有登录凭据。'
    }else if(action==='clone'){
      const dest=field('新实例名','destination')
      dest.pattern='[a-z][a-z0-9-]{0,29}'
      const mode=field('复制范围','mode','environment',{environment:'仅环境',full:'环境与个人目录'})
      mode.options[1].disabled=r.state!=='stopped'
      if(r.network==='gateway')field('目标 SOCKS5 端口','proxyPort')
      check=field('输入源实例名确认复制','confirm')
      mode.onchange=()=>{
        const full=mode.value==='full'
        check.disabled=check.parentElement.hidden=!full
        diff.textContent=full?'个人目录可能包含登录信息、密钥和私人文件。':'自动分配新端口，不复制个人文件。完整复制需先停止源实例。'
      }
      mode.onchange()
    }else if(action==='purge'){
      check=field('输入实例名确认永久删除','confirm')
      data.erase=true
      diff.textContent='将删除实例及个人目录、身份数据卷，操作不可撤销。已有备份保留。'
    }else diff.textContent=action==='remove'?'保留数据卷和配置，可从回收站恢复。':'恢复后实例保持停止状态。'
  }
  $('opForm').onsubmit=async e=>{
    e.preventDefault()
    if(check&&!check.disabled&&check.value!==(backup?backup.slice(-8):r.name)){
      $('opError').textContent=backup?'备份编号不匹配':'实例名不匹配'
      return
    }
    const values=Object.fromEntries(new FormData(e.target))
    if(action==='network')Object.assign(data,{mode:values.mode,profile:values.profile||'',host:values.host,
      port:Number(values.port),allowDirect:e.target.elements.allowDirect.checked})
    if(action==='probe')data.publicIP=e.target.elements.publicIP.checked
    if(backup)data.check=values.check
    if(action==='clone'){
      data.destination=values.destination
      data.mode=values.mode
      data.proxyPort=Number(values.proxyPort)
    }
    apply.disabled=$('back').disabled=true
    operation.oncancel=e=>e.preventDefault()
    $('opError').textContent='处理中…'
    try{
      const response=await postAction(data)
      if(action==='probe'){
        const keys={lockdown:'默认丢弃规则',route:'网关路由',dns:'IPv4 DNS',https:'HTTPS',ip:'出口 IPv4'}
        diff.textContent=Object.entries(response.result).map(([k,v])=>keys[k]+'：'+(k==='ip'?v||'查询失败':v?'通过':'失败')).join('\n')
        $('opError').textContent=''
        return
      }
      operation.close()
      if(historyModal.open){
        $('notice').textContent=r.name+' · '+titles[action]+'成功'
        await backups(r)
        return
      }
      details.close()
      if(action==='clone'||action==='recover'){filter='';$('search').value=''}
      $('notice').textContent=(data.destination||r.name)+' · '+titles[action]+'成功'
      await refresh()
    }catch(err){$('opError').textContent=err.message}
    finally{operation.oncancel=null;apply.disabled=$('back').disabled=false}
  }
  operation.showModal()
}
$('closeDetails').onclick=()=>details.close()
function diagnostics(r){
  const box=$('diagnostics'), source=$('logSource'), query=$('logQuery'), panel=$('logText')
  const pause=$('pauseLog'), save=$('exportLog'), health=$('checkHealth')
  let lines=[], visible=[], paused=false, timer, sequence=0, active=true
  const call=action=>postAction({action,name:r.name,project:r.project,service:source.value})
  $('diagTitle').textContent='运行日志 · '+r.name
  source.replaceChildren(new Option('桌面','desktop'))
  if(r.network==='gateway')source.add(new Option('网关','net'))
  query.value=panel.textContent=$('logTotal').textContent=$('report').textContent=''
  save.disabled=true
  health.disabled=false
  function draw(){
    const term=query.value.trim().toLowerCase()
    visible=lines.filter(line=>line.toLowerCase().includes(term))
    const follow=panel.scrollHeight-panel.scrollTop-panel.clientHeight<30
    panel.textContent=visible.join('\n')||(lines.length?'没有匹配的日志':'暂无容器日志')
    if(follow)panel.scrollTop=panel.scrollHeight
    $('logTotal').textContent=(paused?'已暂停':'自动刷新')+' · '+visible.length+' / '+lines.length+' 行'
    save.disabled=!visible.length
  }
  async function update(){
    clearTimeout(timer)
    const id=++sequence
    try{
      const response=await call('logs')
      if(!active||id!==sequence)return
      lines=response.result
      draw()
    }catch(e){
      if(active&&id===sequence)$('logTotal').textContent='读取失败：'+e.message
    }finally{
      if(active&&!paused&&id===sequence)timer=setTimeout(update,3000)
    }
  }
  function syncPause(){
    pause.title=paused?'继续刷新':'暂停刷新'
    pause.setAttribute('aria-label',pause.title)
    pause.replaceChildren(icon(paused?'play':'pause'))
  }
  pause.onclick=()=>{
    paused=!paused
    clearTimeout(timer)
    sequence++
    syncPause()
    draw()
    if(!paused)update()
  }
  source.onchange=()=>{lines=[];draw();update()}
  query.oninput=draw
  save.onclick=()=>{
    const link=el('a')
    link.download=r.name+'-'+source.value+'.log'
    link.href=URL.createObjectURL(new Blob([visible.join('\n')+'\n'],{type:'text/plain;charset=utf-8'}))
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),1000)
  }
  health.onclick=async()=>{
    health.disabled=true
    const report=$('report')
    report.textContent='检查中…'
    try{
      const response=await call('health')
      if(!active)return
      report.replaceChildren()
      for(const [title,value] of Object.entries(response.result))
        report.append(el('span',value==='正常'?'running':value==='已停止'?'stopped':'danger',title+'：'+value))
    }catch(e){if(active)report.textContent=e.message}
    finally{if(active)health.disabled=false}
  }
  $('closeDiag').onclick=()=>box.close()
  box.onclose=()=>{active=false;clearTimeout(timer)}
  syncPause()
  box.showModal()
  update()
}
async function openFiles(r){
  const box=$('files'),form=$('mountForm'),folder=$('hostFolder'),status=$('fileStatus')
  const editable=r.state==='stopped'
  let mounts={},alias='',parts=[],serial=0
  const api=async(action,extra={})=>{
    const headers={'Content-Type':'application/json','X-AICage':'1'}
    if(action==='upload')headers['X-Upload']='1'
    const body=JSON.stringify({name:r.name,project:r.project,action,alias,folder:mounts[alias]?.folder,parts,...extra})
    return (await request('action',{method:'POST',headers,body})).result
  }
  function tool(title,symbol,handler){
    const b=el('button')
    b.append(icon(symbol))
    b.title=title
    b.setAttribute('aria-label',title)
    b.onclick=handler
    return b
  }
  function error(e){status.className='danger';status.textContent=e.message}
  async function browse(){
    const id=++serial
    $('entries').replaceChildren()
    $('fileBar').hidden=!alias
    status.className=''
    status.textContent=alias?'读取中…':'暂无共享目录'
    if(!alias)return
    $('filePath').textContent=['/mnt',alias,...parts].join('/')
    $('parentDir').disabled=!parts.length
    $('upload').disabled=mounts[alias].mode!=='rw'
    try{
      const rows=await api('browse')
      if(id!==serial)return
      status.textContent=rows.length+' 项'
      for(const item of rows){
        const row=el('div','fileRow')
        if(item.folder){
          const open=el('button')
          open.append(icon('folder'),item.name)
          open.onclick=()=>{parts.push(item.name);browse()}
          row.append(open)
        }else{
          const download=tool('下载 '+item.name,'download',async()=>{
            try{
              const raw=atob(await api('download',{filename:item.name}))
              const a=el('a')
              a.href=URL.createObjectURL(new Blob([Uint8Array.from(raw,c=>c.charCodeAt(0))]))
              a.download=item.name
              a.click()
              setTimeout(()=>URL.revokeObjectURL(a.href),1000)
            }catch(e){error(e)}
          })
          download.disabled=item.size>8388608
          if(download.disabled)download.title='超过 8 MiB'
          const size=item.size<1024?item.size+' B':(item.size/1024).toFixed(1)+' KiB'
          row.append(el('span','',item.name),el('small','',size),download)
        }
        $('entries').append(row)
      }
    }catch(e){if(id===serial)error(e)}
  }
  async function change(operation,key,dir,mode){
    if(operation==='remove'&&!confirm('解除挂载 /mnt/'+key+'？宿主目录将保留。'))return
    if(mode==='rw'&&!confirm('允许桌面修改宿主目录 '+dir+' 中的文件？'))return
    try{
      await api('mount',{operation,alias:key,folder:dir,mode,before:mounts[key]?.mode,allowWrite:mode==='rw',confirm:r.name})
      form.reset()
      alias=operation==='remove'?'':key
      parts=[]
      await load()
    }catch(e){error(e)}
  }
  async function load(){
    const data=await api('shares')
    mounts=data.mounts
    $('shareRoot').textContent=data.root
    folder.replaceChildren(new Option('选择共享目录',''))
    for(const name of data.folders)if(!Object.values(mounts).some(m=>m.folder===name))folder.add(new Option(name,name))
    form.hidden=!editable||folder.options.length===1
    if(!mounts[alias])alias=Object.keys(mounts)[0]||''
    $('mounts').replaceChildren()
    for(const [key,m] of Object.entries(mounts)){
      const row=el('div','fileRow'),open=el('button')
      open.append(icon('folder'),m.folder+' → /mnt/'+key)
      open.setAttribute('aria-current',String(alias===key))
      open.onclick=()=>{
        alias=key;parts=[]
        for(const b of $('mounts').querySelectorAll('[aria-current]'))b.setAttribute('aria-current',String(b===open))
        browse()
      }
      row.append(open,el('small','',m.mode==='rw'?'读写':'只读'))
      if(editable){
        const rw=m.mode==='rw'
        if(key!=='reference')row.append(tool(rw?'设为只读':'设为读写',rw?'lock':'lock-open',()=>change('mode',key,m.folder,rw?'ro':'rw')))
        row.append(tool('解除挂载','unlink',()=>change('remove',key,m.folder)))
      }
      $('mounts').append(row)
    }
    await browse()
  }
  $('filesTitle').textContent='文件管理 · '+r.name
  $('filesClose').onclick=()=>box.close()
  $('parentDir').onclick=()=>{parts.pop();browse()}
  $('refreshFiles').onclick=()=>load().catch(error)
  form.onsubmit=e=>{e.preventDefault();change('add',$('mountName').value,folder.value)}
  $('upload').onclick=()=>$('pickFile').click()
  $('pickFile').onchange=async e=>{
    const file=e.target.files[0]
    e.target.value=''
    if(!file)return
    const id=serial
    try{
      if(file.size>8388608)throw Error('文件超过 8 MiB')
      const bytes=new Uint8Array(await file.arrayBuffer())
      let raw=''
      for(let i=0;i<bytes.length;i+=32768)raw+=String.fromCharCode(...bytes.subarray(i,i+32768))
      if(id!==serial)return
      await api('upload',{filename:file.name,content:btoa(raw)})
      if(id===serial)await browse()
    }catch(e){error(e)}
  }
  $('mounts').replaceChildren()
  $('entries').replaceChildren()
  $('shareRoot').textContent=''
  form.hidden=$('fileBar').hidden=true
  status.textContent='读取中…'
  box.showModal()
  await load().catch(error)
}
async function openImages(r){
  const box=$('images'), list=$('imageList'), status=$('imageStatus'), build=$('buildImage')
  const close=$('imagesClose'), locked=r.state!=='stopped'
  const roles={current:'当前',previous:'可回滚',invalid:'校验异常',other:'历史'}
  const verbs={build:'构建',switch:'切换',rollback:'回滚',delete:'删除标签'}
  const call=payload=>postAction({name:r.name,project:r.project,...payload})
  let current,active=true
  box.onclose=()=>{active=false}
  close.onclick=()=>box.close()
  $('imageTitle').textContent='镜像管理 · '+r.name
  status.textContent='读取镜像…'
  status.className=''
  list.replaceChildren()
  build.disabled=true
  box.showModal()
  async function run(operation,row){
    const check=operation==='delete'?prompt('删除闲置标签，输入完整标签确认：'+row.tag):null
    if(operation==='delete'){
      if(check===null)return
      if(check!==row.tag){status.textContent='标签不匹配';return}
    }else if(!confirm(operation==='build'?'按原模板构建并切换镜像，后装软件可能缺失。构建使用 Docker 网络。':'确认'+verbs[operation]+'到 '+row.tag+'？下次启动生效。'))return
    const buttons=[...box.querySelectorAll('button')]
    buttons.forEach(b=>b.disabled=true)
    box.oncancel=e=>e.preventDefault()
    status.textContent='正在'+verbs[operation]+'…'
    try{
      await call({action:'image',confirm:r.name,current,operation,tag:row?.tag,id:row?.id,check})
      await load(verbs[operation]+'成功')
    }catch(e){status.textContent=e.message;status.className='danger'}
    finally{box.oncancel=null;close.disabled=false}
  }
  async function load(message){
    const {result}=await call({action:'images'})
    if(!active)return
    current=result.find(i=>i.role==='current')?.id
    status.textContent=message||(!current?'未找到有效的当前镜像':locked?'运行中 · 只读':result.length+' 个标签')
    build.disabled=locked||!current
    build.onclick=()=>run('build')
    list.replaceChildren()
    for(const row of result){
      const line=el('div','archive'), tools=el('div','actions')
      const text=pair(row.tag,[row.id.slice(7,19),(row.size/1073741824).toFixed(2)+' GiB',
        new Date(row.created).toLocaleString()].join(' · '))
      text.prepend(el('strong',row.role==='current'?'running':row.role==='invalid'?'danger':'',roles[row.role]))
      const actions=row.role==='previous'?['rollback']:row.role==='other'?['switch','delete']:[]
      for(const op of actions){
        const btn=el('button',op==='delete'?'danger':'')
        btn.disabled=locked||!current
        btn.title=verbs[op]+' '+row.tag
        btn.setAttribute('aria-label',btn.title)
        btn.append(icon({rollback:'undo-2',switch:'arrow-right-left',delete:'trash-2'}[op]))
        if(op!=='delete')btn.append(verbs[op])
        btn.onclick=()=>run(op,row)
        tools.append(btn)
      }
      line.append(text,tools)
      list.append(line)
    }
  }
  try{await load()}catch(e){if(active)status.textContent=e.message}
}
async function openStore(r){
  const box=$('store'), status=$('storeStatus'), list=$('packages'), close=$('storeClose')
  const names={install:'安装',upgrade:'升级',remove:'卸载'}
  const icons={install:'download',upgrade:'arrow-up-circle',remove:'trash-2'}
  const symbols={geany:'file-code',gimp:'paintbrush',inkscape:'pen-tool',htop:'activity',ripgrep:'search'}
  const call=payload=>postAction({name:r.name,project:r.project,...payload})
  const locked=r.state!=='stopped'
  $('storeTitle').textContent='软件中心 · '+r.name
  close.onclick=()=>box.close()
  list.replaceChildren()
  status.className=''
  status.textContent='读取镜像版本…'
  box.showModal()
  async function loadCatalog(message){
    const {result}=await call({action:'catalog'})
    status.textContent=message||(locked?'仅查看 · 变更前请先停止实例':'已停止 · 下次启动生效')
    list.replaceChildren()
    for(const item of result.items){
      const row=el('div','archive'), title=el('div','name'), controls=el('div','actions')
      title.append(icon(symbols[item.id]),pair(item.name,item.version||'未安装'))
      for(const op of item.version?['upgrade','remove']:['install']){
        const button=el('button',op==='remove'?'danger':'')
        button.disabled=locked
        button.append(icon(icons[op]),names[op])
        button.onclick=async()=>{
          const label=names[op]+' '+item.name
          if(!confirm('确认'+label+'？构建使用 Docker 网络，不经过桌面网关。'))return
          close.disabled=true
          box.oncancel=e=>e.preventDefault()
          for(const b of list.querySelectorAll('button'))b.disabled=true
          status.className=''
          status.textContent=label+' · 正在构建并校验镜像…'
          try{
            const {result:out}=await call({action:'software',confirm:r.name,image:result.image,package:item.id,operation:op})
            await loadCatalog(out.changed?label+'成功 · 下次启动生效':'软件版本未变化')
          }catch(e){
            status.className='danger'
            status.textContent=e.message
            for(const b of list.querySelectorAll('button'))b.disabled=locked
          }finally{close.disabled=false;box.oncancel=null}
        }
        controls.append(button)
      }
      row.append(title,controls)
      list.append(row)
    }
  }
  try{await loadCatalog()}catch(e){status.textContent=e.message;status.className='danger'}
}
function showDetails(){
  const r=rows.find(item=>item.project===details.dataset.project)
  const fields=$('fields')
  fields.replaceChildren()
  $('manage').replaceChildren()
  if(!r){
    fields.textContent='实例已移除'
    return
  }
  $('instanceName').textContent=r.name
  const state=pending.has(r.name)?'busy':r.state
  const usage=state==='running'?metrics.find(m=>m.name===r.name&&m.service==='desktop'):undefined
  function section(title,values){
    const list=el('dl')
    for(const [key,value] of values){
      list.append(el('dt','',key),el('dd','',value||'—'))
    }
    fields.append(el('h3','',title),list)
  }
  section('实例信息',[['状态',states[state]],['软件模板',labels[r.software]||r.software],['项目',r.project]])
  section('资源',[['CPU 用量',usage?.cpu],['CPU 上限',r.resources.cpu+' 核'],
    ['内存用量',usage?.memory?.split('/')[0]],['内存上限',r.resources.memory.toUpperCase()],
    ['共享内存',r.resources.shm_size.toUpperCase()]])
  const network=[['模式',r.network==='direct'?'直连':'独立网关'],['桌面地址','127.0.0.1:'+r.port]]
  if(r.config.proxy_port)network.push(['SOCKS5 端口',r.config.proxy_port])
  section('网络',network)
  section('桌面设置',[['时区',r.config.timezone],['语言',r.config.language],['缩放',r.config.scale+'×']])
  const icons={edit:'pencil',clone:'copy',remove:'trash-2',recover:'undo-2',purge:'trash-2'}
  if(state!=='removed'){
    const apps=el('button')
    apps.append(icon('package'),'软件中心')
    apps.onclick=()=>openStore(r)
    $('manage').append(apps)
    const images=el('button')
    images.append(icon('layers'),'镜像管理')
    images.onclick=()=>openImages(r)
    $('manage').append(images)
    const files=el('button')
    files.append(icon('folder-open'),'文件管理')
    files.onclick=()=>openFiles(r)
    $('manage').append(files)
    const logs=el('button')
    logs.append(icon('scroll-text'),'日志与诊断')
    logs.onclick=()=>diagnostics(r)
    $('manage').append(logs)
    const action=state==='stopped'?'network':'probe'
    const net=el('button')
    net.append(icon('network'),titles[action])
    net.disabled=!['running','stopped'].includes(state)
    net.onclick=()=>configure(r,action)
    $('manage').append(net)
    const button=el('button')
    button.append(icon('archive'),'备份')
    button.onclick=()=>backups(r)
    $('manage').append(button)
  }
  for(const action of state==='removed'?['recover','purge']:['edit','clone','remove']){
    const button=el('button',['remove','purge'].includes(action)?'danger':'')
    button.append(icon(icons[action]),titles[action])
    button.disabled=state==='busy'||(['edit','remove'].includes(action)&&state!=='stopped')
    if(button.disabled)button.title='请先停止实例'
    button.onclick=()=>configure(r,action)
    $('manage').append(button)
  }
}
let rows=[], metrics=[], filter='', revision=0
const states={running:'运行中',stopped:'已停止',partial:'异常',busy:'处理中',removed:'已移除'}
const labels={base:'基础桌面',developer:'开发环境',ai:'AI 桌面',full:'完整环境'}
function el(tag,cl='',text=''){
  const node=document.createElement(tag)
  node.className=cl
  node.textContent=text
  return node
}
function icon(name){
  const img=el('img')
  img.src='/icons/'+name+'.svg'
  img.alt=''
  return img
}
function pair(title,detail){
  const node=el('div','pairText',title)
  node.append(el('small','',detail))
  return node
}
function render(){
  try{ renderRows() }
  catch(error){
    console.error(error)
    $('rows').replaceChildren(el('p','empty','实例数据显示异常，请刷新'))
  }
}
function renderRows(){
  if(details.open)showDetails()
  const query=$('search').value.trim().toLowerCase()
  const shown=rows.filter(r=>(filter?r.state===filter:r.state!=='removed')&&(r.name.includes(query)||String(r.port).includes(query)))
  for (const tab of $('tabs').children) tab.setAttribute('aria-pressed',String(tab.value===filter))
  $('rows').replaceChildren()
  for(const r of shown){
    const state=pending.has(r.name)?'busy':r.state
    const line=el('div','row instance')
    const name=el('button','name')
    name.title='查看实例详情'
    name.setAttribute('aria-label','查看详情 '+r.name)
    name.onclick=()=>{
      details.dataset.project=r.project
      showDetails()
      details.showModal()
    }
    name.append(icon('monitor'),pair(r.name,labels[r.software]||r.software))
    if(r.schedule?.events?.[0]?.state==='error')name.lastChild.append(el('small','danger','自动备份异常'))
    const usage=state==='running'?metrics.find(m=>m.name===r.name&&m.service==='desktop'):undefined
    const tools=el('div','actions')
    line.append(name,el('span','status '+state,r.stage||states[state]),
      pair(r.network==='direct'?'直连':'独立网关',':'+r.port),
      pair(usage?.cpu||'—',r.resources.cpu+' 核'),
      pair(usage?.memory?.split('/')[0]||'—',r.resources.memory.toUpperCase()),tools)
    if(state==='running'){
      const link=el('a','open','打开')
      link.href='http://127.0.0.1:'+r.port+'/'
      link.target='_blank'
      link.rel='noopener noreferrer'
      link.append(icon('arrow-up-right'))
      tools.append(link)
    }
    const buttons=state==='stopped'?[['start','play','启动']]:['busy','removed'].includes(state)?[]:
      [['restart','rotate-cw','重启'],['stop','square','停止']]
    for(const [action,image,title] of buttons){
      const button=el('button',action)
      button.title=title
      button.setAttribute('aria-label',title+' '+r.name)
      button.append(icon(image))
      if(action==='start') button.append(title)
      button.onclick=()=>{
        if(action!=='start'&&!confirm('确认'+title+' '+r.name+'？未保存的工作可能丢失。')) return
        submit({action,name:r.name,confirm:r.name,project:r.project})
      }
      tools.append(button)
    }
    $('rows').append(line)
  }
  if(!shown.length){
    const empty=el('p','empty',query?'没有匹配的实例':filter==='removed'?'回收站为空':filter?'当前状态下没有实例':'暂无桌面实例')
    if(query||filter){
      const reset=el('button','','清除筛选')
      reset.onclick=()=>{filter='';$('search').value='';render();$('search').focus()}
      empty.append(reset)
    }
    $('rows').append(empty)
  }
  $('summary').textContent=filter==='removed'?'回收站 · '+shown.length+' 个实例':'共 '+rows.filter(r=>r.state!=='removed').length+' 个实例 · '+rows.filter(r=>r.state==='running').length+' 个运行中'
}
async function request(path,options){
  const response=await fetch('/api/'+path,options)
  const data=await response.json()
  if(!response.ok) throw Error(data.error||'请求失败')
  return data
}
async function refresh(){
  const id=++revision
  try{
    const items=await request('instances')
    if(id!==revision)return
    rows=items
    $('health').textContent='本机已连接'
    $('health').classList.add('connected')
    render()
  }catch{
    if(id!==revision)return
    $('health').textContent='连接失败'
    $('health').classList.remove('connected')
    $('rows').replaceChildren(el('p','empty','无法读取实例，请检查 Docker'))
  }
}
let sampling=false
async function sample(){
  if(sampling)return
  sampling=true
  try{
    metrics=await request('stats')
    $('time').textContent='采样 '+new Date().toLocaleTimeString()
  }catch{metrics=[];$('time').textContent='采样失败'}
  finally{sampling=false;if($('health').textContent==='本机已连接')render()}
}
function postAction(data){
  return request('action',{method:'POST',headers:{'X-AICage':'1','Content-Type':'application/json'},body:JSON.stringify(data)})
}
async function submit(data){
  const creating=data.action==='create'
  pending.add(data.name)
  const progress=['start','restart'].includes(data.action)?setInterval(refresh,1200):null
  $('notice').textContent=''
  $('error').textContent=''
  if(creating)$('submit').disabled=true
  render()
  try{
    await postAction(data)
    if(creating){modal.close();filter='';$('search').value=''}
    $('notice').textContent=data.name+' · '+({create:'已创建',start:'已启动',restart:'已重启',stop:'已停止'})[data.action]
  }catch(e){$(creating?'error':'notice').textContent=e.message}
  finally{
    clearInterval(progress)
    pending.delete(data.name)
    if(creating)$('submit').disabled=false
    await refresh()
    sample()
  }
}
let preferences,settingsMode=false
const fields=form.elements
for(const zone of ['UTC',...(Intl.supportedValuesOf?.('timeZone')||[])])$('zones').append(new Option(zone,zone))
function syncOptions(){
  $('proxy').hidden=fields.network.value!=='gateway'
  fields['proxy-port'].required=!$('proxy').hidden
  $('scheduleFields').hidden=!fields.enabled.checked
}
function fillDefaults(values){
  for(const [key,value] of Object.entries(values)){
    if(key==='enabled')fields.enabled.checked=value
    else fields.namedItem(key).value=value
  }
  syncOptions()
}
async function openPreferences(settings){
  try{preferences=await request('defaults')}
  catch(e){$('notice').textContent=e.message;return}
  settingsMode=settings
  form.reset()
  $('error').textContent=''
  form.querySelector('h2').textContent=settings?'全局设置 · 新实例默认值':'新建实例'
  for(const key of ['name','port']){
    const input=fields.namedItem(key)
    input.disabled=input.parentElement.hidden=settings
  }
  $('resetDefaults').hidden=!settings
  $('submit').replaceChildren(icon(settings?'save':'plus'),settings?'保存':'创建')
  fillDefaults(preferences.values)
  modal.showModal()
}
$('new').onclick=()=>openPreferences(false)
$('settings').onclick=()=>openPreferences(true)
$('resetDefaults').onclick=()=>fillDefaults(preferences.factory)
$('cancel').onclick=()=>modal.close()
fields.network.onchange=fields.enabled.onchange=syncOptions
form.onsubmit=async e=>{
  e.preventDefault()
  const data=Object.fromEntries(new FormData(form))
  for(const k of ['cpu','memory','port','proxy-port','shm','keep'])if(k in data)data[k]=Number(data[k])
  data.enabled=fields.enabled.checked
  if(!data['proxy-port'])data['proxy-port']=preferences.factory['proxy-port']
  if(settingsMode){
    $('submit').disabled=true
    try{
      await postAction({action:'defaults',values:data,before:preferences.values})
      modal.close()
      $('notice').textContent='新实例默认值已保存'
    }catch(err){$('error').textContent=err.message}
    finally{$('submit').disabled=false}
    return
  }
  submit({...data,action:'create'})
}
$('search').oninput=render
for(const tab of $('tabs').children)tab.onclick=()=>{filter=tab.value;render()}
$('reload').onclick=()=>{refresh();sample()}
refresh()
sample()
setInterval(()=>{if(!document.hidden)refresh()},6000)
setInterval(()=>{if(!document.hidden)sample()},12000)
