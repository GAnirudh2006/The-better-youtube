document.querySelectorAll('img').forEach(img=>{
  const fallback=()=>{if(img.naturalWidth>=150) return
  if(img.src.endsWith('/mqdefault.jpg')) img.src=img.src.replace('/mqdefault.jpg','/hqdefault.jpg')
  else img.hidden=true}
  img.addEventListener('error',fallback)
  img.addEventListener('load',fallback)
  if(img.complete) fallback()
})
const visit=document.querySelector('#record')
if(visit && !document.referrer.endsWith('/activity/saved') && !document.referrer.endsWith('/activity/liked')){
 const nav=performance.getEntriesByType('navigation')[0]
 if(!nav?.redirectCount && nav?.type!=='back_forward'){
 fetch(visit.action,{method:'POST',body:new FormData(visit),keepalive:true})
 }
}
