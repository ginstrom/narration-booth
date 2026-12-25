// Full runs use their own recorder. Cue changes never interrupt the stream.
const runDialog=$('runDialog'),runAudio=$('runAudio')
let runCapture,runUpload,runTimer,runStart,runSettings
function clock(seconds){
 const s=Math.floor(seconds)
 return Math.floor(s/60)+':'+String(s%60).padStart(2,'0')
}
function action(label,handler){
 const button=document.createElement('button')
 button.textContent=label;button.onclick=handler
 return button
}
function runError(error){$('runError').textContent=error.message}
function runBusy(value){
 lock(value)
 $('runClose').disabled=value
 $('setup').hidden=value
 $('liveRun').hidden=!value
 $('runRetry').hidden=true
}
runDialog.oncancel=e=>{if(locked)e.preventDefault()}
runDialog.onclose=()=>runAudio.pause()
$('runClose').onclick=()=>runDialog.close()
$('openRun').onclick=async()=>{
 pausePlayers();stopReading()
 runDialog.showModal()
 $('target').value=localStorage.getItem('target-'+state.episode)||10
 await listRuns()
}
async function listRuns(){
 try{
  const names=await request('runs')
  $('runList').replaceChildren(...names.map((name,j)=>new Option('Run '+(names.length-j)+' · '+new Date(Number(name)/1e6).toLocaleString(),name)))
  $('pastRuns').hidden=!names.length
  if(names.length)await reviewRun()
 }catch(e){runError(e)}
}
$('runList').onchange=reviewRun
async function reviewRun(){
 const name=$('runList').value
 const path='runs/'+name
 runAudio.pause();$('runCues').replaceChildren()
 try{
  const report=await request(path)
  if(name!==$('runList').value)return
  runAudio.src='/'+path+'/audio'
  const {duration,target,sections,cues,total}=report
  $('runSummary').textContent=clock(duration)+' / '+clock(target)+' target · '+cues.length+' of '+total+' cues · '+(report.notes?'Notes only':'Script')
  $('breakdown').textContent=sections.map(s=>(s.chapter||'Opening')+' '+clock(s.end-s.start)).join('　·　')
  for(const cue of cues){
   const row=$('runCues').insertRow()
   row.insertCell().append(action('▶ '+cue.id,()=>{
    runAudio.src='/'+path+'/'+cue.id;runAudio.play().catch(runError)
   }))
   row.insertCell().textContent=clock(cue.start)+' · '+cue.text
   const mark=action(cue.weak?'★ Weak':'☆ Mark',async()=>{
    mark.disabled=true
    try{
     const result=await request(path+'/'+cue.id,'')
     mark.textContent=result.weak?'★ Weak':'☆ Mark'
    }catch(e){runError(e)}
    finally{mark.disabled=false}
   })
   row.insertCell().append(mark)
   const n=state.lines.findIndex(c=>c.id===cue.id)
   const cell=row.insertCell()
   if(n<0)cell.textContent='Removed'
   else{
    const practice=action('Practice',()=>{
     runDialog.close();$('hide').checked=false;$('hide').onchange()
     go(n);$('line').scrollIntoView({block:'center'})
    })
    cell.append(practice)
    if(state.lines[n].text!==cue.text)cell.append(' Script changed')
   }
  }
 }catch(e){runError(e)}
}
$('wholeRun').onclick=()=>{
 runAudio.src='/runs/'+$('runList').value+'/audio';runAudio.play().catch(runError)
}
function runElapsed(){return (performance.now()-runStart)/1000}
function tickRun(){
 const sec=runElapsed(),index=runSettings.starts.length-1
 let first=index
 while(first&&state.lines[first-1].chapter===state.lines[index].chapter)first--
 $('runClock').textContent=clock(sec)+' / '+clock(runSettings.target)+' · Section '+clock(sec-runSettings.starts[first])
 $('runClock').classList.toggle('over',sec>=runSettings.target)
 if(sec>=7200)finishRun()
}
function runCue(){
 const index=runSettings.starts.length-1,line=state.lines[index]
 $('runHeading').textContent=(index+1)+' / '+state.lines.length+' · '+line.chapter
 $('prompt').textContent=runSettings.notes?(line.note||line.chapter||'Cue '+line.id):line.text
 $('advance').disabled=index===state.lines.length-1
 tickRun()
}
$('advance').onclick=()=>{
 if(runCapture?.state==='recording'&&!$('advance').disabled){
  runSettings.starts.push(runElapsed());runCue()
 }
}
function finishRun(){
 if(runCapture?.state!=='recording')return
 clearInterval(runTimer)
 $('advance').disabled=$('finishRun').disabled=true
 runCapture.stop()
}
$('finishRun').onclick=finishRun
$('beginRun').onclick=async()=>{
 if(!$('target').reportValidity())return
 const target=Math.round(Number($('target').value)*60)
 localStorage.setItem('target-'+state.episode,$('target').value)
 runAudio.pause();runBusy(true)
 $('runError').textContent='';$('prompt').textContent='Waiting for microphone…'
 $('runClock').textContent=$('runHeading').textContent=''
 let mic
 try{
  mic=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:false,autoGainControl:false}})
  runCapture=new MediaRecorder(mic,{audioBitsPerSecond:192000})
  const parts=[]
  runSettings={target,notes:$('notesOnly').checked,starts:[0]}
  runCapture.ondataavailable=e=>parts.push(e.data)
  runCapture.onstop=()=>{
   clearInterval(runTimer);mic.getTracks().forEach(t=>t.stop())
   runUpload=new Blob([JSON.stringify(runSettings)+'\n',...parts])
   saveRun()
  }
  runCapture.start(1000);runStart=performance.now()
  $('finishRun').disabled=false;runCue();runTimer=setInterval(tickRun,100)
 }catch(e){mic?.getTracks().forEach(t=>t.stop());runBusy(false);runError(e)}
}
async function saveRun(){
 URL.revokeObjectURL($('backupRun').href)
 $('prompt').textContent='Saving…';$('runRetry').hidden=true;$('runError').textContent=''
 try{
  await request('runs',runUpload)
  runUpload=null;runBusy(false);await listRuns()
 }catch(e){
  runError(e);$('prompt').textContent='Recording still in memory'
  $('runRetry').hidden=false;$('retryRun').disabled=false
  $('backupRun').href=URL.createObjectURL(runUpload.slice(JSON.stringify(runSettings).length+1))
 }
}
$('retryRun').onclick=saveRun
document.addEventListener('keydown',e=>{
 if(runCapture?.state==='recording'&&['ArrowRight','Space'].includes(e.code)){
  e.preventDefault()
  if(!e.repeat)(e.code==='Space'?finishRun():$('advance').click())
 }
})
