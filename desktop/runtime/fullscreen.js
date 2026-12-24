// The remote canvas keeps keyboard focus after the user's fullscreen gesture.
;(()=>{
  function mount(){
    if(!document.fullscreenEnabled||document.getElementById('aicage-expand'))return
    const button=document.createElement('button')
    button.id='aicage-expand'
    button.type='button'
    const zh=navigator.language.startsWith('zh')
    button.style.cssText='position:fixed;right:12px;top:8px;z-index:2147483646;border:0;background:#102426cf;color:white;padding:0;width:32px;height:32px;border-radius:6px;font:20px/1 sans-serif;cursor:pointer;transition:opacity .15s'
    function sync(){
      const full=!!document.fullscreenElement
      button.textContent=full?'↙':'⛶'
      button.title=full?(zh?'退出全屏':'Exit fullscreen'):(zh?'全屏':'Fullscreen')
      button.setAttribute('aria-label',button.title)
      button.style.opacity=button.matches(':hover,:focus-visible')?'1':full?'0':'.65'
    }
    button.onclick=async event=>{
      event.stopPropagation()
      button.blur()
      try{
        if(document.fullscreenElement)await document.exitFullscreen()
        else await document.documentElement.requestFullscreen({navigationUI:'hide'})
      }catch{button.title=zh?'请使用浏览器全屏菜单':'Use browser fullscreen'}
    }
    for(const type of ['mouseenter','mouseleave','focus','blur'])button.addEventListener(type,sync)
    document.addEventListener('fullscreenchange',sync)
    document.body.append(button)
    sync()
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',mount,{once:true})
  else mount()
})();
