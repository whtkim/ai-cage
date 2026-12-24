// Keep the original controls for validation, form submission and change handlers.
function mountPickers(root){
  for(const input of root.querySelectorAll('select, input[data-choices]')){
    if(input.dataset.picker)continue
    input.dataset.picker='true'
    const editable=input.tagName==='INPUT'
    const trigger=editable?input:document.createElement('button')
    const label=input.getAttribute('aria-label')||input.closest('label')?.firstChild.textContent.trim()||''
    const source=editable?document.getElementById(input.dataset.choices):input
    const popup=document.createElement('div')
    popup.id='options-'+(++mountPickers.serial)
    popup.className='optionList'
    popup.setAttribute('role','listbox')
    popup.setAttribute('aria-label',label)
    trigger.classList.add('picker')
    trigger.setAttribute('role','combobox')
    trigger.setAttribute('aria-expanded','false')
    trigger.setAttribute('aria-haspopup','listbox')
    if(editable)trigger.setAttribute('autocomplete','off')
    else{
      trigger.type='button'
      trigger.setAttribute('aria-label',label)
      input.before(trigger)
      input.hidden=true
      const sync=()=>{
        trigger.textContent=input.selectedOptions[0]?.text||''
        trigger.disabled=input.disabled
      }
      sync()
      input.addEventListener('change',sync)
      input.addEventListener('invalid',event=>{
        event.preventDefault()
        trigger.focus()
        show()
      })
      new MutationObserver(sync).observe(input,{attributes:true,childList:true,subtree:true})
      input.refreshLabel=sync
    }
    let active,options,listeners,prefix='',lastKey=0
    function hide(){
      listeners?.abort()
      popup.remove()
      trigger.setAttribute('aria-expanded','false')
      trigger.removeAttribute('aria-controls')
      trigger.removeAttribute('aria-activedescendant')
    }
    function highlight(index){
      popup.children[active]?.classList.remove('highlight')
      active=index
      const item=popup.children[index]
      if(!item)return
      item.classList.add('highlight')
      trigger.setAttribute('aria-activedescendant',item.id)
      if(item.offsetTop<popup.scrollTop)popup.scrollTop=item.offsetTop
      else if(item.offsetTop+item.offsetHeight>popup.scrollTop+popup.clientHeight)
        popup.scrollTop=item.offsetTop+item.offsetHeight-popup.clientHeight
    }
    function choose(index){
      const option=options[index]
      if(!option||option.disabled)return
      hide()
      trigger.focus({preventScroll:true})
      if(input.value===option.value)return
      input.value=option.value
      input.refreshLabel?.()
      input.dispatchEvent(new Event('input',{bubbles:true}))
      input.dispatchEvent(new Event('change',{bubbles:true}))
    }
    function show(filter=''){
      hide()
      options=Array.from(source.options).filter(o=>!o.hidden&&o.text.toLowerCase().includes(filter.toLowerCase()))
      if(!options.length)return
      const dialog=trigger.closest('dialog')
      popup.replaceChildren(...options.map((option,index)=>{
        const item=document.createElement('div')
        item.setAttribute('role','option')
        item.setAttribute('aria-selected',String(option.value===input.value))
        item.setAttribute('aria-disabled',String(option.disabled))
        item.textContent=option.text
        item.id=popup.id+'-'+index
        item.onclick=()=>choose(index)
        return item
      }))
      popup.onmousedown=e=>e.preventDefault()
      dialog.append(popup)
      trigger.setAttribute('aria-expanded','true')
      trigger.setAttribute('aria-controls',popup.id)
      const rect=trigger.getBoundingClientRect()
      const below=innerHeight-rect.bottom-12,above=rect.top-12
      const up=below<Math.min(options.length*36+12,260)&&above>below
      const width=Math.min(innerWidth-16,Math.max(rect.width,options.length>30?260:160))
      Object.assign(popup.style,{width:width+'px',left:Math.max(8,Math.min(rect.left,innerWidth-width-8))+'px',
        top:up?'auto':rect.bottom+5+'px',bottom:up?innerHeight-rect.top+5+'px':'auto',
        maxHeight:Math.min(260,Math.max(40,up?above:below))+'px'})
      const current=options.findIndex(o=>o.value===input.value)
      highlight(current<0?options.findIndex(o=>!o.disabled):current)
      listeners=new AbortController()
      const config={signal:listeners.signal}
      document.addEventListener('pointerdown',e=>{
        if(e.target!==trigger&&!popup.contains(e.target))hide()
      },{...config,capture:true})
      dialog.addEventListener('close',hide,config)
      dialog.addEventListener('scroll',hide,config)
      window.addEventListener('resize',hide,config)
    }
    trigger.onclick=()=>popup.isConnected?hide():show()
    trigger.onblur=hide
    if(editable)trigger.addEventListener('input',e=>{if(e.isTrusted)show(input.value.trim())})
    trigger.onkeydown=e=>{
      if(e.isComposing||e.metaKey||e.ctrlKey)return
      const open=popup.isConnected
      if(e.key==='Escape'&&open){
        e.preventDefault()
        e.stopPropagation()
        hide()
      }else if(e.key==='ArrowDown'||e.key==='ArrowUp'||(!editable&&['Home','End'].includes(e.key))){
        e.preventDefault()
        if(!open)return show()
        const step=['ArrowDown','Home'].includes(e.key)?1:-1
        let i=e.key==='Home'?-1:e.key==='End'?options.length:active
        do{i+=step}while(options[i]?.disabled)
        if(options[i])highlight(i)
      }else if((e.key==='Enter'||(!editable&&e.key===' '))&&open){
        e.preventDefault()
        choose(active)
      }else if(!editable&&e.key.length===1&&e.key!==' '){
        e.preventDefault()
        if(!open)show()
        prefix=(Date.now()-lastKey>800?'':prefix)+e.key.toLowerCase()
        lastKey=Date.now()
        const i=options.findIndex(o=>!o.disabled&&o.text.toLowerCase().includes(prefix))
        if(i>=0)highlight(i)
      }
    }
  }
}
mountPickers.serial=0

// Open synchronously from a user click. Disown the opener before loading a desktop.
function desktopWindow(){
  const w=Math.min(1600,Math.round(screen.availWidth*.94))
  const h=Math.min(1050,Math.round(screen.availHeight*.9))
  const child=window.open('about:blank','_blank',
    'popup=yes,resizable=yes,width='+w+',height='+h+',left='+Math.round((screen.availWidth-w)/2)+',top='+Math.round((screen.availHeight-h)/2))
  if(child)child.opener=null
  return child
}
