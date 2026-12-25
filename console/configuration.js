Object.assign(words,{
  graphics:['图形渲染','Graphics'],threads:['软件渲染线程数','Software threads'],fps:['帧率上限 (FPS)','Frame limit (FPS)'],
  graphics_auto:['自动','Automatic'],graphics_software:['软件渲染','Software'],
  graphics_hardware:['硬件渲染','Hardware'],graphics_default:['浏览器默认','Browser default'],
  upstream:['网关类型','Gateway type'],socks5:['SOCKS5','SOCKS5'],tailscale:['Tailscale Exit Node','Tailscale Exit Node'],
  exitNode:['出口节点','Exit node'],killSwitch:['断网保护','Kill switch'],allowLAN:['允许访问本地网络','Local network access'],
  login:['登录 / 加载节点','Connect / load nodes'],cancelLogin:['结束登录会话','End session'],
  sourceType:['镜像来源','Image source'],ghcr:['GHCR 公开镜像','GHCR public'],local:['本机构建原生版','Local native build'],
  native:['GHCR + 本机原生应用','GHCR + native apps']
})
function fromDefaults(d){
  return {template:d.template,mode:d.network,cpu:d.cpu,ram:d.memory,shm:d.shm,language:d.language,zone:d.timezone,
    graphics:d.graphics,threads:d.threads,fps:d.fps,
    scale:d.scale,auto:d.enabled,at:d.at,keep:d.keep,proxyPort:d['proxy-port'],sourceType:d.imageSource}
}
async function configure(action,r,template){
  const create=action==='create',clone=action==='clone',global=action==='prefs',edit=action==='edit',network=action==='net'
  if(create||global)preferences=await request('defaults')
  const cfg=global||create?fromDefaults(preferences.values):r
  const profiles=network?await request('profiles'):[]
  const locked=(edit||network)&&r.state!=='off'
  const fields=[]
  const input=(k,props='',val=cfg[k]??'',label=title(k))=>fields.push(
    `<label>${label}<input name="${k}" value="${esc(val)}" ${props}></label>`)
  const num=(k,val,max=64)=>input(k,`required type="number" min="1" max="${max}"`,val)
  const select=(k,options)=>fields.push(`<label>${title(k)}<select name="${k}">${options.map(v=>{
    const [value,label]=Array.isArray(v)?v:[v,words[v]?title(v):v]
    return `<option value="${esc(value)}" ${value===cfg[k]?'selected':''}>${esc(label)}</option>`
  }).join('')}</select></label>`)
  if(create||clone)input('name','required maxlength="30" autocomplete="off" placeholder="dev"','')
  if(clone){
    select('scope',['environment',...(r.state==='off'?['privateCopy']:[])])

    input('source','required','',t('输入源实例名确认','Confirm source name'))
  }
  if(global||create){
    select('template',templates)
    select('sourceType',['ghcr','native','local'])
  }
  if(network||global||create){
    select('mode',['direct','gateway'])
    if(create)input('port',`type="number" min="1024" max="65535" placeholder="${t('自动分配','Automatic')}"`)
  }
  if(!edit&&(!clone||r.mode==='gateway')){
    if(!global)select('upstream',['socks5','tailscale'])
    if(network){
      select('profile',[['',title('manual')],...[...new Set([...profiles,...(r.profile?[r.profile]:[])])].map(p=>[p,p])])
      input('host','required autocomplete="off"')
    }
    num('proxyPort',clone?'':cfg.proxyPort,65535)
    if(!global){
      input('exitNode','autocomplete="off" placeholder="100.x.x.x"')
      fields.push(`<div id="ts"><small>${title('killSwitch')} · ${t('开启','On')}　${title('allowLAN')} · ${t('关闭','Off')}</small>
        <div id="tsState"></div></div>`)
    }
  }
  if(!network&&!clone){
    if(edit){
      input('cpu','required type="number" min="0.0001" max="256" step="any"')
      input('ram','required pattern="[1-9][0-9]*[mg]"',r.ram,t('内存（如 4g）','Memory (e.g. 4g)'))
      input('shm','required pattern="[1-9][0-9]*[mg]"',r.shm,t('共享内存（如 512m）','Shared memory (e.g. 512m)'))
    }else{
      num('cpu',cfg.cpu)
      num('ram',cfg.ram)
      num('shm',cfg.shm)
    }
    select('scale',[['1','1×'],['2','2× Retina']])
    select('graphics',['auto','software','hardware','default'].map(value=>[value,title('graphics_'+value)]))
    num('threads',cfg.threads,16)
    input('fps','required type="number" min="8" max="120"')
    select('language',[['en_US.UTF-8','English'],['zh_CN.UTF-8','简体中文']])
    input('zone','required data-choices="zones"')
    fields.push('<datalist id="zones">'+zones.map(z=>`<option value="${esc(z)}">${esc(z)}</option>`).join('')+'</datalist>')
  }
  if(global||create){
    fields.push(`<label class="tick wide"><input type="checkbox" name="auto" ${cfg.auto?'checked':''}>${title('auto')}</label>`)
    input('at','type="time" required')
    num('keep',cfg.keep,90)
  }
  if(network&&r.mode==='gateway'&&!locked)fields.push(`<label class="tick wide"><input name="allowDirect" type="checkbox" required>${t('确认停用网关保护并直连','Disable gateway protection and connect directly')}</label>`)
  dialog(title(action),`<fieldset ${locked?'disabled':''}>${fields.join('')}</fieldset><small id="hint"></small>`,
    locked?null:create||clone?action:'save',async data=>{
    if(locked)return
    if(create||clone){
      if(!/^[a-z][a-z0-9-]{0,29}$/.test(data.name))return t('名称以小写字母开头，仅限小写字母、数字和连字符。','Use lowercase letters, digits and hyphens. Start with a letter.')
      if(rows.some(x=>x.name===data.name))return t('实例名称已存在。','Name already taken.')
      if(clone&&data.scope==='privateCopy'&&(r.state!=='off'||data.source!==r.name))return t('请停止源实例并输入源实例名。','Stop the source and enter its name.')
    }

    const ts=data.upstream==='tailscale'
    const upstream=ts?{upstream:'tailscale',killSwitch:true,allowLAN:false,exitNode:data.exitNode?.trim()||null}:
      data.upstream?{upstream:'socks5'}:{}
    if(create||global){
      const values={template:data.template,network:data.mode,cpu:Number(data.cpu),memory:Number(data.ram),
        shm:Number(data.shm),language:data.language,timezone:data.zone,scale:data.scale,enabled:!!data.auto,
        at:f.at.value,keep:Number(f.keep.value),'proxy-port':Number(f.proxyPort.value)||preferences.factory['proxy-port'],
        imageSource:data.sourceType,graphics:data.graphics,threads:data.threads,fps:data.fps}
      if(global){
        await request('action',{action:'defaults',values,before:preferences.values})
        preferences.values=values
      }else{
        if(ts)delete values['proxy-port']
        await request('action',{action:'create',...values,...upstream,name:data.name,port:Number(data.port)})
      }
    }else if(clone){
      await api(r,'clone',{destination:data.name,mode:data.scope==='privateCopy'?'full':'environment',
        ...upstream,proxyPort:data.proxyPort?Number(data.proxyPort):undefined})
    }else if(edit){
      const names={cpu:'resources.cpu',ram:'resources.memory',shm:'resources.shm_size',zone:'desktop.timezone',
        language:'desktop.language',scale:'desktop.scale',graphics:'desktop.graphics',threads:'desktop.threads',fps:'desktop.fps'}
      const before={},changes={}
      for(const [key,field] of Object.entries(names)){
        if(String(r[key])===data[key].trim())continue
        before[field]=r[key]
        changes[field]=data[key].trim()
      }
      await api(r,'edit',{before,changes})
    }else{
      await api(r,'network',{before:r.net,mode:data.mode,...upstream,allowDirect:!!data.allowDirect,
        profile:data.profile||'',host:data.host?.trim(),port:data.proxyPort?Number(data.proxyPort):undefined})
    }
    if(create||clone){panel.close();section='home';filter='all';query='';layout()}
    await refresh()
    notify((data.name||r?.name||title('prefs'))+' · '+t('已保存','Saved'))
    if(ts&&(create||clone||r.upstream!=='tailscale')){
      const item=rows.find(x=>x.name===(data.name||r.name))
      if(item){modal.close();manage(item);await configure('net',item)}
    }
  })
  const form=modal.querySelector('form'), f=form.elements
  if(global){
    const bar=form.querySelector('.tools')
    bar.insertAdjacentHTML('afterbegin',tool('reset'))
    bar.firstElementChild.onclick=()=>{
      for(const [k,v] of Object.entries(fromDefaults(preferences.factory))){
        if(k==='auto')f[k].checked=v
        else f[k].value=v
        f[k].refreshLabel?.()
      }
      sync()
    }
  }
  const show=(el,visible)=>{
    if(!el)return
    el.disabled=el.parentElement.hidden=!visible
  }
  function sync(){
    const direct=f.mode?.value==='direct',ts=!direct&&f.upstream?.value==='tailscale'
    show(f.upstream,!direct)
    show(f.profile,!direct&&!ts)
    const named=!!f.profile?.value
    for(const el of [f.host,f.proxyPort]){
      show(el,!direct&&!ts&&(!named||f.profile.value===r.profile))
      if(el&&named)el.disabled=true
    }
    show(f.exitNode,ts)
    if($('#ts'))$('#ts').hidden=!ts
    show(f.allowDirect,direct)
    if(f.allowDirect&&!direct)f.allowDirect.checked=false
    show(f.source,f.scope?.value==='privateCopy')
    for(const el of [f.at,f.keep])show(el,f.auto?.checked)
    let hint=''
    if(locked)hint=t('停止实例后可修改。','Stop the desktop to edit.')
    else if(edit){
      const changes=Object.entries(Object.fromEntries(new FormData(form))).filter(([k,v])=>String(cfg[k])!==v.trim())
      form.querySelector('.primary').disabled=!changes.length
      hint=[...changes.map(([k,v])=>title(k)+' · '+cfg[k]+' → '+v),t('下次启动生效','Applies on next start')].join('\n')
    }else if(clone)hint=f.source.disabled?t('仅复制环境，自动分配端口。','Environment only. Port assigned automatically.'):t('个人目录可能包含凭据。','The home folder can contain credentials.')
    else if(!network&&!direct&&!ts)hint='SOCKS5 · host.docker.internal'
    else if(network)hint=t('下次启动生效','Applies on next start')
    if(ts&&(!network||r.upstream!=='tailscale'))hint+=' '+t('保存后为此实例授权，再选择出口。','Save to authorize this desktop and select an exit.')
    $('#hint').textContent=hint
  }
  form.oninput=sync
  sync()
  if(network&&r.upstream==='tailscale')tailscale(r,locked,form)
}

function tailscale(r,locked,form){
  const state=$('#tsState'),node=form.elements.exitNode
  state.innerHTML=`<div class="line"><small role="status"></small>${tool('refresh')}${locked?'':tool('login','',true,'border')+tool('cancelLogin','',true,'border')}</div>
    <a target="_blank" rel="noopener noreferrer" hidden>${t('打开 Tailscale 授权页','Open Tailscale authorization')}</a><div class="nodes"></div>`
  const report=state.querySelector('small'),link=state.querySelector('a'),nodes=state.querySelector('.nodes')
  let loading=false,timer
  async function update(action='tailscaleStatus'){
    if(loading||!state.isConnected||!modal.open)return
    loading=true
    clearTimeout(timer)
    const buttons=state.querySelectorAll('button')
    buttons.forEach(b=>b.disabled=true)
    report.textContent=t('读取中…','Loading…')
    try{
      const result=await api(r,action)
      const data=result||await api(r,'tailscaleStatus')
      if(!state.isConnected||!modal.open)return
      report.textContent=(data.connected?t('已连接','Connected'):data.state)+(data.ready?t(' · 出口已生效',' · Exit active'):'')
      if(data.authURL&&/^https:\/\/login\.tailscale\.com\/a\/[\w-]+$/.test(data.authURL)){
        link.href=data.authURL
        link.hidden=false
      }
      if(data.connected||action==='tailscaleCancel'){link.hidden=true;link.removeAttribute('href')}
      nodes.replaceChildren()
      if(data.nodes.length){
        const label=document.createElement('label'),select=document.createElement('select')
        label.textContent=t('可用出口','Available exits')
        select.add(new Option(t('选择节点','Select exit'),''))
        for(const item of data.nodes){
          const option=new Option(item.name+' · '+item.address+' · '+(item.online?t('在线','Online'):t('离线','Offline')),item.address)
          option.disabled=!item.online
          select.add(option)
        }
        select.value=data.nodes.some(n=>n.address===node.value)?node.value:''
        select.onchange=()=>{node.value=select.value}
        node.oninput=()=>{select.value=node.value;select.refreshLabel()}
        label.append(select)
        nodes.append(label)
        mountPickers(nodes)
      }
      if(!data.connected&&(!link.hidden||data.state==='NeedsMachineAuth'))timer=setTimeout(()=>update(),3500)
    }catch(e){report.textContent=e.message}
    finally{loading=false;buttons.forEach(b=>b.disabled=false)}
  }
  state.onclick=e=>{
    const key=e.target.closest('[data-act]')?.dataset.act
    if(key)update(({login:'tailscaleLogin',cancelLogin:'tailscaleCancel'})[key])
  }
  modal.addEventListener('close',()=>clearTimeout(timer),{once:true})
  update()
}
