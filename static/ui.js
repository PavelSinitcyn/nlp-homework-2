const $=id=>document.getElementById(id);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths={
 feed:'M3 5h18v14H3z M7 9h4v5H7z M15 9h3 M15 13h3 M7 16h11',
 rules:'M3 6h4m4 0h10M3 17h10m4 0h4 M9 4a2 2 0 1 0 .01 0M15 15a2 2 0 1 0 .01 0',
 sources:'M4 4a16 16 0 0 1 16 16M4 10a10 10 0 0 1 10 10M5 17a1.5 1.5 0 1 0 .01 0',
 saved:'M6 4q0-1 1-1h10q1 0 1 1v17l-6-4-6 4z',
 search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0 M16 16l5 5',
 refresh:'M20 5v6h-6 M4 19v-6h6 M20 11a8 8 0 0 0-14-4M4 13a8 8 0 0 0 14 4',
 close:'M6 6l12 12M6 18L18 6',plus:'M5 12h14M12 5v14',down:'M6 9l6 6 6-6',
 info:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5M12 7v.5',
 right:'M9 5l7 7-7 7', spark:'M10 3Q10 12 2 13Q10 13 10 22Q10 13 19 13Q10 12 10 3M19 2V8M16 5H22'
};
const icon=k=>'<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[k]+'"/></svg>';
const modes={stem:'Словоформы',exact:'Точные слова',semantic:'По смыслу'};
const pages={feed:'Лента',saved:'Сохранённое',rules:'Фильтры',sources:'Источники'};
const colors=[['#6651db','#f0edff'],['#286ac8','#e7f2ff'],['#168568','#e2f6ec'],['#b0601b','#fff1db'],['#b04979','#ffeaf4']];
function color(id){const [c,b]=colors[(id-1)%colors.length];return '--color:'+c+';--tint:'+b}
let data,page='feed',filter=0,source=0,search='',seq=0,timer,opened=new Set(),shown=30;
function toast(text){$('toast').textContent=text;clearTimeout(timer);timer=setTimeout(()=>$('toast').textContent='',4000)}
async function api(url,body){
 const res=await fetch('/api/'+url,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Spektr':'1'},body:JSON.stringify(body)});
 if(!res.ok){const obj=await res.json().catch(()=>({}));throw Error(typeof obj.detail==='string'?obj.detail:'Проверьте данные и повторите попытку')}
 return res.json()
}
async function load(force=false){
 const id=++seq;
 try{
  const fresh=await api('state');if(id!==seq)return;
  const change=JSON.stringify(fresh)!==JSON.stringify(data);
  data=fresh;
  if(!data.rules.some(r=>r.id===filter&&r.enabled))filter=0;
  if(!data.sources.some(s=>s.id===source))source=0;
  if(change||force||$('status').className==='off')render();
 }catch(e){$('status').textContent='Нет связи с сервером · повторяем подключение';$('status').className='off';console.error(e)}
}
function go(next,src=0){
 page=next;source=src;search='';filter=0;shown=30;opened.clear();render();window.scrollTo(0,0)
}
async function action(path,msg){
 try{await api(path,{});await load(true);if(msg)toast(msg)}catch(e){toast(e.message)}
}
const stamp=t=>new Date(t*1000).toLocaleString('ru',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'});
const toggle=r=>'<button class="toggle '+(r.enabled?'on':'')+'" role="switch" aria-label="'+esc(r.name)+'" aria-checked="'+!!r.enabled+'" onclick="action(\'toggle/'+r.id+'\')"></button>';
const dot=r=>'<i class="dot" style="'+color(r.id)+'"></i>';
const rss='<span class="sourceicon">'+icon('sources')+'</span>';
function sidebar(){
 const filters=data.rules.map(r=>'<div class="switchline"><button onclick="edit('+r.id+')">'+dot(r)+esc(r.name)+(r.mode==='semantic'?icon('spark'):'')+'</button>'+toggle(r)+'</div>').join('');
 const sources=data.sources.map(s=>'<div class="switchline"><button onclick="go(\'feed\','+s.id+')">'+rss+esc(s.name)+'</button><small>'+(s.error?'Ошибка':s.total)+'</small></div>').join('');
 return '<div class="panel"><div class="row"><h2>Мои фильтры</h2><button title="Управление фильтрами" onclick="go(\'rules\')">'+icon('rules')+'</button></div>'+filters+
 '<button class="add" onclick="edit()">'+icon('plus')+'Добавить фильтр</button></div>'+
 '<div class="panel"><div class="row"><h2>Источники</h2><button title="Все каналы" onclick="go(\'sources\')">'+icon('right')+'</button></div>'+sources+
 '<button class="add" onclick="subscribe()">'+icon('plus')+'Добавить источник</button></div>'+
 '<div class="panel"><h2>Тестовый канал</h2><p class="note">«Редакция Спектра» содержит учебные примеры и посты пользователей. Публикации видны всем подписчикам, если подходят под их фильтры.</p><a class="tiny purple" href="/rss.xml" target="_blank">Открыть RSS ↗</a></div>'
}
function render(){
 if(!data)return;
 const feed=page==='feed'||page==='saved';
 $('nav').innerHTML=Object.entries(pages).map(([id,name])=>'<button class="'+(id===page?'active':'')+'" onclick="go(\''+id+'\')">'+icon(id)+name+'</button>').join('');
 $('avatar').textContent=data.name.slice(0,1).toUpperCase();$('avatar').title=data.name+' · Профиль';
 $('heading').textContent=page==='feed'?'Моя лента':pages[page];
 $('status').className=data.error?'off':'';
 $('status').textContent=data.error||(data.pending?'Смысловой анализ · осталось '+data.pending:'Обновление онлайн')+'  ·  '+(data.demo?'Демопрофиль':data.name);
 if(feed){
  if(!$('find'))$('tools').innerHTML='<div class="search">'+icon('search')+'<input id="find" type="search" placeholder="Поиск по ленте" aria-label="Поиск по ленте" oninput="search=this.value;shown=30;list()"></div><button title="Обновить источники" class="outline" onclick="action(\'refresh/0\',\'Проверяем подписки\')">'+icon('refresh')+'</button>';
  $('find').value=search;
 }else $('tools').innerHTML='<button class="primary" onclick="'+(page==='rules'?'edit()':'subscribe()')+'">'+icon('plus')+(page==='rules'?'Добавить фильтр':'Добавить источник')+'</button>';
 $('side').innerHTML=sidebar();
 $('tabs').innerHTML='';
 if(feed){list();return}
 if(page==='rules')$('content').innerHTML=data.rules.map(r=>'<article class="card manage"><div class="row"><h3>'+dot(r)+' '+esc(r.name)+'</h3>'+toggle(r)+'</div><p>'+esc(r.query)+'</p><small>'+modes[r.mode]+' · '+(r.mode==='semantic'?'E5, косинус ≥ '+r.threshold:(r.require_all?'Все условия':'Любое условие'))+'</small><hr><div class="actions"><button onclick="edit('+r.id+')">Изменить</button><button class="danger" onclick="removeItem(\'delete/'+r.id+'\')">Удалить</button></div></article>').join('')||empty('Создайте первый фильтр','Опишите тему или задайте слова для поиска.','edit()','Добавить фильтр');
 else $('content').innerHTML=data.sources.map(s=>'<article class="card manage"><div class="meta">'+rss+esc(s.name)+'</div><a target="_blank" rel="noopener noreferrer" href="'+esc(s.url)+'">'+esc(s.url)+'</a><p class="note">'+s.total+' материалов · '+(s.checked?'Проверено '+stamp(s.checked):'Обновляем…')+'</p><div class="error">'+esc(s.error)+'</div><div class="actions"><button onclick="go(\'feed\','+s.id+')">В ленту</button><button class="danger" onclick="removeItem(\'unsubscribe/'+s.id+'\')">Отписаться</button></div></article>').join('')||empty('Подписок пока нет','Подключите канал RSS или Atom.','subscribe()','Добавить источник');
}
function empty(title,body,fn,label){return '<div class="card empty"><h2>'+title+'</h2><p class="note">'+body+'</p>'+(fn?'<button class="primary" onclick="'+fn+'">'+label+'</button>':'')+'</div>'}
function list(){
 const src=data.sources.find(s=>s.id===source);
 const matches=data.items.filter(i=>(page!=='saved'||i.saved)&&(!source||source===i.source)&&(i.title+' '+i.body).toLowerCase().includes(search.trim().toLowerCase()));
 const items=matches.filter(i=>!filter||i.reasons.some(r=>r.id===filter));
 $('tabs').innerHTML=(src?'<button onclick="go(\'feed\')">'+esc(src.name)+' ×</button>':'')+
 [{id:0,name:'Все · '+matches.length},...data.rules.filter(r=>r.enabled)].map(r=>'<button class="'+(filter===r.id?'active':'')+'" onclick="filter='+r.id+';shown=30;list()">'+(r.id?dot(r):'')+esc(r.name)+'</button>').join('');
 let html=items.slice(0,shown).map(card).join('');
 if(items.length>shown)html+='<button class="outline full" onclick="shown+=30;list()">Показать ещё</button>';
 if(!html){
  if(!data.sources.length)html=empty('Подключите источник','Добавьте ссылку на RSS или выберите тестовый канал.','subscribe()','Добавить источник');
  else if(!data.rules.some(r=>r.enabled))html=empty('Что вам интересно?','Для показа новостей добавьте или включите хотя бы один фильтр.','edit()','Создать фильтр');
  else if(page==='saved')html=empty('Здесь пока пусто','Сохраняйте подходящие новости значком закладки. Здесь действуют те же фильтры.','go(\'feed\')','К ленте');
  else html=empty('Нет совпадений','Проверьте подписки и условия фильтров или измените поисковый запрос.','go(\'rules\')','Настроить фильтры')
 }
 $('content').innerHTML=html
}
function card(i){
 const s=data.sources.find(x=>x.id===i.source),open=opened.has(i.id);
 const art=i.source===1&&/^\/posts\/[1-5]$/.test(i.url)?'<img alt="" src="/art'+i.url.split('/').pop()+'.svg">':'';
 const title=i.url?'<a target="_blank" rel="noopener noreferrer" href="'+esc(i.url)+'">'+esc(i.title)+'</a>':esc(i.title);
 return '<article class="card"><div class="meta">'+rss+esc(s.name)+'<small>·</small><small>'+stamp(i.ts)+'</small><button title="'+(i.saved?'Убрать из сохранённых':'Сохранить')+'" class="'+(i.saved?'marked':'')+'" onclick="action(\'save/'+i.id+'\')">'+icon('saved')+'</button></div>'+
 '<div class="story"><div style="flex:1"><h2>'+title+'</h2><p class="'+(open?'expanded':'')+'">'+esc(i.body)+'</p></div>'+art+'</div><div class="details">'+
 i.reasons.map(r=>'<span class="tag" style="'+color(r.id)+'">'+dot(r)+esc(r.name)+'</span>').join('')+
 '<button aria-expanded="'+open+'" onclick="explain('+i.id+')">'+icon('info')+(open?'Скрыть детали':'Почему в ленте?')+icon('down')+'</button></div>'+
 (open?'<div class="why">'+i.reasons.map(r=>'<div><b>'+esc(r.name)+'</b> · '+esc(r.detail)+'</div>').join('')+'</div>':'')+'</article>'
}
function explain(id){if(opened.has(id))opened.delete(id);else opened.add(id);list()}
function modal(title,body,submit,handler){
 const el=$('modal');
 el.innerHTML='<div class="row"><h2>'+title+'</h2><button aria-label="Закрыть" onclick="$(\'modal\').close()">'+icon('close')+'</button></div>'+
 (submit?'<form>'+body+'<div class="error" role="alert"></div><button type="submit" class="primary">'+submit+'</button></form>':body);
 if(!el.open)el.showModal();
 if(!submit)return;
 el.querySelector('form').onsubmit=async ev=>{
  ev.preventDefault();const f=ev.target,btn=f.querySelector('[type=submit]');btn.disabled=true;btn.textContent='Подождите…';
  try{const msg=await handler(Object.fromEntries(new FormData(f)));el.close();await load(true);if(msg)toast(msg)}
  catch(e){f.querySelector('.error').textContent=e.message}
  finally{btn.disabled=false;btn.textContent=submit}
 }
}
function edit(id=0){
 const r=data.rules.find(x=>x.id===id)||{mode:'stem',threshold:0.82};
 modal(id?'Настройки фильтра':'Новый фильтр',
 '<label for="label">Название фильтра</label><input id="label" name="name" maxlength="50" placeholder="Например, Космос" value="'+esc(r.name)+'">'+
 '<label for="mode">Способ поиска</label><select name="mode" id="mode" onchange="modeUi()">'+Object.entries(modes).map(([k,v])=>'<option value="'+k+'" '+(r.mode===k?'selected':'')+'>'+v+'</option>').join('')+'</select>'+
 '<label for="query" id="ql"></label><textarea id="query" name="query" required maxlength="300">'+esc(r.query)+'</textarea><p class="note" id="help"></p>'+
 '<label id="all"><input type="checkbox" name="all" '+(r.require_all?'checked':'')+'> Должны совпасть все условия</label>'+
 '<div id="threshold"><label>Порог близости · <output id="out">'+r.threshold+'</output></label><input type="range" min="0" max="1" step=".01" value="'+r.threshold+'" name="threshold" oninput="$(\'out\').value=this.value"><p class="note">Чем выше порог, тем строже отбор. Это косинусная близость, а не вероятность.</p></div>',
 'Сохранить фильтр',async f=>{await api('rules',{...f,id,require_all:!!f.all,threshold:Number(f.threshold)});filter=source=0;search='';return 'Фильтр сохранён'});
 modeUi()
}
function modeUi(){
 const sem=$('mode').value==='semantic';$('threshold').hidden=!sem;$('all').hidden=sem;
 $('ql').textContent=sem?'Описание темы':'Слова и фразы через запятую';
 $('query').placeholder=sem?'Полёты человека в космос':'ракета, спутник, космическая станция';
 $('help').textContent=sem?'Модель E5 сравнит смысл темы и статьи, даже если слова отличаются.':'Ищем в заголовке и тексте. Фразы должны идти подряд.'
}
function publish(){
 modal('Написать пост','<p class="note">Публикация в общем канале «Редакция Спектра». В ленту попадут только совпадения с фильтрами.</p><label for="title">Заголовок</label><input id="title" name="title" required maxlength="200"><label for="body">Текст статьи</label><textarea id="body" name="body" rows="6" required maxlength="4000"></textarea>','Опубликовать',async f=>{await api('publish',f);go('feed');return 'Пост опубликован в RSS'})
}
function subscribe(){
 modal('Добавить источник','<label for="url">Адрес RSS или Atom</label><input name="url" required id="url" placeholder="https://example.org/feed.xml"><p class="note">Канал будет проверяться каждые две минуты. Можно выбрать готовый адрес.</p>'+
 [['Редакция Спектра · тестовый RSS','/rss.xml'],['Хабр · публикации','https://habr.com/ru/rss/articles/?fl=ru'],['Лента.ру · новости','https://lenta.ru/rss/news']].map(([n,u])=>'<button type="button" class="textbtn" onclick="$(\'url\').value=\''+u+'\'">'+rss+n+'</button>').join(''),
 'Подписаться',async f=>{await api('subscribe',f);go('sources');return 'Подписка сохранена'})
}
function removeItem(path){
 const del=path.startsWith('delete');modal(del?'Удалить фильтр?':'Отписаться от канала?','<p class="note">Изменение коснётся только вашего профиля.</p>',del?'Удалить':'Отписаться',()=>api(path,{}))
}
function account(){
 modal('Профиль','<p class="note">'+esc(data.name)+(data.demo?' · Общий учебный профиль. Создайте личный аккаунт для своих фильтров и подписок.':' · Личный профиль')+'</p>'+
 '<button class="primary" onclick="auth(true)">Создать аккаунт</button><button class="textbtn full" onclick="auth(false)">Войти в аккаунт</button>'+
 (data.demo?'':'<button class="textbtn full" onclick="logout()">Выйти в демопрофиль</button>'))
}
function auth(register){
 modal(register?'Создать аккаунт':'Войти в аккаунт','<label for="name">Имя пользователя</label><input id="name" required name="name" maxlength="40" autocomplete="username"><label for="password">Пароль</label><input type="password" id="password" name="password" minlength="6" maxlength="128" required placeholder="Минимум 6 символов" autocomplete="'+(register?'new':'current')+'">',register?'Создать':'Войти',async f=>{await api('login',{...f,register});go('feed');return register?'Аккаунт создан':'Вы вошли в аккаунт'})
}
async function logout(){await api('logout',{});$('modal').close();go('feed');await load(true)}
load();setInterval(()=>{if(!document.hidden)load()},5000);
