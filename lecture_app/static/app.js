const $ = id => document.getElementById(id);
const state = {session:null, socket:null, stream:null, context:null, timer:null, started:0, busy:false, stopping:false, keyReady:false, partialGeneration:0};

function toast(message) { const el=$('toast'); el.textContent=message; el.style.display='block'; clearTimeout(el._timer); el._timer=setTimeout(()=>el.style.display='none',6500); }
async function request(path, options={}) {
  const response=await fetch(path,options);
  const data=await response.json().catch(()=>({}));
  if(!response.ok) throw new Error(data.detail || `Błąd HTTP ${response.status}`);
  return data;
}
function fmt(sec) {const n=Math.floor(sec||0);return [Math.floor(n/3600),Math.floor(n/60)%60,n%60].map(x=>String(x).padStart(2,'0')).join(':');}
function text(el, value) {el.textContent=value||'';}
function paragraph(message) {const p=document.createElement('p');p.className='placeholder';p.textContent=message;return p;}
function setBusy(busy) {state.busy=busy;for(const id of ['new-btn','empty-new','start-btn','stop-btn','delete-btn'])$(id).disabled=busy;}
function dialog({title,description='',input=false,defaultValue='',confirmLabel='Zapisz',danger=false}) {
  return new Promise(resolve=>{
    const backdrop=$('dialog-backdrop'), form=$('dialog-form'), field=$('dialog-input'), confirm=$('dialog-confirm');
    text($('dialog-title'),title);text($('dialog-description'),description);
    field.hidden=!input;field.value=defaultValue;confirm.textContent=confirmLabel;confirm.className=danger?'danger':'primary';
    backdrop.hidden=false;if(input)field.focus();else confirm.focus();
    const done=value=>{backdrop.hidden=true;form.onsubmit=null;$('dialog-cancel').onclick=null;resolve(value);};
    form.onsubmit=e=>{e.preventDefault();done(input?field.value:true);};
    $('dialog-cancel').onclick=()=>done(null);
  });
}

async function loadList() {
  const sessions=await request('/api/sessions');
  const list=$('sessions');list.replaceChildren();
  if(!sessions.length) list.append(paragraph('Nie masz jeszcze żadnych wykładów.'));
  for(const item of sessions) {
    const button=document.createElement('button');button.className='session-item'+(state.session?.id===item.id?' active':'');
    const name=document.createElement('strong');name.textContent=item.title;
    const meta=document.createElement('small');meta.textContent=new Date(item.created_at).toLocaleString('pl-PL');
    button.append(name,meta);button.onclick=()=>openSession(item.id);list.append(button);
  }
}

async function openSession(id) {
  if(state.stream && state.session?.id!==id) {toast('Najpierw zakończ bieżącą transkrypcję.');return;}
  state.session=await request(`/api/sessions/${id}`);
  if(location.hash)location.hash='';
  $('settings-view').hidden=true;$('empty').hidden=true;$('session-view').hidden=false;
  text($('session-title'),state.session.title);
  text($('session-date'),new Date(state.session.created_at).toLocaleString('pl-PL'));
  const hasText=state.session.segments.length>0;
  const labels={recording:hasText?'Transkrypcja przerwana — możesz ją wznowić':'Gotowy do transkrypcji',
    stopped:'Transkrypcja zatrzymana — możesz ją wznowić',finished:'Transkrypcja zatrzymana — możesz ją wznowić'};
  if(!state.stream)text($('session-state'),labels[state.session.status]||state.session.status);
  $('start-btn').hidden=!!state.stream;
  $('start-btn').textContent=hasText?'Wznów transkrypcję':'Rozpocznij transkrypcję';
  $('stop-btn').hidden=!state.stream;
  $('download-text').href=`/api/sessions/${id}/text`;
  const transcript=$('transcript');transcript.replaceChildren();
  for(const segment of state.session.segments) appendSegment(segment);
  if(!state.stream)text($('partial'),'');
  await loadList();
  await loadAssistant(id);
}

// Lab assistant -------------------------------------------------------------

const PARTIAL_PLACEHOLDERS=new Set(['','Słucham…','Czekam na dźwięk…','Oczekiwanie na dźwięk…']);
state.assistMode='live';state.assistAbort=null;state.assistTurns=[];
const MODE_LABELS={live:'szybko',group:'pełniej',practice:'pełniej'};  // practice: merged into group, kept for old history
const MODE_STATUS={live:'Krótka odpowiedź…',group:'Pełniejsza odpowiedź…'};

function inline(parent, value) {
  // **bold**, *italic* and `code` only; everything else stays plain text.
  for(const part of value.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/)) {
    if(!part)continue;
    if(part.startsWith('**')&&part.endsWith('**')&&part.length>4){const b=document.createElement('strong');b.textContent=part.slice(2,-2);parent.append(b);}
    else if(part.startsWith('*')&&part.endsWith('*')&&part.length>2){const i=document.createElement('em');i.textContent=part.slice(1,-1);parent.append(i);}
    else if(part.startsWith('`')&&part.endsWith('`')&&part.length>2){const c=document.createElement('code');c.textContent=part.slice(1,-1);parent.append(c);}
    else parent.append(document.createTextNode(part));
  }
}
function renderAnswer(el, value) {
  el.replaceChildren();let list=null;
  for(const raw of String(value||'').split('\n')) {
    const line=raw.trimEnd();
    const heading=line.match(/^\s*(?:#+\s*)?\*\*([^*]+)\*\*\s*:?\s*$/);
    const bullet=line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/);
    if(heading){list=null;const h=document.createElement('h4');h.textContent=heading[1];el.append(h);}
    else if(bullet){if(!list){list=document.createElement('ul');el.append(list);}const li=document.createElement('li');inline(li,bullet[1]);list.append(li);}
    else if(line.trim()){list=null;const p=document.createElement('p');inline(p,line);el.append(p);}
  }
}
function setAssistMode(mode) {
  state.assistMode=mode;
  for(const button of document.querySelectorAll('.mode-toggle .mode'))button.classList.toggle('active',button.dataset.mode===mode);
}
function showMaterials(info) {
  $('subject-dir').value=info.subject_dir||'';$('focus-dir').value=info.focus_dir||'';
  const files=info.files||[], skipped=info.skipped||[];
  text($('materials-summary'),info.subject_dir||info.focus_dir
    ?`Materiały: ${files.length} plików, ok. ${Math.round((info.approx_tokens||0)/1000)} tys. tokenów${skipped.length?`, pominięte: ${skipped.length}`:''}`
    :'Materiały: wybierz folder przedmiotu');
  const list=$('materials-list');list.replaceChildren();
  for(const file of files){const li=document.createElement('li');li.textContent=`${file.group==='focus'?'★ ':''}${file.path}${file.truncated?' (ucięty)':''}`;list.append(li);}
  for(const file of skipped){const li=document.createElement('li');li.className='skip';li.textContent=`pominięty: ${file.path} — ${file.reason}`;list.append(li);}
  if(!info.subject_dir&&!info.focus_dir)$('assistant-folders').open=true;
}
function showHistory() {
  const box=$('assistant-history');box.replaceChildren();
  const turns=state.assistTurns.filter(t=>t.answer);
  text($('assistant-count'),String(turns.length));
  for(const turn of [...turns].reverse()) {
    const item=document.createElement('div');item.className='history-item';
    const q=document.createElement('div');q.className='q';
    q.textContent=`[${fmt(turn.transcript_end)}] ${turn.question||(turn.heard?`„${turn.heard.slice(0,140)}”`:'Odpowiedź na ostatnie pytanie z transkrypcji')} · ${MODE_LABELS[turn.mode]||turn.mode}`;
    const a=document.createElement('div');a.className='answer';renderAnswer(a,turn.answer);
    item.append(q,a);box.append(item);
  }
}
async function loadAssistant(id) {
  try {
    const info=await request(`/api/sessions/${id}/assistant`);
    if(state.session?.id!==id)return;
    showMaterials(info);state.assistTurns=info.turns||[];showHistory();
    if(!state.assistAbort){const last=state.assistTurns.filter(t=>t.answer).at(-1);
      state.shownAnswer=last?.answer||'';$('shot-box').hidden=true;
      if(last)renderAnswer($('assistant-answer'),last.answer);
      else $('assistant-answer').replaceChildren(paragraph('Gdy padnie pytanie (od prowadzącego albo kogoś z grupy), naciśnij Alt+Shift. Asystent przeczyta końcówkę transkrypcji i materiały przedmiotu.'));}
  } catch(err){toast('Asystent: '+err.message);}
}
async function saveFolders() {
  if(!state.session)return;
  const button=$('folders-save');button.disabled=true;text($('materials-summary'),'Wczytuję materiały…');
  try {
    const info=await request(`/api/sessions/${state.session.id}/assistant`,{method:'PUT',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({subject_dir:$('subject-dir').value,focus_dir:$('focus-dir').value})});
    showMaterials(info);toast(`Wczytano ${info.files.length} plików z materiałów.`);
  } catch(err){toast(err.message);await loadAssistant(state.session.id);}
  finally{button.disabled=false;}
}
function stopAssist() {if(state.assistAbort){state.assistAbort.abort();}}

// Live hints, as in the interview assistant: every heard fragment goes to a buffer, and after a short
// pause in speech the buffer is sent. A new hint waits at least MIN_READ_MS after the previous one finished.
const GAP_MS=1500, SPEECH_GRACE_MS=1000, MIN_READ_MS=8000;
// Off until turned on (each automatic hint is a paid request); the choice is then remembered in this browser.
state.autoHints=(()=>{try{return localStorage.getItem('autoHints')==='1';}catch{return false;}})();
state.hintsPaused=false;state.flushTimer=null;state.hintBuffer=[];state.lastAnswerDoneAt=0;state.assistAuto=false;state.missedFragments=0;
state.shownAnswer='';

function renderBuffer() {
  const value=state.hintBuffer.join(' ');const box=$('hint-buffer');
  box.textContent=value||'Pusto';box.classList.toggle('placeholder',!value);
}
function renderHintControls() {
  $('auto-hints').checked=state.autoHints;
  const pause=$('hints-pause');pause.classList.toggle('active',state.hintsPaused);
  pause.replaceChildren(document.createTextNode(state.hintsPaused?'Wznów podpowiedzi ':'Pauza '),Object.assign(document.createElement('kbd'),{textContent:'Ctrl+Alt'}));
  $('pause-note').hidden=!state.hintsPaused;
  text($('pause-note'),`⏸ Pauza: podpowiedź zostaje na ekranie. Transkrypcja trwa dalej, ale nowe fragmenty nie trafiają do bufora${state.missedFragments?` (pominięte: ${state.missedFragments})`:''}. Ctrl+Alt wznawia, Alt+Shift (albo „Podpowiedz”) odpowiada na żądanie mimo pauzy.`);
}
function cancelFlush() {clearTimeout(state.flushTimer);state.flushTimer=null;}
function scheduleFlush(ms) {cancelFlush();state.flushTimer=setTimeout(flushBuffer,ms);}
function takeBuffer() {const value=state.hintBuffer.join(' ').trim();state.hintBuffer=[];renderBuffer();return value;}
function clearBuffer() {cancelFlush();state.hintBuffer=[];renderBuffer();}
function toggleHintsPause() {
  state.hintsPaused=!state.hintsPaused;state.missedFragments=0;cancelFlush();renderHintControls();
  if(!state.hintsPaused&&state.autoHints&&state.hintBuffer.length)scheduleFlush(GAP_MS);
  toast(state.hintsPaused?'Pauza: podpowiedź zostaje na ekranie.':'Podpowiedzi na bieżąco wznowione.');
}
function setAutoHints(on) {
  state.autoHints=on;try{localStorage.setItem('autoHints',on?'1':'0');}catch{}
  if(!on)cancelFlush();else if(state.hintBuffer.length&&!state.hintsPaused)scheduleFlush(GAP_MS);
  renderHintControls();
}
function noteSegmentForHints(segmentText) {
  if(!state.session||!(segmentText||'').trim())return;
  if(state.hintsPaused){state.missedFragments++;renderHintControls();return;}
  state.hintBuffer.push(segmentText.trim());renderBuffer();
  if(state.autoHints)scheduleFlush(GAP_MS);
}
function noteSpeechForHints() {
  // The speaker is still talking: the utterance is not finished yet.
  if(state.flushTimer&&state.hintBuffer.length&&!state.hintsPaused)scheduleFlush(GAP_MS+SPEECH_GRACE_MS);
}
function flushBuffer() {
  state.flushTimer=null;
  if(state.hintsPaused||!state.autoHints||!state.hintBuffer.length)return;
  if(state.assistAbort)return;  // the running hint finishes first; the buffer is sent after it
  const wait=MIN_READ_MS-(Date.now()-state.lastAnswerDoneAt);
  if(wait>0){scheduleFlush(wait);return;}
  assist({auto:true,question:'',heard:takeBuffer()});
}

async function captureFrame() {
  const track=state.stream?.getVideoTracks()[0];
  if(!track||track.readyState!=='live')throw new Error('najpierw rozpocznij transkrypcję ze źródłem „Karta / ekran komputera”.');
  const video=document.createElement('video');video.muted=true;video.srcObject=new MediaStream([track]);
  try {
    await video.play();
    await new Promise(r=>requestAnimationFrame(()=>r()));
    const w=video.videoWidth,h=video.videoHeight;if(!w||!h)throw new Error('brak obrazu');
    const scale=Math.min(1,1920/w);const canvas=document.createElement('canvas');
    canvas.width=Math.round(w*scale);canvas.height=Math.round(h*scale);
    canvas.getContext('2d').drawImage(video,0,0,canvas.width,canvas.height);
    return canvas.toDataURL('image/jpeg',0.85);
  } finally {video.pause();video.srcObject=null;}
}
async function screenshotAssist() {
  if(!state.session||$('session-view').hidden)return;
  try {
    const url=await captureFrame();
    $('shot-thumb').src=url;$('shot-box').hidden=false;
    assist({image:url.split(',')[1],heard:takeBuffer()});
  } catch(err){toast('Zrzut ekranu: '+err.message);}
}

async function assist({question=$('assistant-question').value, mode=state.assistMode, auto=false, image='', heard=null}={}) {
  if(!state.session)return;
  if(!state.answerReady){if(!auto)toast(PROVIDER_MISSING[state.provider]||'Ustaw dostawcę podpowiedzi w Ustawieniach.');return;}
  if(heard===null)heard=takeBuffer();  // Alt+Shift sends what is in the buffer right now
  cancelFlush();if(!image)$('shot-box').hidden=true;
  stopAssist();
  const controller=new AbortController();state.assistAbort=controller;state.assistAuto=auto;
  const sessionId=state.session.id, answerBox=$('assistant-answer');
  const partial=state.stream&&!PARTIAL_PLACEHOLDERS.has($('partial').textContent.trim())?$('partial').textContent.trim():'';
  let answer='', notices=[];
  answerBox.classList.add('streaming');answerBox.replaceChildren(paragraph(image?'Czytam zrzut ekranu, transkrypcję i materiały…':'Czytam transkrypcję i materiały…'));
  const about=heard?`Na: „${heard.length>160?heard.slice(0,160)+'…':heard}”`:(question.trim()?`Pytanie: ${question.trim().slice(0,160)}`:'');
  text($('hint-heard'),about);
  $('assist-stop').hidden=false;text($('assistant-status'),(image?'Zrzut ekranu wysłany. ':'')+(MODE_STATUS[mode]||''));
  const draw=()=>{renderAnswer(answerBox,answer);for(const n of notices){const p=document.createElement('p');p.className='notice';p.textContent=n;answerBox.append(p);}};
  try {
    const response=await fetch(`/api/sessions/${sessionId}/assist`,{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({question,mode,partial,auto,heard,image}),signal:controller.signal});
    if(!response.ok){const data=await response.json().catch(()=>({}));throw new Error(data.detail||`Błąd HTTP ${response.status}`);}
    const reader=response.body.getReader(), decoder=new TextDecoder();let buffer='', status='';
    while(true) {
      const {value,done}=await reader.read();if(done)break;
      buffer+=decoder.decode(value,{stream:true});
      const lines=buffer.split('\n');buffer=lines.pop();
      for(const line of lines) {
        if(!line.trim())continue;const msg=JSON.parse(line);
        if(msg.type==='start')text($('assistant-status'),`Materiały: ${msg.files} plików · ${msg.turn.model} · effort ${msg.turn.effort}`);
        if(msg.type==='delta'){answer+=msg.text;draw();}
        if(msg.type==='notice'){notices.push(msg.message);draw();}
        if(msg.type==='error')throw new Error(msg.message);
        if(msg.type==='done')status=msg.status;
      }
    }
    if(status==='done'){
      if(!auto&&question)$('assistant-question').value='';
      state.shownAnswer=answer;
      text($('assistant-status'),`${auto?'Na bieżąco':'Gotowe'} · zapisane w pliku „… - asystent.txt”`);
    }
  } catch(err) {
    if(err.name==='AbortError'){
      if(state.assistAbort===controller){notices.push('(przerwano)');draw();text($('assistant-status'),'Przerwano.');}
      // otherwise a newer request took over the box: leave it alone
    }
    else {if(!answer)answerBox.replaceChildren();notices.push('Błąd: '+err.message);draw();text($('assistant-status'),'');if(!auto)toast(err.message);}
  } finally {
    if(state.assistAbort===controller){
      state.assistAbort=null;state.assistAuto=false;$('assist-stop').hidden=true;answerBox.classList.remove('streaming');
      state.lastAnswerDoneAt=Date.now();
      // Whatever was said meanwhile waits in the buffer; it goes out once you had time to read this hint.
      if(state.autoHints&&!state.hintsPaused&&state.hintBuffer.length)scheduleFlush(MIN_READ_MS);
    }
    if(state.session?.id===sessionId){const info=await request(`/api/sessions/${sessionId}/assistant`).catch(()=>null);
      if(info){state.assistTurns=info.turns||[];showHistory();}}
  }
}

function appendSegment(segment) {
  if(!segment)return;
  const row=document.createElement('div');row.className='segment';
  const time=document.createElement('span');time.className='time';time.textContent=`[${fmt(segment.time)}]`;
  const content=document.createElement('span');content.textContent=segment.text;
  row.append(time,content);$('transcript').append(row);$('transcript').scrollTop=$('transcript').scrollHeight;
}

async function newSession() {
  if(state.busy)return;
  if(state.stream){toast('Najpierw zakończ bieżącą transkrypcję.');return;}
  const title=await dialog({title:'Nowy wykład',description:'Nadaj nazwę transkrypcji.',input:true,defaultValue:'Nowy wykład',confirmLabel:'Utwórz'});if(title===null)return;
  try {const item=await request('/api/sessions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title})});await openSession(item.id);}
  catch(err){toast(err.message);}
}

// Same level as the server's SOUND_RMS_THRESHOLD (0.0005 of full scale) on 16-bit PCM.
const SOUND_RMS=0.0005*32768, SILENCE_WARN_MS=5*60*1000, APP_TITLE=document.title;
function hasSound(buffer) {
  const samples=new Int16Array(buffer);if(!samples.length)return false;
  let power=0;for(const s of samples)power+=s*s;
  return Math.sqrt(power/samples.length)>=SOUND_RMS;
}
function sendEvent(ws,name,detail='') {if(ws?.readyState===WebSocket.OPEN)ws.send(`event:${name}:${String(detail).slice(0,300)}`);}
function reportCapture(ws,stream,mode) {
  const video=stream.getVideoTracks()[0], audio=stream.getAudioTracks()[0];
  const surface=video?.getSettings?.().displaySurface||(mode==='mic'?'microphone':'unknown');
  sendEvent(ws,'source',JSON.stringify({surface,video:video?.label||'',audio:audio?.label||''}));
  for(const track of stream.getAudioTracks()) {
    track.addEventListener('mute',()=>{sendEvent(ws,'track_muted');if(state.stream&&!state.stopping)toast('Przeglądarka przestała podawać dźwięk z udostępnionego źródła.');});
    track.addEventListener('unmute',()=>sendEvent(ws,'track_unmuted'));
  }
}
function noteSound(ws) {
  state.lastSound=Date.now();noteSpeechForHints();
  if(state.silenceWarned){state.silenceWarned=false;document.title=APP_TITLE;sendEvent(ws,'sound_back');text($('session-state'),'Transkrypcja trwa');}
}
function checkSilence(ws) {
  if(!state.stream||state.stopping)return;
  const quiet=Date.now()-state.lastSound;
  if(quiet<SILENCE_WARN_MS)return;
  const minutes=Math.floor(quiet/60000);
  text($('session-state'),`Brak dźwięku od ${minutes} min. Jeśli wykład trwa, kliknij „Zakończ”, a potem „Wznów transkrypcję” i udostępnij kartę ponownie.`);
  document.title=`⚠ Brak dźwięku ${minutes} min — ${APP_TITLE}`;
  if(!state.silenceWarned){state.silenceWarned=true;sendEvent(ws,'long_silence',String(minutes));toast('Od kilku minut nie dociera żaden dźwięk. Sprawdź, czy udostępniona karta nadal gra.');}
}

function waitForSocketClose(socket) {return new Promise(resolve=>{if(socket.readyState===WebSocket.CLOSED)return resolve();socket.addEventListener('close',resolve,{once:true});setTimeout(resolve,23000);});}
async function startTranscription() {
  if(state.busy||!state.session)return;
  if(!state.keyReady){toast('Wklej klucz API w Ustawieniach.');return;}
  setBusy(true);
  try {
    const mode=$('source').value;
    // surfaceSwitching:'exclude' hides Chrome's "Share this tab instead" button, so a running capture
    // cannot silently move to another tab; selfBrowserSurface:'exclude' keeps this app tab off the list.
    const stream=mode==='screen'
      ? await navigator.mediaDevices.getDisplayMedia({video:true,audio:true,surfaceSwitching:'exclude',selfBrowserSurface:'exclude',systemAudio:'include'})
      : await navigator.mediaDevices.getUserMedia({audio:true});
    if(!stream.getAudioTracks().length) {stream.getTracks().forEach(t=>t.stop());throw new Error('Nie udostępniono dźwięku. Wybierz kartę i zaznacz udostępnianie audio.');}
    state.stream=stream;
    const ws=new WebSocket(`ws://${location.host}/ws/${state.session.id}`);state.socket=ws;
    await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=()=>reject(new Error('Nie można połączyć transkrypcji.'));});
    // "waiting": the previous connection of this session dropped and is still saving its last fragment.
    const ready=await new Promise((resolve,reject)=>{
      let timer;const arm=ms=>{clearTimeout(timer);timer=setTimeout(()=>reject(new Error('Transkrypcja nie odpowiada.')),ms);};
      ws.addEventListener('message',function first(e){
        const m=JSON.parse(e.data);
        if(m.type==='waiting'){text($('session-state'),m.message);arm(75000);return;}
        ws.removeEventListener('message',first);clearTimeout(timer);
        m.type==='ready'?resolve(m):reject(new Error(m.message||'Błąd API'));
      });
      arm(12000);
    });
    if(ready.other_active>0) toast('Trwa też inna transkrypcja. Każda sesja musi słuchać innej karty — dwie sesje na jednej karcie mogą stracić dźwięk.');
    reportCapture(ws,stream,mode);
    state.partialGeneration=0;
    ws.onmessage=e=>{
      const msg=JSON.parse(e.data);
      const generation=Number.isFinite(msg.generation)?msg.generation:1;
      if(msg.type==='delta' && generation>=state.partialGeneration) {
        if(generation>state.partialGeneration) {$('partial').textContent='';state.partialGeneration=generation;}
        $('partial').textContent+=msg.text;
      }
      if(msg.type==='segment' && msg.segment) {
        if(generation>=state.partialGeneration) $('partial').textContent='';
        state.session.segments.push(msg.segment);
        state.session.segments.sort((a,b)=>a.time-b.time);
        $('transcript').replaceChildren();for(const segment of state.session.segments)appendSegment(segment);
        noteSegmentForHints(msg.segment.text);
      }
      if(msg.type==='paused') {text($('session-state'),'Pauza — czekam na dźwięk');text($('partial'),'Czekam na dźwięk…');}
      if(msg.type==='reconnecting') text($('session-state'),'Ponawiam połączenie…');
      if(msg.type==='resumed'||msg.type==='rotated') {text($('session-state'),'Transkrypcja trwa');text($('partial'),'Słucham…');}
      if(msg.type==='warning') toast(msg.message);
      if(msg.type==='error') {toast(msg.message);if(state.stream&&!state.stopping)stopTranscription('server_error');}
    };
    ws.onclose=()=>{if(state.stream&&!state.stopping){toast('Połączenie zostało przerwane.');stopTranscription('socket_closed');}};
    const audio=new AudioContext();state.context=audio;
    await audio.audioWorklet.addModule('/static/audio-worklet.js');
    const source=audio.createMediaStreamSource(new MediaStream(stream.getAudioTracks()));
    const node=new AudioWorkletNode(audio,'pcm-capture');
    const silence=audio.createGain();silence.gain.value=0;source.connect(node);node.connect(silence);silence.connect(audio.destination);
    node.port.onmessage=e=>{
      if(hasSound(e.data))noteSound(ws);
      if(ws.readyState===WebSocket.OPEN){if(ws.bufferedAmount>3_000_000){toast('Przesyłanie dźwięku jest zbyt wolne.');return;}ws.send(e.data);}
    };
    stream.getTracks().forEach(track=>track.addEventListener('ended',()=>{if(state.stream&&!state.stopping)stopTranscription('capture_ended');},{once:true}));
    state.started=Date.now();state.lastSound=Date.now();state.silenceWarned=false;
    $('start-btn').hidden=true;$('stop-btn').hidden=false;$('partial').textContent='Słucham…';
    state.timer=setInterval(()=>{text($('timer'),fmt((Date.now()-state.started)/1000));checkSilence(ws);},1000);
    text($('session-state'),'Transkrypcja trwa');
  } catch(err) {
    state.stream?.getTracks().forEach(t=>t.stop());state.stream=null;
    state.socket?.close();state.socket=null;
    if(state.context)await state.context.close().catch(()=>{});state.context=null;
    toast(err.message);
  } finally {setBusy(false);if(state.stream&&state.socket?.readyState!==WebSocket.OPEN)stopTranscription('socket_closed');}
}

async function stopTranscription(reason='user') {
  if(state.busy||!state.stream||state.stopping)return;
  state.stopping=true;setBusy(true);clearInterval(state.timer);cancelFlush();
  state.silenceWarned=false;document.title=APP_TITLE;
  $('stop-btn').hidden=true;text($('session-state'),'Kończę transkrypcję…');
  try {
    if(state.context)await state.context.close().catch(()=>{});state.context=null;
    state.stream.getTracks().forEach(t=>t.stop());state.stream=null;
    const socket=state.socket;
    if(socket?.readyState===WebSocket.OPEN){
      if(reason!=='user') socket.send(`stop:${reason}`);
      socket.send('stop');
      await waitForSocketClose(socket);
    }
    state.socket=null;
    await openSession(state.session.id);
    toast('Transkrypcja zapisana w pliku TXT.');
  } catch(err) {toast('Nie udało się zakończyć transkrypcji: '+err.message);}
  finally {state.stopping=false;setBusy(false);}
}

async function deleteSession() {
  if(!state.session||state.busy)return;
  if(state.stream){toast('Najpierw zakończ transkrypcję.');return;}
  const accepted=await dialog({title:'Usunąć wykład?',description:'Transkrypcja i pliki tej sesji zostaną usunięte z tego komputera.',confirmLabel:'Usuń',danger:true});if(!accepted)return;
  const id=state.session.id;
  try {await request(`/api/sessions/${id}`,{method:'DELETE'});state.session=null;$('session-view').hidden=true;$('empty').hidden=false;await loadList();toast('Sesja została usunięta.');}
  catch(err){toast(err.message);}
}

function fillSelect(field, options, value) {
  field.replaceChildren();
  for(const [key,label] of Object.entries(options)){const option=document.createElement('option');option.value=key;option.textContent=label;field.append(option);}
  field.value=value;
}
const PROVIDER_MISSING={
  openai_api:'Wklej klucz OpenAI w Ustawieniach.',
  anthropic_api:'Wklej klucz Anthropic w Ustawieniach albo wybierz innego dostawcę podpowiedzi.',
  chatgpt_subscription:'Nie znaleziono programu Codex: zainstaluj go (instrukcja w README) albo wybierz w Ustawieniach klucz API.',
  claude_subscription:'Nie znaleziono Claude Code: zainstaluj je (instrukcja w README) albo wybierz w Ustawieniach klucz API.'};
const CLI_INFO={
  chatgpt_subscription:{name:'Codex',plan:'ChatGPT',url:'/api/codex',key:'codexCli',install:'npm install -g @openai/codex'},
  claude_subscription:{name:'Claude Code',plan:'Claude',url:'/api/claude',key:'claudeCli',install:'instrukcja w README'}};
function cliStatusText(info, cli) {
  if(!cli||!cli.found)return `Nie znaleziono programu ${info.name} na tym komputerze. Zainstaluj go (${info.install}) i uruchom aplikację ponownie albo wybierz klucz API.`;
  if(cli.subscription)return `${info.name} jest zalogowany do Twojej subskrypcji ${info.plan}. Podpowiedzi liczą się do limitów planu, bez opłat za tokeny. Tylko do Twojego, osobistego użytku.`;
  if(cli.logged_in)return `${info.name} jest zalogowany kontem rozliczanym za tokeny (${cli.method}). Kliknij „Zaloguj ${info.name}” i wybierz konto ${info.plan} z subskrypcją.`;
  return `${info.name} nie jest zalogowany. Kliknij „Zaloguj ${info.name}” i dokończ logowanie w oknie, które się otworzy.`;
}
function showProvider(provider) {
  const info=CLI_INFO[provider],cli=info&&state[info.key];
  $('openai-fields').style.display=['openai_api','chatgpt_subscription'].includes(provider)?'contents':'none';
  $('claude-fields').style.display=['anthropic_api','claude_subscription'].includes(provider)?'contents':'none';
  $('claude-api-fields').style.display=provider==='anthropic_api'?'contents':'none';
  $('cli-login-row').hidden=!info||!cli||!cli.found;
  if(info)$('cli-login').textContent=`Zaloguj ${info.name}`;
  $('provider-status').textContent=info?cliStatusText(info,cli):provider==='openai_api'
    ?(state.keyReady?'Podpowiedzi używają tego samego klucza OpenAI co transkrypcja. Każda podpowiedź jest płatna z konta OpenAI API.':'Wklej wyżej klucz OpenAI API: ten sam klucz obsługuje transkrypcję i podpowiedzi.')
    :'Każda podpowiedź jest płatna z konta Anthropic API (platform.claude.com).';
}
function applyConfig(config) {
  Object.assign(state,{keyReady:config.key_ready,answerReady:config.answer_ready,provider:config.answer_provider,
    claudeCli:config.claude_cli,codexCli:config.codex_cli});
  showProvider($('answer-provider').value||config.answer_provider);
  $('anthropic-key-status').textContent=config.anthropic_key_ready?'Klucz Anthropic jest zapisany. Puste pole nic nie zmienia.':'Brak klucza Anthropic: wklej go, żeby korzystać z Claude przez API.';
  $('workspace-status').textContent=config.anthropic_workspace_effective&&!config.anthropic_workspace_id
    ?`Puste pole: użyję workspace'u z Asystenta rekrutacyjnego (${config.anthropic_workspace_effective}).`:'Potrzebne tylko dla klucza bez przypisanego workspace\'u.';
  $('key-status').textContent=config.key_ready?'Klucz zapisany':'Brak klucza API';
  $('saved-key-status').textContent=config.key_ready?'Klucz jest zapisany. Pozostaw pole puste, aby go nie zmieniać.':'Wklej klucz API. Nie będzie widoczny po zapisaniu.';
}

async function openSettings() {
  try {
    const config=await request('/api/config');applyConfig(config);
    const field=$('transcription-model');field.replaceChildren();
    for(const [value,label] of Object.entries(config.model_options.transcription_model)) {
      const option=document.createElement('option');option.value=value;option.textContent=label;field.append(option);
    }
    field.value=config.transcription_model;
    $('silence-pause-seconds').value=config.silence_pause_seconds;
    fillSelect($('answer-provider'),config.model_options.answer_provider,config.answer_provider);
    fillSelect($('openai-model'),config.model_options.openai_model,config.openai_model);
    showProvider(config.answer_provider);
    fillSelect($('answer-model'),config.model_options.answer_model,config.answer_model);
    fillSelect($('live-effort'),config.model_options.live_effort,config.live_effort);
    $('anthropic-workspace-id').value=config.anthropic_workspace_id||'';$('anthropic-key').value='';
    $('api-key').value='';$('settings-view').hidden=false;$('empty').hidden=true;$('session-view').hidden=true;
    location.hash='settings';
    $('settings-view').scrollIntoView({block:'start'});
  } catch(err){toast(err.message);}
}

async function closeSettings() {
  $('settings-view').hidden=true;location.hash='';
  if(state.session)await openSession(state.session.id);else $('empty').hidden=false;
}

async function saveSettings(e) {
  e.preventDefault();const button=$('settings-form').querySelector('button[type=submit]');button.disabled=true;
  const payload={transcription_model:$('transcription-model').value,silence_pause_seconds:Number($('silence-pause-seconds').value),
    answer_provider:$('answer-provider').value,openai_model:$('openai-model').value,answer_model:$('answer-model').value,live_effort:$('live-effort').value,
    anthropic_workspace_id:$('anthropic-workspace-id').value.trim()};
  if($('api-key').value.trim())payload.api_key=$('api-key').value.trim();
  if($('anthropic-key').value.trim())payload.anthropic_key=$('anthropic-key').value.trim();
  try {
    const config=await request('/api/config',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    applyConfig(config);$('api-key').value='';$('anthropic-key').value='';toast('Ustawienia zapisane.');
  }catch(err){toast('Nie udało się zapisać ustawień: '+err.message);}
  finally{button.disabled=false;}
}

$('new-btn').onclick=newSession;$('empty-new').onclick=newSession;$('start-btn').onclick=startTranscription;$('stop-btn').onclick=()=>stopTranscription('user');$('delete-btn').onclick=deleteSession;
$('answer-provider').onchange=()=>showProvider($('answer-provider').value);
$('cli-login').onclick=async()=>{
  const info=CLI_INFO[$('answer-provider').value];if(!info)return;
  try{await request(`${info.url}/login`,{method:'POST'});toast(`Otworzyło się okno logowania ${info.name}. Po zalogowaniu kliknij „Sprawdź ponownie”.`);}
  catch(err){toast(err.message);}
};
$('cli-recheck').onclick=async()=>{
  const info=CLI_INFO[$('answer-provider').value];if(!info)return;
  try{state[info.key]=await request(`${info.url}/status`);showProvider($('answer-provider').value);}
  catch(err){toast(err.message);}
};
$('assist-btn').onclick=()=>assist();$('assist-stop').onclick=stopAssist;$('folders-save').onclick=saveFolders;
for(const button of document.querySelectorAll('.mode-toggle .mode'))button.onclick=()=>setAssistMode(button.dataset.mode);
for(const button of document.querySelectorAll('.quick'))button.onclick=()=>{setAssistMode('group');assist({question:button.dataset.question,mode:'group',heard:''});};
$('assistant-question').addEventListener('keydown',e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();assist();}});
$('auto-hints').onchange=e=>setAutoHints(e.target.checked);$('hints-pause').onclick=toggleHintsPause;$('shot-btn').onclick=screenshotAssist;$('buffer-clear').onclick=clearBuffer;
renderHintControls();
// "Pokaż:" buttons hide panels, as in the interview assistant; the choice is remembered in this browser.
function loadHiddenPanels(){try{return new Set(JSON.parse(localStorage.getItem('hiddenPanels')||'[]'));}catch{return new Set();}}
function applyPanels(){
  for(const button of document.querySelectorAll('.view-toggles button')){
    const name=button.dataset.panel;document.body.classList.toggle(`hide-${name}`,state.hiddenPanels.has(name));
    button.setAttribute('aria-pressed',String(!state.hiddenPanels.has(name)));
  }
}
function togglePanel(name){
  if(state.hiddenPanels.has(name))state.hiddenPanels.delete(name);else state.hiddenPanels.add(name);
  try{localStorage.setItem('hiddenPanels',JSON.stringify([...state.hiddenPanels]));}catch{}
  applyPanels();
}
state.hiddenPanels=loadHiddenPanels();
for(const button of document.querySelectorAll('.view-toggles button'))button.onclick=()=>togglePanel(button.dataset.panel);
applyPanels();
// Ctrl+Shift pressed and released on its own takes a screenshot (same chord as in the interview assistant).
const CHORD_KEYS=['ShiftLeft','ShiftRight','ControlLeft','ControlRight'];
// Alt+Shift asks for a hint (also during a pause). AltGr arrives with Ctrl set, so typing Polish letters never triggers it.
function isHintChord(e){return e.altKey&&e.shiftKey&&!e.ctrlKey&&!e.metaKey&&!e.repeat&&['AltLeft','AltRight','ShiftLeft','ShiftRight'].includes(e.code);}
let hintChordFired=false;
// Releasing Alt after the chord must not move focus to the browser menu.
document.addEventListener('keyup',e=>{if(hintChordFired&&(e.key==='Alt'||e.key==='Shift')){e.preventDefault();if(e.key==='Alt')hintChordFired=false;}});
let shotChord=false;
document.addEventListener('keydown',e=>{
  const mod=CHORD_KEYS.includes(e.code);
  if(mod&&e.ctrlKey&&e.shiftKey&&!e.altKey&&!e.metaKey)shotChord=true;
  else if(!mod)shotChord=false;
},true);
document.addEventListener('keyup',e=>{
  if(!shotChord||!CHORD_KEYS.includes(e.code))return;
  shotChord=false;
  if(!$('dialog-backdrop').hidden||$('session-view').hidden)return;
  screenshotAssist();
});
document.addEventListener('keydown',e=>{
  if(!$('dialog-backdrop').hidden||$('session-view').hidden)return;
  const typing=['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName);
  // Left Ctrl+Alt only: AltGr (Polish letters) arrives as AltRight and must not toggle the pause.
  const ctrlAlt=e.ctrlKey&&e.altKey&&!e.repeat&&['AltLeft','ControlLeft','ControlRight'].includes(e.code);
  if(isHintChord(e)){e.preventDefault();hintChordFired=true;assist();}
  else if(e.key==='F4'||(ctrlAlt&&!typing)){e.preventDefault();toggleHintsPause();}
  else if(e.key==='Escape'&&state.hintBuffer.length){e.preventDefault();clearBuffer();}
  else if(e.key==='Escape'&&state.assistAbort){e.preventDefault();stopAssist();}
});
$('settings-btn').onclick=openSettings;$('settings-back').onclick=closeSettings;$('settings-form').onsubmit=saveSettings;
async function init() {try {const config=await request('/api/config');applyConfig(config);await loadList();if(location.hash==='#settings')await openSettings();}catch(err){toast(err.message);}}
init();
