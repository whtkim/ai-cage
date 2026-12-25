const $=s=>document.querySelector(s)
const panel=$('#panel'),modal=$('#modal')
const store={
  get(k){try{return localStorage.getItem('aicage.console.'+k)}catch{}},
  set(k,v){try{localStorage.setItem('aicage.console.'+k,v)}catch{}}
}
let en=store.get('lang')==='en',dark=store.get('theme')==='dark'
const t=(zh,eng)=>en?eng:zh
const words={
  home:['桌面实例','Desktops'],images:['镜像库','Images'],backup:['备份管理','Backups'],trash:['回收站','Trash'],
  logs:['日志与诊断','Diagnostics'],prefs:['全局设置','Settings'],all:['全部','All'],on:['运行中','Running'],
  shm:['共享内存 (GiB)','Shared memory (GiB)'],language:['系统语言','System language'],scale:['显示缩放','Display scale'],
  at:['执行时间','Time'],keep:['保留份数','Retention count'],reset:['恢复出厂默认值','Reset defaults'],
  scope:['复制范围','Clone scope'],environment:['仅环境','Environment only'],privateCopy:['环境与个人目录','Include home directory'],
  purge:['永久删除','Delete permanently'],probe:['网络检测','Network test'],test:['开始检测','Run test'],
  pause:['暂停刷新','Pause'],resume:['继续刷新','Resume'],mount:['挂载','Mount'],unmount:['解除挂载','Unmount'],
  up:['上级目录','Parent folder'],exportLog:['下载筛选结果','Export filtered log'],
  install:['安装','Install'],upgrade:['升级','Upgrade'],uninstall:['卸载','Uninstall'],build:['构建镜像','Build image'],
  switch:['切换','Switch'],rollback:['回滚','Roll back'],deleteTag:['删除标签','Delete tag'],
  current:['当前','Current'],previous:['可回滚','Previous'],other:['历史','Older'],
  restoreBackup:['恢复备份','Restore backup'],deleteBackup:['删除备份','Delete backup'],downloadBackup:['下载备份','Download backup'],
  off:['已停止','Stopped'],error:['异常','Error'],busy:['处理中','In progress'],start:['启动','Start'],stop:['停止','Stop'],
  restart:['重启','Restart'],open:['打开桌面','Open desktop'],manage:['实例管理','Manage desktop'],
  edit:['实例配置','Configuration'],net:['网络设置','Network'],apps:['软件中心','Software'],image:['镜像管理','Images'],
  files:['文件管理','Files'],snap:['备份与恢复','Backups'],log:['日志与诊断','Diagnostics'],clone:['克隆实例','Clone'],
  remove:['删除','Delete'],restore:['恢复','Restore'],create:['新建实例','New desktop'],
  base:['基础桌面','Base'],developer:['开发环境','Developer'],ai:['AI 桌面','AI desktop'],full:['完整环境','Full suite'],
  gateway:['独立网关','Gateway'],direct:['直连','Direct'],cpu:['CPU 核数','CPU cores'],ram:['内存 (GiB)','Memory (GiB)'],
  name:['实例名称','Desktop name'],port:['桌面端口','Port'],mode:['网络模式','Network mode'],zone:['时区','Time zone'],
  template:['软件模板','Template'],cancel:['取消','Cancel'],save:['保存','Save'],close:['关闭','Close'],refresh:['刷新','Refresh'],
  profile:['SOCKS5 代理','SOCKS5 proxy'],manual:['手动配置','Manual'],host:['代理地址','Proxy host'],proxyPort:['代理端口','Proxy port'],
  upload:['上传文件','Upload file'],download:['下载文件','Download file'],rw:['读写','Read & write'],ro:['只读','Read only'],
  unlock:['设为读写','Enable writing'],lock:['设为只读','Make read only'],
  nav:['切换侧栏','Toggle sidebar'],theme:['切换主题','Toggle theme'],lang:['界面语言','Language'],sort:['按名称排序','Sort by name'],
  saveBackup:['创建备份','Create backup'],auto:['每日自动备份','Daily backup'],check:['运行诊断','Run diagnostics']
}
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c])
const title=k=>Object.hasOwn(words,k)?words[k][en?1:0]:esc(k)
const symbols={home:'monitor',images:'layers',backup:'archive',trash:'trash-2',logs:'activity',prefs:'settings',
  reset:'rotate-ccw',purge:'trash-2',probe:'globe',test:'activity',pause:'pause',resume:'play',mount:'plus',unmount:'unlink',
  up:'arrow-up',exportLog:'download',install:'download',upgrade:'circle-arrow-up',uninstall:'trash-2',build:'hammer',
  switch:'arrow-right-left',rollback:'undo-2',deleteTag:'trash-2',restoreBackup:'history',deleteBackup:'trash-2',downloadBackup:'download',
  edit:'settings',net:'network',apps:'package',image:'layers',files:'folder-open',snap:'archive',log:'activity',
  clone:'copy',remove:'trash-2',restore:'undo-2',start:'play',stop:'square',restart:'rotate-cw',manage:'settings',
  open:'arrow-up-right',create:'plus',close:'x',refresh:'refresh-cw',nav:'panel-left',lang:'languages',sort:'arrow-up-down',
  saveBackup:'plus',check:'activity',upload:'upload',download:'download',lock:'lock',unlock:'lock-open'}
const icon=(name,size=17)=>`<img class="ico" alt="" width="${size}" height="${size}" src="${'/icons/'+name+'.svg'}">`
const tool=(action,id='',text=false,cls='')=>{
  const label=title(action)
  return `<button type="button" class="${cls} ${text?'':'tool'}" data-act="${action}" data-id="${id}" aria-label="${label}">${icon(action==='theme'?(dark?'sun':'moon'):symbols[action])}${text?label:''}</button>`
}
const templates=['base','developer','ai','full']
const zones=[...new Set(['Asia/Shanghai','Asia/Singapore','America/New_York','Asia/Hong_Kong','UTC',...(Intl.supportedValuesOf?.('timeZone')||[])])]
const pending=new Set(),historyPoints={cpu:[],mem:[]}
let rows=[],metrics=[],connected=null,host='',preferences,revision=0
const size=value=>value.slice(0,-1)+(value.endsWith('m')?' MiB':' GiB')
const stageNames={
  '停止旧容器':'Stopping containers','检查启动配置':'Checking configuration','配置网络':'Configuring network',
  '检查桌面镜像':'Checking image','等待镜像锁':'Waiting for image lock','构建桌面镜像':'Building image',
  '拉取桌面镜像':'Pulling image','验证桌面镜像':'Verifying image','准备数据卷':'Preparing volumes','准备容器':'Preparing containers',
  '连接 Tailscale 出口节点':'Connecting exit node','拉取网关镜像':'Pulling gateway','创建容器网络':'Creating network',
  '等待网关就绪':'Waiting for gateway','等待桌面就绪':'Waiting for desktop','等待桌面响应':'Waiting for HTTP',
  '创建网关容器':'Creating gateway','重建网关容器':'Recreating gateway','启动网关容器':'Starting gateway',
  '创建桌面容器':'Creating desktop','重建桌面容器':'Recreating desktop','启动桌面容器':'Starting desktop','导出桌面镜像':'Exporting image',
  '正常':'OK','已停止':'Stopped','服务不完整':'Incomplete','归属异常或不可用':'Missing or ownership mismatch',
  '个人目录卷':'Home volume','身份卷':'Identity volume','容器组':'Containers','桌面 HTTP':'Desktop HTTP',
  '无响应':'No response','响应异常':'Unexpected response','未就绪':'Not ready','网关健康检查':'Gateway health','Tailscale 出口':'Tailscale exit',
  '等待实例停止':'Waiting for shutdown','备份成功':'Backup complete','自动备份失败，请检查身份卷、磁盘和 Docker':'Backup failed. Check identity volume, disk and Docker.',
  '备份成功，旧备份清理失败':'Backed up. Could not prune old backups.'
}
const local=v=>en?(stageNames[v]||v):v
const detail=r=>[r.buildStep,Number.isFinite(r.stageSeconds)?Math.floor(r.stageSeconds/60)+':'+String(r.stageSeconds%60).padStart(2,'0'):null].filter(Boolean).join(' · ')
function rowData(r){
  const plan=r.schedule||{}
  return {...r,id:r.project,mode:r.network,template:r.software,started:r.hasStarted,
    state:pending.has(r.project)?'busy':({running:'on',stopped:'off',removed:'trash',partial:'error',busy:'busy'})[r.state],
    cpu:r.resources.cpu,ram:r.resources.memory,shm:r.resources.shm_size,
    zone:r.config.timezone,scale:r.config.scale,language:r.config.language,
    graphics:r.config.graphics,threads:r.config.threads,fps:r.config.fps,
    paper:Math.max(0,['full','developer','ai','base'].indexOf(r.software)),
    auto:!!plan.enabled,at:plan.at||'02:00',keep:plan.keep||7,
    upstream:r.net.upstream||'socks5',host:r.net.host||'host.docker.internal',
    proxyPort:r.net.port||10808,profile:r.net.profile||'',exitNode:r.net.exitNode||''}
}
const stats=r=>r.state==='on'?metrics.find(m=>m.name===r.name&&m.service==='desktop'):null
function totals(){
  const active=list().filter(r=>r.state==='on')
  let cpu=0,mem=0
  for(const r of active){
    const m=stats(r),pair=m?.memory.match(/^([\d.]+)\s*([KMGT]?i?B)/i)
    const multiplier={B:1/2**30,KIB:1/2**20,MIB:1/1024,GIB:1,TIB:1024,KB:1e3/2**30,MB:1e6/2**30,GB:1e9/2**30}
    if(!pair||!Number.isFinite(parseFloat(m.cpu))||!multiplier[pair[2].toUpperCase()])return {}
    mem+=Number(pair[1])*multiplier[pair[2].toUpperCase()]
    cpu+=parseFloat(m.cpu)
  }
  return connected?{cpu,mem}:{}
}
const now=()=>new Date().toLocaleTimeString('en-GB',{hour12:false})
let section='home',filter='all',query='',sort=0,updated='–',selected=null
const list=()=>rows.filter(r=>r.state!=='trash')
const byId=id=>rows.find(r=>r.id===id)
function layout(){
  document.documentElement.lang=en?'en':'zh-CN'
  document.documentElement.classList.toggle('night',dark)
  document.title='AICage · '+title(section)
  const nav=keys=>keys.map(k=>`<button class="nav" data-section="${k}" aria-label="${title(k)}" title="${title(k)}" aria-current="${section===k}">${icon(symbols[k],18)}<span>${title(k)}</span></button>`).join('')
  $('aside').innerHTML=`<div class="logo"><img alt="" src="aicage.svg" width="33" height="36"><b>AICage</b></div>
    <nav><small>${t('工作空间','Workspace')}</small>${nav(['home','images','backup','trash'])}
    <small>${t('系统','System')}</small>${nav(['logs','prefs'])}</nav>
    <div class="host">${icon('server',18)}<div>${t('本地主机','Local host')}<small>Docker <span id="arch">${esc(host)}</span></small></div><i class="dot offline"></i></div>`
  $('header').innerHTML=`${tool('nav')}<span class="crumb">${t('控制台','Console')} ${icon('chevron-right',14)} ${title(section)}</span>
    <div class="compactLogo"><img src="aicage.svg" width="23" alt="">AICage</div>
    <span class="push connection"></span>
    <div class="locale"><button data-act="lang" aria-expanded="false" aria-label="${title('lang')}">${icon('languages')}<span>${t('简体中文','English')}</span>${icon('chevron-down',13)}</button>
    <div id="choices" hidden>${['简体中文','English'].map((l,i)=>`<button data-locale="${i}">${l} ${i===Number(en)?icon('check',15):''}</button>`).join('')}</div></div>${tool('theme')}`
  connection()
  render()
}
function chart(type){
  const points=historyPoints[type]
  if(!points.length)return ''
  const max=Math.max(...points,0.01)
  const values=points.map(v=>v/max*32)
  const left=(33-values.length)*4
  const d=values.map((v,i)=>(i?'L':'M')+(left+i*4)+' '+(39-v)).join(' ')
  const color=type==='cpu'?'#0cad8d':'#5588eb'
  return `<svg class="spark" viewBox="0 0 134 44" aria-hidden="true"><defs><linearGradient id="${type}" x1="0" x2="0" y1="0" y2="1"><stop stop-color="${color}" stop-opacity=".2"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs>
    <path d="${d} V44 H${left}Z" fill="url(#${type})"/><path d="${d}" stroke="${color}" stroke-linejoin="round" stroke-width="1.7" fill="none"/><circle cx="128" cy="${39-values.at(-1)}" r="2.6" fill="${color}"/></svg>`
}
function overview(){
  const all=list(),active=all.filter(r=>r.state==='on')
  const total=totals()
  const n=active.length
  const metric=(sym,label,val,unit,graphic)=>`<div class="metric"><div><div class="metricLabel">${icon(sym,16)}${label}</div><strong>${val}</strong> <span>${unit}</span></div>${graphic}</div>`
  return `<section class="overview">
    ${metric('monitor',t('运行实例','Running'),n,'/ '+all.length,`<div class="dial" data-amount="${n/(all.length||1)*100}">${icon('monitor-check',18)}</div>`)}
    ${metric('cpu',t('CPU 用量','CPU usage'),total.cpu?.toFixed(1)??'–','%',chart('cpu'))}
    ${metric('memory-stick',t('内存用量','Memory usage'),total.mem?.toFixed(2)??'–','GiB',chart('mem'))}</section>`
}
function badge(r){
  if(r.state!=='busy')return `<span class="state ${r.state}"><i class="dot"></i>${title(r.state)}</span>`
  return `<span class="state busy"><i class="dot"></i><span>${r.stage?esc(local(r.stage)):title('busy')}<small>${esc(detail(r))}</small></span></span>`
}
const wallpaper=r=>`<span class="wall w${r.paper}"></span>`
const nameView=r=>`<button class="instance" data-act="manage" data-id="${r.id}">${wallpaper(r)}<div><b>${r.name}</b><small>${title(r.template)}</small>${r.started&&r.auto&&r.schedule.events?.[0]?.state==='error'?`<small class="red">${t('自动备份异常','Backup failed')}</small>`:''}</div></button>`
function render(){
  const home=section==='home'
  $('main').innerHTML=`<div class="line"><h1>${title(section)}</h1>${home?tool('refresh','',false,'border')+tool('create','',true,'primary'):''}</div>`
  if(!home)return secondary()
  $('main').insertAdjacentHTML('beforeend',`${overview()}<div class="filters"><div class="tabs">
    ${['all','on','off','error'].map(k=>`<button aria-pressed="${k===filter}" data-tab="${k}">${title(k)}<span>${list().filter(r=>k==='all'||r.state===k).length}</span></button>`).join('')}</div>
    <label class="search">${icon('search',16)}<input type="search" aria-label="${t('搜索','Search')}" placeholder="${t('搜索实例或端口','Search name or port')}"></label></div>
    <div class="grid head"><button data-act="sort" title="${title('sort')}">${title('name')} ${icon('arrow-up-down',13)}</button>
    <span>${t('状态','Status')}</span><span>${t('网络 / 端口','Network / port')}</span><span>CPU</span><span>${t('内存','Memory')}</span><span>${t('操作','Actions')}</span></div>
    <section id="items"></section><footer></footer>`)
  const input=$('.search input')
  input.value=query
  input.oninput=()=>{query=input.value;table()}
  table()
}
function table(){
  const dial=$('.dial')
  dial.style.setProperty('--amount',dial.dataset.amount+'%')
  for(const tab of document.querySelectorAll('[data-tab]'))tab.querySelector('span').textContent=list().filter(r=>tab.dataset.tab==='all'||r.state===tab.dataset.tab).length

  const shown=list().filter(r=>(filter==='all'||filter===r.state)&&(r.name+' '+r.port).includes(query.toLowerCase().trim()))
  if(sort)shown.sort((a,b)=>sort*a.name.localeCompare(b.name))
  $('#items').innerHTML=shown.map(r=>{
    const active=r.state==='on',id=r.id,m=stats(r)
    const actions=(active?tool('open',id):'')+tool('manage',id)+(active||r.state==='error'?tool('restart',id)+tool('stop',id,false,'stop'):
      r.state==='busy'?'':tool('start',id,false,'launch'))
    return `<article class="grid row">
      ${nameView(r)}<div>${badge(r)}</div>
      <div class="stat">${title(r.mode)}<small>:${r.port}</small></div>
      <div class="stat">${esc(m?.cpu||'–')}<small>${r.cpu} ${t('核','cores')}</small></div>
      <div class="stat">${esc(m?.memory.split('/')[0]||'–')}<small>${size(r.ram)}</small></div>
      <div class="tools">${actions}</div></article>`
  }).join('')||`<div class="empty">${connected===null?t('读取中…','Loading…'):!connected?t('无法读取实例，请检查 Docker','Cannot load desktops. Check Docker.'):t('没有匹配的实例','No matching desktops')}${filter!=='all'||query?` <button data-act="clear">${t('清除筛选','Clear filters')}</button>`:''}</div>`
  $('footer').innerHTML=`<span>${t('共 '+shown.length+' 个实例',shown.length+' desktops')}</span><span class="push">${icon('clock-3',13)}${t('更新于','Updated')} ${updated}</span>`
}
function secondary(){
  const item=(sym,label,detail,btn='')=>`<div class="item">${icon(sym,19)}<div>${label}<small>${detail}</small></div>${btn}</div>`
  const entries=(op,info)=>list().map(r=>item(symbols[op],r.name,info(r),tool(op,r.id)))
  const rowsFor={
    images:()=>entries('image',r=>esc(r.image||t('尚无镜像','No image'))+' · '+title(r.template)),
    backup:()=>entries('snap',r=>(r.backupCount??'–')+' '+t('份备份','backups')+' · '+(r.auto?esc(r.at)+' '+esc(r.zone):t('自动备份关闭','Schedule off'))),
    trash:()=>rows.filter(r=>r.state==='trash').map(r=>item('trash-2',`<button data-act="manage" data-id="${r.id}">${r.name}</button>`,title(r.template)+' · :'+r.port,`<div class="tools">${tool('restore',r.id)}${tool('purge',r.id,false,'red')}</div>`)),
    logs:()=>entries('log',r=>title(r.state)+' · '+title(r.mode)),
    prefs:()=>[item('settings',t('新实例默认值','New desktop defaults'),esc(preferences?.values.timezone||'–'),tool('prefs'))]
  }
  $('main').insertAdjacentHTML('beforeend',`<section class="secondary">${rowsFor[section]().join('')||`<p class="empty">${t('暂无记录','No entries')}</p>`}</section>`)
}
function manage(r){
  selected=r.id
  const routes=r.state==='trash'?['restore','purge']:['edit','net',...(r.state==='on'?['probe']:[]),'apps','image','files','snap','log','clone']
  const m=stats(r)
  const details=[
    [t('项目','Project'),r.project],[t('桌面地址','Desktop address'),'127.0.0.1:'+r.port],
    [t('CPU 用量','CPU usage'),esc(m?.cpu||'–')],[t('内存用量','Memory usage'),esc(m?.memory||'–')],
    ...metrics.filter(x=>r.state==='on'&&x.name===r.name).flatMap(x=>[
      [esc(x.service)+' · '+t('网络 I/O','Network I/O'),esc(x.network_io)],
      [esc(x.service)+' · '+t('磁盘 I/O','Block I/O'),esc(x.block_io)],
      ...(x.service==='desktop'?[]:[[esc(x.service)+' · CPU',esc(x.cpu)],[esc(x.service)+' · '+t('内存','Memory'),esc(x.memory)]])
    ]),
    [t('资源上限','Limits'),r.cpu+' '+t('核','cores')+' · '+size(r.ram)],
    [t('共享内存','Shared memory'),size(r.shm)],[title('mode'),title(r.mode)],
    ...(r.upstream==='tailscale'?[[title('upstream'),'Tailscale'],[title('exitNode'),esc(r.exitNode||'–')],[title('killSwitch'),t('开启','On')],[title('allowLAN'),t('关闭','Off')]]:r.mode==='gateway'?[[title('profile'),esc(r.profile||title('manual'))],[title('host'),esc(r.host)],[title('proxyPort'),r.proxyPort]]:[]),
    [title('language'),r.language],[title('scale'),r.scale+'×'],[title('zone'),esc(r.zone)],
    [title('graphics'),title('graphics_'+r.graphics)],[title('threads'),r.threads],[title('fps'),r.fps],
    [title('auto'),r.auto?esc(r.at)+' · '+title('keep')+' '+r.keep:t('关闭','Off')]
  ]
  panel.innerHTML=`<div class="line"><h2 id="panel-title">${title('manage')}</h2>${tool('close')}</div>
    <div class="summary">${wallpaper(r)}<div><b>${r.name}</b><small>${title(r.template)} · :${r.port}</small></div>${badge(r)}</div>
    <div class="links">${routes.map(k=>`<button ${k==='clone'&&(r.state==='busy'||!r.image)?'disabled':''} data-act="${k}" data-id="${r.id}">${icon(symbols[k],19)} ${title(k)}${icon('chevron-right',14)}</button>`).join('')}</div>
    ${r.steps?.length?`<ol class="progress">${r.steps.map(k=>`<li>${esc(local(k))}</li>`).join('')}</ol>`:''}
    <dl>${details.map(([k,v])=>`<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>
    <div class="danger" ${r.state==='trash'?'hidden':''}>${tool('remove',r.id,true,'red')}${r.state!=='off'?`<small>${t('请先停止实例','Stop the desktop first')}</small>`:''}</div>`
  panel.querySelector('.red').disabled=r.state!=='off'
  if(!panel.open)panel.showModal()
}
function dialog(label,body,action,submit,danger=false){
  modal.onclose=null
  modal.innerHTML=`<form><div class="line"><h2 id="modal-title">${label}</h2><button type="button" data-act="close" class="tool" aria-label="${title('close')}">${icon('x')}</button></div>
    ${body}<p class="red" role="alert"></p><div class="tools"><button type="button" data-act="close" class="border" autofocus>${title(action?'cancel':'close')}</button>
    ${action?`<button class="primary ${danger?'destructive':''}">${title(action)}</button>`:''}</div></form>`
  modal.querySelector('form').onsubmit=e=>{
    e.preventDefault()
    if(!action)return
    const data=Object.fromEntries(new FormData(e.target))
    busy(async()=>{
      const issue=await submit(data)
      if(issue)return issue
      if(e.target.isConnected)modal.close()
    })
  }
  mountPickers(modal)
  if(!modal.open)modal.showModal()
  modal.scrollTop=0
}

function notify(message='',error=false){
  const n=$('#notice')
  n.textContent=message
  n.hidden=!message
  n.classList.toggle('error',error)
}
async function request(path,data){
  const headers={'Content-Type':'application/json','X-AICage':'1'}
  if(data?.action==='upload')headers['X-Upload']='1'
  const response=await fetch('/api/'+path,data?{method:'POST',headers,body:JSON.stringify(data)}:undefined)
  const result=await response.json()
  if(!response.ok)throw Error(result.error||t('请求失败','Request failed'))
  return data?result.result:result
}
const api=(r,action,extra={})=>request('action',{name:r.name,project:r.project,confirm:r.name,action,...extra})
function connection(){
  $('.connection').textContent=connected===null?t('连接中','Connecting'):connected?t('本机已连接','Connected'):t('连接失败','Disconnected')
  $('.host .dot').classList.toggle('offline',!connected)
  $('#arch').textContent=host
}
function repaint(){
  if(panel.open){
    const r=byId(selected)
    if(r){
      const focus=panel.contains(document.activeElement)?document.activeElement.dataset.act:null
      manage(r)
      if(focus)panel.querySelector('[data-act="'+focus+'"]')?.focus({preventScroll:true})
    }else panel.close()
  }
  if(section!=='home')return render()
  $('.overview').outerHTML=overview()
  table()
}
async function refresh(){
  const id=++revision
  try{
    const result=await request('instances')
    if(id!==revision)return
    rows=result.map(rowData)
    connected=true
  }catch{
    if(id!==revision)return
    connected=false
    rows=[]
  }
  connection()
  repaint()
}
let sampling=false
async function sample(){
  if(sampling)return
  sampling=true
  try{
    metrics=await request('stats')
    updated=now()
    const values=totals()
    for(const key of ['cpu','mem']){
      if(!Number.isFinite(values[key]))continue
      const points=historyPoints[key]
      points.push(values[key])
      if(points.length>33)points.shift()
    }
  }catch{metrics=[];updated=t('采样失败','Sample failed')}
  finally{sampling=false;repaint()}
}
async function mutate(r,action){
  if(pending.has(r.id))return
  pending.add(r.id)
  panel.close()
  notify()
  const progress=['start','restart'].includes(action)?setInterval(refresh,1200):null
  try{
    await refresh()
    await api(r,action==='restore'?'recover':action,{erase:action==='purge'})
    notify(r.name+' · '+title(action)+t('成功',' completed'))
    if(action==='restore'){section='home';filter='all';query='';layout()}
  }catch(e){notify(r.name+' · '+e.message,true)}
  finally{pending.delete(r.id);clearInterval(progress);await refresh();sample()}
}
async function busy(task,message=t('处理中…','Working…')){
  const form=modal.querySelector('form')
  if(form.inert)return
  const alert=form.querySelector('[role=alert]')
  alert.textContent=message
  form.inert=true
  modal.oncancel=e=>e.preventDefault()
  try{
    const issue=await task()
    alert.textContent=issue||''
  }catch(e){alert.textContent=e.message}
  finally{form.inert=false;modal.oncancel=null}
}
async function run(action,r,template){
  if(['create','edit','clone','prefs','net'].includes(action))return configure(action,r,template)
  if(!r)return
  if(action==='manage')return manage(r)
  if(action==='open'&&r.state==='on'){
    const url='http://127.0.0.1:'+Number(r.port)+'/'
    const child=desktopWindow()
    if(child)child.location.replace(url)
    else window.open(url,'_blank','noopener,noreferrer')
  }
  const views={files,apps:software,image:images,snap:archives,log:diagnostics,probe:probe}
  if(views[action])return views[action](r)
  if(action==='start'&&r.state==='off')return mutate(r,action)
  const messages={
    remove:t('保留实例配置与数据，可从回收站恢复。','Settings and data are kept. Restore this desktop from Trash.'),
    restore:t('恢复后实例保持停止状态。','The restored desktop will stay stopped.'),
    purge:t('永久删除个人目录和身份卷，已有备份保留。','Permanently delete home and identity volumes. Existing backups are kept.'),
    stop:t('未保存的工作可能会丢失。','Unsaved work may be lost.')
  }
  if(!['stop','restart','remove','restore','purge'].includes(action))return
  confirmAction(action,r.name,messages[action]||messages.stop,()=>mutate(r,action),action==='purge'?r.name:null)
}
function confirmAction(action,subject,message,onAccept,match=null){
  const box=$('#confirm')
  const danger=['stop','purge','remove','deleteBackup','deleteTag','uninstall','unmount'].includes(action)
  box.innerHTML=`<form><h2 id="confirm-title">${title(action)}</h2><p><b></b></p><p class="warning"></p>
    <label ${match===null?'hidden':''}>${t('输入以下内容确认','Type to confirm')} <strong></strong><input name="match" autocomplete="off"></label>
    <div class="tools"><button type="button" autofocus class="border">${title('cancel')}</button>
    <button class="primary ${danger?'destructive':''}">${title(action)}</button></div></form>`
  box.querySelector('b').textContent=subject
  box.querySelector('.warning').textContent=message
  const input=box.querySelector('input'),ok=box.querySelector('.primary')
  box.querySelector('strong').textContent=match||''
  input.oninput=()=>{ok.disabled=match!==null&&input.value!==match}
  input.oninput()
  box.querySelector('.border').onclick=()=>box.close()
  box.querySelector('form').onsubmit=e=>{
    e.preventDefault()
    if(match!==null&&input.value!==match)return
    box.close()
    onAccept()
  }
  box.showModal()
  if(match!==null)input.focus()
}
function collapse(){
  document.body.classList.remove('expanded')
  $('#shade').hidden=true
}
function locales(open){
  $('#choices').hidden=!open
  $('[data-act="lang"]').setAttribute('aria-expanded',String(open))
}
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!modal.open&&!panel.open){collapse();locales(false)}
})
document.addEventListener('click',e=>{
  const btn=e.target.closest('button')
  if(!e.target.closest('.locale'))locales(false)
  if(e.target===$('#shade'))return collapse()
  if(!btn)return
  const {section:key,locale,act,tab,id,template}=btn.dataset
  if(key){section=key;filter='all';query='';collapse();layout();return}
  if(locale!==undefined){en=locale==='1';store.set('lang',en?'en':'zh');layout();return}
  if(tab){filter=tab;render();return}
  if(!act||btn.closest('#modal,#confirm')&&act!=='close')return
  switch(act){
    case 'lang':locales($('#choices').hidden);break
    case 'nav':
      if(matchMedia('(max-width:900px)').matches){
        document.body.classList.toggle('expanded')
        $('#shade').hidden=!document.body.classList.contains('expanded')
      }else document.body.classList.toggle('compact')
      break
    case 'theme':dark=!dark;store.set('theme',dark?'dark':'light');layout();break
    case 'sort':sort=sort===1?-1:1;table();break
    case 'clear':query='';filter='all';render();break
    case 'refresh':refresh().then(sample);$('[data-act="refresh"] img').animate([{transform:'rotate(0)'},{transform:'rotate(360deg)'}],400);break
    case 'close':btn.closest('dialog').close();break
    default:Promise.resolve(run(act,id===''||id===undefined?null:byId(id),template)).catch(e=>notify(e.message,true))
  }
})

document.addEventListener('DOMContentLoaded',async()=>{
  layout()
  request('host').then(data=>{host=data.arch;connection()}).catch(()=>{})
  request('defaults').then(data=>{preferences=data;if(section==='prefs')render()}).catch(()=>{})
  await refresh()
  sample()
  setInterval(()=>{if(!document.hidden&&!pending.size)refresh()},6000)
  setInterval(()=>{if(!document.hidden)sample()},12000)
})
