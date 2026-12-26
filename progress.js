const panel=$('progressDialog')
$('closeProgress').onclick=()=>panel.close()
$('openProgress').onclick=async()=>{
 pausePlayers();stopReading();$('runAudio').pause()
 panel.showModal()
 await loadProgress()
}
function studyLink(id,text){
 const link=document.createElement('a')
 link.href='/practice/cues?exercise='+id;link.textContent=text
 return link
}
async function addPrompt(details){
 try{
  const {id}=await request('exercises',JSON.stringify(details))
  await loadProgress()
  document.getElementById('exercise-'+id)?.scrollIntoView({block:'center'})
 }catch(e){$('progressError').textContent=e.message}
}
$('addMonthly').onclick=()=>addPrompt({step:'monthly',key:$('fixedLine').value})
function renderMonths({months,types,skipped}){
 const table=$('months')
 table.replaceChildren()
 const head=table.createTHead().insertRow()
 for(const text of ['Month','Takes',...types]){
  const cell=document.createElement('th');cell.textContent=text;head.append(cell)
 }
 const body=table.createTBody()
 for(const month of Object.keys(months).sort().reverse()){
  const row=body.insertRow(),counts=months[month]
  row.insertCell().textContent=month
  row.insertCell().textContent=counts.takes
  for(const type of types){
   const value=counts[type]||0
   row.insertCell().textContent=value?value+' ('+Math.round(value*100/counts.takes)+'%)':'0'
  }
 }
 table.hidden=!body.rows.length
 $('trendNote').textContent=(table.hidden?'Diagnose a solo take to start tracking pronunciation.':'Each column counts solo takes flagged for that issue. Only the latest diagnosis per take counts.')+(skipped?' Unreadable logs skipped · '+skipped:'')
}
function renderTasks(exercises){
 const body=$('tasks')
 body.replaceChildren()
 for(const task of exercises.sort((a,b)=>Number(b.due)-Number(a.due))){
  const row=body.insertRow()
  row.id='exercise-'+task.id
  const monthly=task.step==='monthly'
  row.insertCell().textContent=monthly?'Monthly · '+task.source:'Drill · '+task.source
  const text=row.insertCell()
  text.textContent=task.text
  const label=document.createElement('p')
  label.textContent=[task.voice,task.target!==task.text?task.target:'',task.note].filter(Boolean).join(' · ')
  text.append(label)
  const cell=row.insertCell()
  cell.textContent=task.due?'Due now':'Next · '+task.next
  cell.append(document.createElement('br'),studyLink(task.id,task.recordings.length?'Review or retest':'Record'))
  if(task.recordings.length){
   const details=document.createElement('details'),summary=document.createElement('summary')
   summary.textContent='Recordings ('+task.recordings.length+')'
   details.append(summary)
   for(const {name,recorded,latest} of task.recordings.slice().reverse()){
    const p=document.createElement('p')
    const listen=action('▶ '+new Date(recorded).toLocaleString(),()=>{
     const player=$('compareAudio')
     player.src='/study/'+task.id+'/'+name+'?mode='+$('mode').value
     player.hidden=false;player.play().catch(e=>$('progressError').textContent=e.message)
    })
    p.append(listen)
    if(latest)p.append(' '+[latest.summary,...latest.issues.map(v=>v.phrase+' · '+v.type+' · '+v.suggestion)].join(' '))
    details.append(p)
   }
   text.append(details)
  }
 }
 $('emptyTasks').hidden=!!exercises.length
}
panel.onclose=()=>$('compareAudio').pause()
async function loadProgress(){
 $('progressError').textContent=''
 try{
  const data=await request('progress')
  renderMonths(data);renderTasks(data.exercises)
  const phrases=$('phrases')
  phrases.replaceChildren()
  for(const issue of data.phrases){
   const row=phrases.insertRow()
   row.insertCell().textContent=issue.count>1?issue.count+' takes':'Once'
   row.insertCell().textContent=issue.type
   row.insertCell().textContent=issue.phrase+' · '+issue.suggestion
   const existing=data.exercises.find(e=>e.step==='drill'&&e.text===issue.phrase&&e.source===issue.type&&e.voice===issue.voice&&e.target===issue.target)
   row.insertCell().append(existing?studyLink(existing.id,'Open drill'):action('Add drill',()=>addPrompt({step:'drill',type:issue.type,phrase:issue.phrase})))
  }
  $('phraseList').hidden=!data.phrases.length
  const menu=$('fixedLine')
  menu.replaceChildren(...state.lines.map(v=>new Option(v.id+' · '+v.text,v.id)))
  menu.value=state.lines[i].id
 }catch(e){$('progressError').textContent=e.message}
}
if(rehearsal&&location.hash==='#progress'){
 window.addEventListener('load',async()=>{
  await initialLoad
  if(state)$('openProgress').click()
 })
}
