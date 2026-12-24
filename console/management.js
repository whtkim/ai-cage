function viewButton(key,disabled=false,index=0){
  const button=tool(key,index,false,['deleteTag','uninstall','unmount','deleteBackup'].includes(key)?'red':'')
  return disabled?button.replace('<button ','<button disabled '):button
}
function entryRow(label,detail,buttons=''){
  return `<div class="item"><div>${label}<small>${detail}</small></div><div class="tools">${buttons}</div></div>`
}
Object.assign(words,{invalid:['校验异常','Invalid'],pull:['拉取 GHCR 镜像','Pull from GHCR'],derive:['构建原生应用镜像','Build native apps']})
Object.assign(symbols,{pull:'cloud-download',derive:'package-plus'})
function imageHint(r){
  if(!r.image)return t('尚未准备镜像','No image yet')
  return r.state==='off'?t('已停止 · 变更在下次启动生效','Stopped · Applies on next start'):t('只读 · 停止实例后可修改','Read only · Stop to make changes')
}
function software(r){
  dialog(title('apps'),`<p>${imageHint(r)}</p><section id="software"></section>`)
  if(!r.image)return
  const root=$('#software')
  async function load(){
    const {items,image}=await api(r,'catalog')
    root.innerHTML=items.map(({name,version},i)=>entryRow(esc(name),esc(version||t('未安装','Not installed')),
      (version?['upgrade','uninstall']:['install']).map(op=>viewButton(op,r.state!=='off',i)).join(''))).join('')
    root.onclick=e=>{
      const b=e.target.closest('[data-act]')
      if(!b||r.state!=='off')return
      const {act,id}=b.dataset,item=items[id]
      confirmAction(act,r.name+' · '+item.name,t('构建使用 Docker 网络，不经过桌面网关。','Builds use Docker networking outside the desktop gateway.'),()=>busy(async()=>{
        const out=await api(r,'software',{image,package:item.id,operation:act==='uninstall'?'remove':act})
        root.previousElementSibling.textContent=out.changed?title(act)+t('成功 · 下次启动生效',' complete · Applies on next start'):t('软件版本未变化','Version unchanged')
        await refresh()
        await load()
      },t('构建并校验镜像…','Building and verifying image…')))
    }
  }
  busy(load)
}
function images(r){
  dialog(title('image'),'<section id="versions"></section>')
  const root=$('#versions')
  async function load(){
    const items=await api(r,'images')
    const current=items.find(i=>i.role==='current')?.id
    const locked=r.state!=='off'||(!current&&items.length>0)
    const controls=['pull','derive','build'].map(k=>viewButton(k,locked)).join('')
    root.innerHTML=`<div class="line"><p>${imageHint(r)}</p>${controls}</div>`+items.map((item,i)=>{
      const buttons=(item.role==='previous'?['rollback']:item.role==='other'?['switch','deleteTag']:[]).map(k=>viewButton(k,locked||!current,i)).join('')
      return entryRow(esc(item.tag),[title(item.role),esc(item.id.slice(7,19)),(item.size/2**30).toFixed(2)+' GiB',new Date(item.created).toLocaleString(en?'en-US':'zh-CN')].join(' · '),buttons)
    }).join('')
    root.onclick=e=>{
      const btn=e.target.closest('[data-act]')
      if(!btn||locked)return
      const {act,id}=btn.dataset
      const build=['build','pull','derive'].includes(act),target=build?null:items[id]
      const message=build?t('按模板替换当前镜像，后装软件不会保留。使用 Docker 网络，个人目录保持不变。','Replace the image from the template using Docker networking. Added packages are excluded. Home is preserved.'):
        act==='deleteTag'?t('仅删除闲置标签。','Delete this unused tag only.'):t('下次启动生效，个人目录不变。','Applies on next start. Home data stays unchanged.')
      confirmAction(act,r.name+' · '+(build?title(r.template):target.tag),message,()=>busy(async()=>{
        await api(r,'image',{operation:act==='deleteTag'?'delete':act,current,tag:target?.tag,id:target?.id,check:act==='deleteTag'?target.tag:undefined})
        await refresh()
        r=byId(r.id)||r
        await load()
      },title(act)+'…'),act==='deleteTag'?target.tag:null)
    }
  }
  busy(load)
}
function probe(r){
  if(r.state!=='on')return
  dialog(title('probe'),`<div class="probePanel">
    <div class="probeTarget">${icon('globe',21)}<div><strong>example.com</strong><small>IPv4 DNS · HTTPS</small></div><span>${title(r.mode)}</span></div>
    <label class="probeCheck"><span>${t('查询出口 IPv4','Check public IPv4')}<small>api.ipify.org</small></span><input type="checkbox" name="ip" role="switch"></label>
    <div id="results" role="status"></div></div>`)
  const bar=modal.querySelector('form>.tools')
  bar.insertAdjacentHTML('beforeend',`<button type="button" class="primary" id="probe">${icon('activity')}${title('test')}</button>`)
  const ip=modal.querySelector('[name=ip]'),results=$('#results')
  ip.onchange=()=>results.replaceChildren()

  $('#probe').onclick=()=>busy(async()=>{
    results.replaceChildren()
    const checks=await api(r,'probe',{publicIP:ip.checked})
    const labels={lockdown:t('默认丢弃规则','Drop policy'),route:t('网关路由','Gateway route'),dns:'IPv4 DNS',https:'HTTPS',ip:t('出口 IPv4','Public IPv4'),exitNode:title('exitNode')}
    results.innerHTML=Object.entries(checks).map(([k,v])=>
      `<div class="probeResult">${labels[k]}<span class="${v?'':'failed'}">${v?(k==='ip'?esc(v):t('通过','Passed')):t('失败','Failed')}</span></div>`).join('')
  })
}
function diagnostics(r){
  dialog(title('log'),`<div class="logTools">
    <select id="source" aria-label="${title('log')}"><option value="desktop">${t('桌面','Desktop')}</option>${r.mode==='gateway'?`<option value="net">${title('gateway')}</option>`:''}</select>
    <input id="searchLog" type="search" placeholder="${t('筛选日志','Filter logs')}">
    ${tool('pause')}${tool('exportLog')}</div>
    <pre id="lines"></pre><div class="line"><small id="count"></small>${tool('check','',true,'border')}</div><div id="report"></div>`)
  const source=$('#source'),out=$('#lines'),query=$('#searchLog')
  const pause=modal.querySelector('[data-act=pause]'),save=modal.querySelector('[data-act=exportLog]')
  let paused=false,lines=[],visible=[]
  function draw(){
    visible=lines.filter(s=>s.toLowerCase().includes(query.value.toLowerCase().trim()))
    const follow=out.scrollHeight-out.scrollTop-out.clientHeight<30
    out.textContent=visible.join('\n')||(lines.length?t('没有匹配的日志','No matches'):t('暂无容器日志','No container logs'))
    if(follow)out.scrollTop=out.scrollHeight
    save.disabled=!visible.length
    $('#count').textContent=(paused?t('已暂停','Paused'):t('自动刷新','Auto refresh'))+' · '+visible.length+' / '+lines.length
  }

  let seq=0,timer
  const count=$('#count'),report=$('#report')
  async function update(){
    clearTimeout(timer)
    const id=++seq
    try{
      const result=await api(r,'logs',{service:source.value})
      if(id!==seq)return
      lines=result
      draw()
    }catch(e){if(id===seq)count.textContent=e.message}
    finally{if(modal.open&&out.isConnected&&!paused&&id===seq)timer=setTimeout(update,3000)}
  }
  query.oninput=draw
  source.onchange=()=>{lines=[];draw();update()}
  pause.onclick=()=>{
    paused=!paused
    pause.innerHTML=icon(paused?'play':'pause')
    pause.setAttribute('aria-label',title(paused?'resume':'pause'))
    clearTimeout(timer)
    seq++
    if(paused)draw()
    else update()
  }
  save.disabled=true
  save.onclick=()=>download(new Blob([visible.join('\n')+'\n']),r.name+'-'+source.value+'.log')
  modal.querySelector('[data-act=check]').onclick=()=>busy(async()=>{
    const data=await api(r,'health')
    report.innerHTML=Object.entries(data).map(([label,v])=>entryRow(esc(local(label)),esc(local(v)))).join('')
  })
  modal.addEventListener('close',()=>{seq++;clearTimeout(timer)},{once:true})
  update()
}
