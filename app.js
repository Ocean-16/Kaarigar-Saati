const $ = id => document.getElementById(id);
const key = 'kaarigar.draft.v1';
const defaults = {step:'welcome',lang:'en',craft:'',photo:'',ready:[false,false,false],seller:'',market:'amazon'};
let state = {...defaults};
try { Object.assign(state,JSON.parse(localStorage.getItem(key)) || {}); } catch {}
state.listing = {title:'', description:'', photo:'', ...state.listing};
const t = (en,te) => state.lang === 'te' ? te : en;
const isFlipkart = () => state.market === 'flipkart';
if(state.step==='flipkartPrep')state.step='path';
// Before Flipkart onboarding was added, all checklist marks belonged to Karigar.
state.checklists ??= {amazon:state.ready, flipkart:[false,false,false]};
const ready = () => state.checklists[state.market];
const marketName = () => isFlipkart() ? 'Flipkart' : 'Amazon Karigar';
const destination = () => isFlipkart() ? 'Flipkart Seller Hub' : 'Amazon Karigar';
const official = () => isFlipkart() ? 'https://seller.flipkart.com/' : 'https://sell.amazon.in/' + t('','te/') + 'grow-your-business/amazon-karigar';
const titles = () => [t('Your craft','మీ చేతిపని'),isFlipkart()?t('Contact and pickup details','సంప్రదింపు వివరాలు, పికప్ చిరునామా'):t('Business and contact details','వ్యాపార, సంప్రదింపు వివరాలు'),isFlipkart()?t('Product registration documents','ఉత్పత్తి నమోదు పత్రాలు'):t('GST or PAN question','GST లేదా PAN ప్రశ్న')];
const esc = value => String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const say = msg => $('notice').textContent = msg;
function save(){
  try {localStorage.setItem(key,JSON.stringify(state)); return true;}
  catch {say(t('This browser could not save your draft. Keep this tab open.','ఈ బ్రౌజర్ వివరాలను సేవ్ చేయలేకపోయింది. ఈ ట్యాబ్ తెరిచి ఉంచండి.')); return false;}
}
function go(step){stopVoice(); state.step=step;save();render();$('screen').querySelector('h1')?.focus();}
function btn(id,label,style=''){return '<button type="button" id="'+id+'" class="'+style+'">'+label+'</button>';}
const primary = (id,label) => btn(id,label,'primary');
const heading = title => '<h1 tabindex="-1">'+title+'</h1>';
const listenLabel = () => t('Speak','మాట్లాడండి');
const back = () => btn('back',t('← Back','← వెనక్కి'),'quiet back');
const nextLabel = () => t('Continue','కొనసాగించండి');
function showSpeaker(button,label){
  button.classList.add('speaker');
  button.type='button';
  button.setAttribute('aria-label',label);
  button.title=label;
  button.innerHTML='<svg aria-hidden="true" focusable="false" width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5 6 9H3v6h3l5 4z" fill="currentColor"/><path d="M15 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14"/></svg>';
}
function render(){
  document.documentElement.lang=state.lang;
  $('language').value=state.lang;
  $('ask').textContent=t('Ask Saathi','సాథిని అడగండి');
  const steps=['craft','check','review'];
  const progress=steps.includes(state.step)?'<div class="meta">'+marketName()+' · '+t('Step','దశ')+' '+(steps.indexOf(state.step)+1)+'/3</div>':'';
  let html='';
  switch(state.step){
    case 'market':
      html=heading(t('Where would you like to sell?','మీరు ఎక్కడ అమ్మాలనుకుంటున్నారు?'))
        +btn('amazon','Amazon Karigar','choice')+btn('flipkart','Flipkart','choice');break;
    case 'welcome':
      html=heading(t('Take your craft online.','మీ చేతిపనిని ఆన్‌లైన్‌లో అమ్మండి.'))+'<p>'+t('Get ready to sell on Amazon Karigar or Flipkart, one step at a time.','Amazon Karigar లేదా Flipkartలో అమ్మడానికి దశలవారీగా సిద్ధం కండి.')+'</p>'+primary('start',t('Get started','ప్రారంభించండి'));break;
    case 'phone':
      html=heading(t('Try mobile sign-in','మొబైల్ సైన్-ఇన్ ప్రయత్నించండి'))+'<p>'+t('Demo only. Use the sample number below. No SMS is sent.','ఇది డెమో. కింద ఉన్న నమూనా నంబర్ వాడండి. SMS పంపబడదు.')+'</p><form id="phoneForm"><label for="phone">'+t('Mobile number','మొబైల్ నంబర్')+'</label><input id="phone" type="tel" pattern="[0-9]{10}" maxlength="10" value="9000000000" required><button class="primary">'+nextLabel()+'</button></form>';break;
    case 'code':
      html=heading(t('Enter the demo code','డెమో కోడ్ నమోదు చేయండి'))+'<p>'+t('Use 123456 to try the app.','యాప్‌ను ప్రయత్నించడానికి 123456 వాడండి.')+'</p><form id="codeForm"><label for="code">'+t('Demo code','డెమో కోడ్')+'</label><input id="code" inputmode="numeric" pattern="123456" maxlength="6" required><button class="primary">'+nextLabel()+'</button></form>';break;
    case 'path':
      html=heading(t('Do you already sell on '+marketName()+'?',marketName()+'లో మీరు ఇప్పటికే అమ్ముతున్నారా?'))
        +btn('newSeller',t('I’m new here','ఇక్కడ అమ్మడం నాకు కొత్త'),'choice')
        +btn('existing',t('I already sell here','ఇక్కడ ఇప్పటికే అమ్ముతున్నాను'),'choice');break;
    case 'existing':
      html=heading(t('What would you like to prepare?','మీరు ఏమి సిద్ధం చేయాలనుకుంటున్నారు?'))
        +primary('listing',t('Prepare a product listing','ఉత్పత్తి లిస్టింగ్ సిద్ధం చేయండి'))
        +btn('prepare',t('Prepare my '+marketName()+' application','నా '+marketName()+' దరఖాస్తును సిద్ధం చేయండి'),'choice');break;
    case 'listing':
      html=heading(t('Describe your product','మీ ఉత్పత్తిని వివరించండి'))
        +'<form id="listingForm"><label for="listingPhoto">'+t('Product photo (optional)','ఉత్పత్తి ఫోటో (ఐచ్ఛికం)')+'</label><input type="file" id="listingPhoto" accept="image/*">'
        +listingPhoto()
        +'<label for="listingTitle">'+t('Listing title','లిస్టింగ్ శీర్షిక')+'</label><input id="listingTitle" data-listing="title" required maxlength="150" placeholder="'+t('Handwoven cotton saree','చేతితో నేసిన నూలు చీర')+'" value="'+esc(state.listing.title)+'">'
        +'<label for="listingDescription">'+t('Product description','ఉత్పత్తి వివరణ')+'</label><p id="descriptionHint">'+t('Tell buyers what you make, what it is made of, and one detail they should know.','మీరు ఏమి తయారు చేస్తారు, ఏ పదార్థం వాడతారు, కొనేవారు తెలుసుకోవాల్సిన ఒక విశేషం చెప్పండి.')+'</p>'
        +'<textarea id="listingDescription" data-listing="description" aria-describedby="descriptionHint" required maxlength="1500" rows="4">'+esc(state.listing.description)+'</textarea>'
        +btn('speakListing',listenLabel())+'<button class="primary">'+t('Preview listing','లిస్టింగ్ ఎలా కనిపిస్తుందో చూడండి')+'</button></form>';break;
    case 'listingPreview':
      html=heading(t('Your listing draft','మీ లిస్టింగ్ డ్రాఫ్ట్'))+listingPhoto()
        +'<article class="row summary"><h2>'+esc(state.listing.title)+'</h2><p class="listing-copy">'+esc(state.listing.description)+'</p></article>'
        +primary('listing',t('Edit listing','లిస్టింగ్ సవరించండి'))
        +btn('hearListing',t('Hear listing','లిస్టింగ్ వినండి'))
        +btn('shop',t('Return to shop options','దుకాణం ఎంపికలకు తిరిగి వెళ్లండి'),'quiet');break;
    case 'craft':
      html=heading(t('What do you make?','మీరు ఏమి తయారు చేస్తారు?'))+'<label for="craft">'+t('Describe your craft','మీ చేతిపనిని వివరించండి')+'</label><textarea id="craft" rows="3" maxlength="600" placeholder="'+t('For example, handwoven cotton sarees','ఉదాహరణకు, చేతితో నేసిన నూలు చీరలు')+'">'+esc(state.craft)+'</textarea>'+btn('dictate',listenLabel())+'<details><summary class="quiet">'+t('Add a craft photo (optional)','చేతిపని ఫోటో జోడించండి (ఐచ్ఛికం)')+'</summary><input id="photo" type="file" accept="image/*" aria-label="'+t('Craft photo','చేతిపని ఫోటో')+'"></details><img id="preview" class="photo" alt="">'+primary('next',nextLabel());break;
    case 'check':
      html=heading(t('Get your details ready','మీ వివరాలు సిద్ధం చేసుకోండి'))+'<p>'+t('Tick what you have ready. You can come back to any item.','సిద్ధంగా ఉన్న వాటిని గుర్తించండి. మిగతావి తర్వాత పూర్తి చేయవచ్చు.')+'</p>'+titles().map((name,i)=>'<div class="row"><label><input type="checkbox" data-item="'+i+'" '+(ready()[i]?'checked':'')+'>'+name+'</label><button class="quiet" data-help="'+i+'">'+t('Help with this','దీనికి సహాయం')+'</button></div>').join('')+btn('hear',t('Hear checklist','జాబితా వినండి'))+primary('next',t('Review my details','నా వివరాలు చూడండి'));break;
    case 'review':
      html=heading(t('Review your application details','మీ దరఖాస్తు వివరాలు చూడండి'))+'<div class="row summary"><strong>'+titles()[0]+'</strong><p>'+esc(state.craft)+'</p>'+btn('edit',t('Edit craft','చేతిపని వివరాలు మార్చండి'),'quiet')+'</div><p class="count">'+ready().filter(Boolean).length+'/3 '+t('items ready','అంశాలు సిద్ధం')+'</p><ul>'+titles().map((name,i)=>'<li>'+name+' · '+(ready()[i]?t('Ready','సిద్ధం'):t('To prepare','సిద్ధం చేయాలి'))+'</li>').join('')+'</ul><p>'+t('Finish your application on '+destination()+'. Your draft stays on this device.',destination()+'లో మీ దరఖాస్తును పూర్తి చేయండి. మీ ముసాయిదా ఈ పరికరంలో ఉంటుంది.')+'</p><a class="link" href="'+official()+'" target="_blank" rel="noopener">'+t('Open '+destination(),destination()+' తెరవండి')+'</a>';break;
    case 'saved':
      html=heading(t('Your draft is saved','మీ డ్రాఫ్ట్ సేవ్ అయింది'))+'<p>'+t('Continue on this device whenever you are ready.','మీరు సిద్ధమైనప్పుడు ఈ పరికరంలో కొనసాగించండి.')+'</p>'+primary('resume',t('Resume my application','నా దరఖాస్తు కొనసాగించండి'));break;
    default: state.step='welcome';return render();
  }
  $('screen').innerHTML=(['welcome','saved'].includes(state.step)?'':back())+progress+html+(steps.includes(state.step)?btn('later',t('Save and finish later','సేవ్ చేసి తర్వాత పూర్తి చేయండి'),'quiet'):'');
  const speaker=$('hear') || $('hearListing');
  if(speaker)showSpeaker(speaker,speaker.textContent);
  if($('preview') && state.photo?.startsWith('data:image/jpeg;base64,')) $('preview').src=state.photo;
}
function listingPhoto(){
  const photo=state.listing.photo;
  const src=photo?.startsWith('data:image/jpeg;base64,')?' src="'+esc(photo)+'"':' hidden';
  return '<img id="listingImage" class="photo" alt="'+t('Your product photo','మీ ఉత్పత్తి ఫోటో')+'"'+src+'>';
}
let recognition;
function stopVoice(){if(recognition){recognition.onresult=null;recognition.abort();recognition=null;}}
function dictate(field,button){
  if(recognition){stopVoice();return;}
  const Speech=window.SpeechRecognition || window.webkitSpeechRecognition;
  if(!Speech){button.textContent=t('Voice unavailable · type below','వాయిస్ అందుబాటులో లేదు · టైప్ చేయండి');field.focus();return;}
  const r=new Speech();recognition=r;r.lang=t('en-IN','te-IN');const original=button.textContent;
  button.textContent=t('Listening · tap to stop','వింటున్నాను · ఆపండి');
  r.onresult=e=>{field.value=(field.value+' '+e.results[0][0].transcript).trim().slice(0,field.maxLength);field.dispatchEvent(new Event('input',{bubbles:true}));};
  r.onerror=()=>{button.textContent=t('Try again or type','మళ్లీ ప్రయత్నించండి లేదా టైప్ చేయండి');};
  r.onend=()=>{if(recognition===r)recognition=null;if(button.textContent.includes('·'))button.textContent=original;};
  try{r.start();}catch{recognition=null;button.textContent=original;field.focus();}
}
function read(text){
  if(!window.speechSynthesis){say(t('Read-aloud is unavailable here.','ఇక్కడ చదివి వినిపించడం అందుబాటులో లేదు.'));return;}
  speechSynthesis.cancel();const utterance=new SpeechSynthesisUtterance(text);utterance.lang=t('en-IN','te-IN');speechSynthesis.speak(utterance);
}
$('screen').addEventListener('submit',e=>{
  e.preventDefault();
  if(e.target.id==='listingForm'){
    for(const field of e.target.querySelectorAll('[data-listing]')){
      if(!field.value.trim()){field.focus();say(t('Enter a few words first.','ముందుగా కొన్ని పదాలు రాయండి.'));return;}
    }
    say('');go('listingPreview');return;
  }
  go(e.target.id==='phoneForm'?'code':'market');
});
$('screen').addEventListener('input',e=>{
  if(e.target.id==='craft'){state.craft=e.target.value;save();}
  if(e.target.dataset.listing){state.listing[e.target.dataset.listing]=e.target.value;save();}
});
const photoRequests=new Map();
$('screen').addEventListener('change',async e=>{
  if(e.target.matches('[data-item]')){ready()[Number(e.target.dataset.item)]=e.target.checked;save();}
  if(['photo','listingPhoto'].includes(e.target.id) && e.target.files[0]){
    const isListing=e.target.id==='listingPhoto';
    const owner=isListing?state.listing:state;
    const request=Symbol();
    photoRequests.set(owner,request);
    try{
      const img=await createImageBitmap(e.target.files[0]);
      try{
        if(photoRequests.get(owner)!==request)return;
        const scale=Math.min(1,600/Math.max(img.width,img.height));
        const canvas=document.createElement('canvas');
        canvas.width=Math.max(1,Math.round(img.width*scale));
        canvas.height=Math.max(1,Math.round(img.height*scale));
        canvas.getContext('2d').drawImage(img,0,0,canvas.width,canvas.height);
        owner.photo=canvas.toDataURL('image/jpeg',.75);
      }finally{img.close();}
      const preview=$(isListing?'listingImage':'preview');
      if(preview){preview.src=owner.photo;preview.hidden=false;}
      save();
    }catch{if(photoRequests.get(owner)===request)say(t('Please choose a readable image.','దయచేసి మరో ఫోటో ఎంచుకోండి.'));}
  }
});
$('screen').addEventListener('click',e=>{
  const b=e.target.closest('button');if(!b)return;
  if(b.dataset.help!==undefined){openChat(Number(b.dataset.help));return;}
  const prior={phone:'welcome',code:'phone',market:'code',path:'market',existing:'path',listing:'existing',listingPreview:'listing',craft:state.seller==='existing'?'existing':'path',check:'craft',review:'check'};
  switch(b.id){
    case 'back':go(prior[state.step]);break;
    case 'start':go('phone');break;
    case 'listing':go('listing');break;
    case 'amazon':case 'flipkart':state.market=b.id;go('path');break;
    case 'shop':go('existing');break;
    case 'speakListing':dictate($('listingDescription'),b);break;
    case 'hearListing':read(state.listing.title+'. '+state.listing.description);break;
    case 'existing':state.seller='existing';go('existing');break;
    case 'newSeller':state.seller='new';go('craft');break;
    case 'prepare':case 'edit':go('craft');break;
    case 'dictate':dictate($('craft'),b);break;
    case 'next':if(state.step==='craft' && !state.craft.trim()){say(t('Add a few words about your craft first.','ముందుగా మీ చేతిపని గురించి కొన్ని పదాలు రాయండి.'));$('craft').focus();return;}say('');go(state.step==='craft'?'check':'review');break;
    case 'hear':read(titles().map((s,i)=>s+' '+(ready()[i]?t('ready','సిద్ధం'):t('to prepare','సిద్ధం చేయాలి'))).join('. '));break;
    case 'later':if(save())go('saved');break;
    case 'resume':go(!state.craft.trim()?'craft':ready().every(Boolean)?'review':'check');break;
  }
});
$('language').onchange=e=>{stopVoice();state.lang=e.target.value;save();render();};
let lastAnswer='',craftPrompt=false,activeTopic=null;
const topics=()=>[
  t('Help me describe my craft','నా చేతిపనిని ఎలా వివరించాలి?'),
  t('Which contact details?','ఏ సంప్రదింపు వివరాలు కావాలి?'),
  isFlipkart()?t('Which registration documents?','నమోదుకు ఏ పత్రాలు కావాలి?'):t('What about GST or PAN?','GST లేదా PAN గురించి చెప్పండి'),
  t('What do I do next?','తర్వాత ఏం చేయాలి?'),
  t('Can I finish later?','తర్వాత పూర్తి చేయవచ్చా?')
];
function message(text,mine=false){
  const bubble=document.createElement('p');bubble.className=mine?'bubble mine':'bubble';bubble.textContent=text;
  $('thread').append(bubble);if(!mine)lastAnswer=text;bubble.scrollIntoView({block:'nearest'});
  return bubble;
}
function nextAdvice(){
  switch(state.step){
    case 'market':return t('Choose the marketplace you want to prepare for.','మీరు అమ్మాలనుకునే వేదికను ఎంచుకోండి.');
    case 'listing':return t('Add a title and describe the materials, size or handmade details. You can add a photo and preview your listing.','శీర్షిక రాసి పదార్థాలు, పరిమాణం లేదా చేతిపని విశేషాలను వివరించండి. ఫోటో జోడించి లిస్టింగ్ చూసుకోవచ్చు.');
    case 'listingPreview':return t('Check your product photo and wording. Choose Edit listing to make changes. You can copy the title and description into your seller account.','ఫోటో, వివరాలు సరిచూసుకోండి. మార్చడానికి లిస్టింగ్ సవరించండి నొక్కండి. శీర్షిక, వివరణను కాపీ చేసి మీ విక్రేత ఖాతాలో వాడవచ్చు.');
    case 'welcome':case 'phone':case 'code':return t('Try the sample mobile number and code 123456. Then choose your selling experience.','నమూనా మొబైల్ నంబర్, కోడ్ 123456 వాడండి. తర్వాత మీ అమ్మకపు అనుభవాన్ని ఎంచుకోండి.');
    case 'existing':return t('Choose a product listing or prepare your marketplace application.','ఉత్పత్తి లిస్టింగ్ లేదా మార్కెట్‌ప్లేస్ దరఖాస్తును ఎంచుకోండి.');
    case 'path':return t('Choose your selling experience. You can prepare your craft details without connecting an account.','మీ అమ్మకపు అనుభవాన్ని ఎంచుకోండి. ఖాతా లింక్ చేయకుండా చేతిపని వివరాలు సిద్ధం చేసుకోవచ్చు.');
    case 'craft':return t('Describe one thing you make. You can speak or type, then edit the words and continue.','మీరు తయారు చేసే ఒక వస్తువు గురించి చెప్పండి. మాట్లాడండి లేదా టైప్ చేయండి, సరిచూసి కొనసాగించండి.');
    case 'saved':return t('Close this chat and tap Resume my application.','ఈ చాట్ మూసి నా దరఖాస్తు కొనసాగించండి నొక్కండి.');
    default:{const i=ready().indexOf(false);return i>=0?t('Your next unchecked item is ','ఇంకా సిద్ధం చేయాల్సిన అంశం ')+titles()[i]+'. '+itemAdvice(i):t('Review your craft details, then open '+destination()+' to finish.', 'మీ చేతిపని వివరాలు చూసి '+destination()+' తెరవండి.');}
  }
}
function itemAdvice(i){
  return [
    t('What do you make, which material do you use, and what do you do by hand? Type a sentence and I can help you use it in your craft profile.','మీరు ఏమి తయారు చేస్తారు? ఏ పదార్థం వాడతారు? ఏ పని చేతితో చేస్తారు? ఒక వాక్యం రాయండి. దాన్ని మీ ప్రొఫైల్‌లో వాడవచ్చు.'),
    isFlipkart()?t('Keep your contact details and pickup address handy for Flipkart Seller Hub.','Flipkart Seller Hub కోసం సంప్రదింపు వివరాలు, పికప్ చిరునామా సిద్ధం చేసుకోండి.'):t('Keep your name, business name, phone and email handy. The Karigar form also has fields for state and PIN code. Enter these on Amazon when you apply.','మీ పేరు, వ్యాపార పేరు, ఫోన్, ఇమెయిల్ సిద్ధంగా ఉంచుకోండి. Karigar ఫారమ్‌లో రాష్ట్రం, పిన్ కోడ్ వివరాలూ ఉన్నాయి. దరఖాస్తు సమయంలో Amazonలో నమోదు చేయండి.'),
    isFlipkart()?t('Open Flipkart Seller Hub and check which registration documents it requests for your product.','Flipkart Seller Hubలో మీ ఉత్పత్తి నమోదుకు అడిగే పత్రాలను చూడండి.'):t('The Karigar form asks whether you have a GST licence or PAN. Check the choices on the official form. If none fits your situation, ask contact-karigar@amazon.com before submitting. Only mark readiness here.','మీ దగ్గర GST లైసెన్స్ లేదా PAN ఉందా అని Karigar ఫారమ్ అడుగుతుంది. అధికారిక ఫారమ్‌లో ఎంపికలు చూడండి. ఏదీ సరిపోకపోతే contact-karigar@amazon.com ను సంప్రదించండి. ఇక్కడ సిద్ధంగా ఉందో మాత్రమే గుర్తించండి.')
  ][i];
}
function answer(question,topic){
  message(question,true);
  $('suggestions').querySelector('#useDraft')?.remove();
  const q=question.toLowerCase();
  if(topic===undefined){
    if(isFlipkart() && /register|registration|documents?|నమోదు|పత్రాలు/.test(q))topic=2;
    else if(/gst|pan\b|జీఎస్టీ|పాన్/.test(q))topic=2;
    else if(/pickup|పికప్|contact details|business name|phone number|pincode|సంప్రదింపు వివరాలు/.test(q))topic=1;
    else if(/later|save|resume|తర్వాత పూర్తి|సేవ్/.test(q))topic=4;
    else if(/next|where do i start|తర్వాత ఏం/.test(q))topic=3;
    else if(/describ|description|ఎలా వివరించాలి/.test(q))topic=0;
  }
  if(craftPrompt && topic===undefined && !/[?？]/.test(question)){
    craftPrompt=false;const draft=question.trim().slice(0,600);
    message(t('Your editable craft description','మీరు మార్చగల చేతిపని వివరణ')+'\n“'+draft+'”');
    const use=document.createElement('button');use.id='useDraft';use.textContent=t('Use this description','ఈ వివరణ వాడండి');
    use.onclick=()=>{state.craft=draft;save();$('chat').close();render();};$('suggestions').prepend(use);return;
  }
  craftPrompt=topic===0;
  if(topic!==undefined)activeTopic=topic;
  if(topic<=2)message(itemAdvice(topic));
  else if(topic===3)message(nextAdvice());
  else if(topic===4)message(t('Your draft saves on this browser. Choose Save and finish later on a preparation screen, then Resume when you return.','డ్రాఫ్ట్ ఈ బ్రౌజర్‌లో సేవ్ అవుతుంది. సిద్ధం చేసే స్క్రీన్‌లో సేవ్ చేసి తర్వాత పూర్తి చేయండి నొక్కండి.'));
  else if(isFlipkart())message(t('For questions about your Flipkart account or an application error, open Flipkart Seller Hub and use its support option.','మీ Flipkart ఖాతా లేదా దరఖాస్తు సమస్యకు Flipkart Seller Hubలో సహాయం పొందండి.'));
  else if(/appl|status|response|eligib|error|reject|దరఖాస్తు|సమస్య/.test(q))message(t('For application status, eligibility or an error on Amazon, contact contact-karigar@amazon.com. Describe the field or error message and ask what to do next.','దరఖాస్తు స్థితి, అర్హత లేదా Amazonలో సమస్య ఉంటే contact-karigar@amazon.com కు రాయండి. సమస్య వచ్చిన చోటు, సందేశం వివరించండి.'));
  else message(t('I can guide you through the topics below. For an answer specific to your account, use the official Karigar page or email contact-karigar@amazon.com.','కింది అంశాల్లో సహాయం చేయగలను. మీ ఖాతాకు సంబంధించిన ప్రశ్నలకు అధికారిక Karigar పేజీ చూడండి లేదా contact-karigar@amazon.com కు రాయండి.'));
}
function openChat(item){
  stopVoice();activeTopic=item;craftPrompt=item===0;$('thread').replaceChildren();$('suggestions').replaceChildren();$('question').value='';
  $('chatTitle').textContent=t('Ask Saathi','సాథిని అడగండి');$('questionLabel').textContent=t('Your question','మీ ప్రశ్న');$('send').textContent=t('Send','పంపండి');$('chatVoice').textContent=listenLabel();showSpeaker($('readAnswer'),t('Hear reply','జవాబు వినండి'));
  $('chat').showModal();message(item===undefined?nextAdvice():titles()[item]+'\n'+itemAdvice(item));
  topics().forEach((label,i)=>{const b=document.createElement('button');b.textContent=label;b.onclick=()=>answer(label,i);$('suggestions').append(b);});
  const source=document.createElement('a');source.href=official();source.target='_blank';source.rel='noopener';source.textContent=isFlipkart()?'Flipkart Seller Hub':t('Official Karigar guidance ↗','అధికారిక Karigar సమాచారం ↗');$('suggestions').append(source);
}
$('ask').onclick=()=>openChat();$('closeChat').onclick=()=>$('chat').close();
$('chat').onclose=()=>{stopVoice();window.speechSynthesis?.cancel();};
$('chatVoice').onclick=()=>dictate($('question'),$('chatVoice'));
$('readAnswer').onclick=()=>read(lastAnswer);
$('chatForm').onsubmit=e=>{e.preventDefault();const q=$('question').value.trim();if(q)answer(q);$('question').value='';};
render();
