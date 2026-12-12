const $ = (id) => document.getElementById(id);
const main = $('main');
const voice = $('voice');
const markets = ['Amazon Karigar', 'Flipkart'];
const labels = {
  humanHelp: ['Request human help (demo)', 'సహాయం కోరండి (డెమో)'],
  helpSaved: ['Demo help request saved.', 'డెమో సహాయ అభ్యర్థన సేవ్ అయింది.'],
  home: ['Home', 'హోమ్'], talk: ['Talk to Saathi', 'సాథితో మాట్లాడండి'], history: ['Demo listings', 'డెమో లిస్టింగులు'],
  read: ['Read this screen', 'ఈ పేజీ చదవండి'], stopRead: ['Stop reading', 'చదవడం ఆపండి'], back: ['Back', 'వెనక్కి'],
  hero: ['Manage your products', 'మీ ఉత్పత్తులను నిర్వహించండి'],
  welcome: ['Prepare a product listing or ask Saathi for help with selling online.', 'ఉత్పత్తి లిస్టింగ్ సిద్ధం చేయండి లేదా ఆన్‌లైన్ అమ్మకాల గురించి సాథిని అడగండి.'],
  choose: ['Choose your marketplace', 'మీ విక్రయ వేదికను ఎంచుకోండి'],
  karigar: ['For handmade products', 'చేతితో చేసిన ఉత్పత్తులకు'],
  flipkart: ['For Flipkart sellers', 'Flipkart విక్రేతల కోసం'],
  help: ['Ask Saathi', 'సాథిని అడగండి'], helpDesc: ['Ask about products, listings, or your next step.', 'ఉత్పత్తులు, లిస్టింగులు లేదా తదుపరి దశ గురించి అడగండి.'],
  hearReply: ['Hear reply', 'జవాబు వినండి'],
  tapToHear: ['Tap Hear reply to play Saathi’s answer.', 'సాథి జవాబు వినడానికి జవాబు వినండి బటన్ నొక్కండి.'],
  start: ['Create a demo listing', 'డెమో లిస్టింగ్ తయారు చేయండి'], startDesc: ['Add a product photo and describe what you make.', 'ఉత్పత్తి ఫోటో మరియు వివరాలను జోడించండి.'],
  market: ['Marketplace', 'విక్రయ వేదిక'], photo: ['Product photo', 'ఉత్పత్తి ఫోటో'],
  takePhoto: ['Take a photo', 'ఫోటో తీయండి'], choosePhoto: ['Choose a photo', 'ఫోటో ఎంచుకోండి'],
  title: ['Product name', 'ఉత్పత్తి పేరు'], description: ['Product description', 'ఉత్పత్తి వివరణ'],
  analyse: ['Check my photo', 'నా ఫోటోను పరిశీలించండి'], preview: ['Preview listing', 'లిస్టింగ్ ప్రివ్యూ'],
  review: ['Review your listing', 'మీ లిస్టింగ్‌ను పరిశీలించండి'], edit: ['Edit details', 'వివరాలు మార్చండి'],
  approve: ['Approve listing', 'లిస్టింగ్‌ను ఆమోదించండి'], approved: ['Listing approved', 'లిస్టింగ్ ఆమోదించబడింది'],
  submit: ['Submit demo listing', 'డెమో లిస్టింగ్ సమర్పించండి'], submitted: ['Demo listing submitted', 'డెమో లిస్టింగ్ సమర్పించబడింది'],
  receipt: ['Demo receipt', 'డెమో రసీదు'], demo: ['This is a demo. Your listing is saved here and is not published to the marketplace.', 'ఇది డెమో. మీ లిస్టింగ్ ఇక్కడ సేవ్ అవుతుంది. విక్రయ వేదికపై ప్రచురించబడదు.'],
  empty: ['No demo listings submitted yet.', 'ఇంకా డెమో లిస్టింగులు సమర్పించలేదు.'],
  send: ['Send question', 'ప్రశ్న పంపండి'], question: ['Your question', 'మీ ప్రశ్న'],
  example: ['What is a product listing?', 'ఉత్పత్తి లిస్టింగ్ అంటే ఏమిటి?'],
  working: ['Working…', 'పని జరుగుతోంది…'], sources: ['Sources', 'ఆధారాలు'], you: ['You', 'మీరు'],
  record: ['Allow and start recording', 'అనుమతించి రికార్డ్ చేయండి'], stop: ['Stop and send', 'ఆపి పంపండి'],
  again: ['Record again', 'మళ్లీ రికార్డ్ చేయండి'], type: ['Type instead', 'టైప్ చేయండి'], close: ['Close', 'మూసివేయండి'],
  voiceStart: ['Saathi sends your recording to the server to turn it into a question. Recording stops after 30 seconds. Close this window to discard it before sending.', 'మీ మాటలను ప్రశ్నగా మార్చడానికి రికార్డింగ్ సర్వర్‌కు పంపబడుతుంది. 30 సెకన్ల తర్వాత రికార్డింగ్ ఆగుతుంది. పంపేముందు రద్దు చేయడానికి ఈ విండోను మూసివేయండి.'],
  recording: ['Speak now. Tap Stop and send when you finish.', 'ఇప్పుడు మాట్లాడండి. పూర్తయ్యాక ఆపి పంపండి.'],
  unclear: ['I couldn’t hear the question clearly. Try recording again.', 'మీ ప్రశ్న స్పష్టంగా వినిపించలేదు. మళ్లీ రికార్డ్ చేయండి.'],
  heard: ['Saathi heard', 'సాథికి వినిపించినది'],
  editQuestion: ['Edit question', 'ప్రశ్న మార్చండి'],
  cannotRecord: ['Microphone recording is unavailable here. Use HTTPS and allow microphone access, or type your question.', 'మైక్ రికార్డింగ్ అందుబాటులో లేదు. HTTPS వాడి మైక్ అనుమతి ఇవ్వండి లేదా ప్రశ్నను టైప్ చేయండి.'],
  readError: ['Read-aloud is unavailable for this language right now.', 'ఈ భాషలో చదవడం ప్రస్తుతం అందుబాటులో లేదు.'],
  guidance: ['Photo suggestions', 'ఫోటో సూచనలు'], useSuggestions: ['Use suggested details', 'సూచించిన వివరాలు వాడండి'],
  manual: ['You can enter your product details below.', 'మీ ఉత్పత్తి వివరాలు కింద నమోదు చేయవచ్చు.'],
  photoRequired: ['Choose a product photo first.', 'ముందుగా ఉత్పత్తి ఫోటోను ఎంచుకోండి.']
};

const drawings = {
  home: '<path d="m3 10 9-7 9 7v10H3z"/><path d="M9 20v-6h6v6"/>',
  mic: '<rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3m-4 0h8"/>',
  list: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6m-6 4h6m-6 4h4"/>',
  volume: '<path d="M3 9h4l5-4v14l-5-4H3zM16 9a4 4 0 0 1 0 6m2-9a8 8 0 0 1 0 12"/>',
  back: '<path d="M20 12H4m6-6-6 6 6 6"/>',
  next: '<path d="M4 12h16m-6-6 6 6-6 6"/>',
  bag: '<path d="M5 8h14l1 13H4zM9 8V6a3 3 0 0 1 6 0v2"/>',
  chat: '<path d="M4 5h16v11H9l-5 4z"/>'
};
function icon(name) {
  return '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' + drawings[name] + '</svg>';
}
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (value !== false && value != null) node.setAttribute(key, value === true ? '' : value);
  }
  node.append(...children.flat().filter((x) => x != null));
  return node;
}
function symbol(name) {
  const span = el('span', { class: 'icon', 'aria-hidden': 'true' });
  span.innerHTML = icon(name);
  return span;
}

let lang = localStorage.getItem('saathi-language') === 'te' ? 'te' : 'en';
const tr = (key) => labels[key][lang === 'te' ? 1 : 0];
const state = {
  page: 'home', market: null, draft: null, chats: new Map(), history: [],
  question: '', busy: false, notice: '', historyFrom: 'home', chatFrom: 'home'
};
let session;
async function raw(path, options = {}) {
  let response;
  try { response = await fetch(path, options); }
  catch { throw new Error(lang === 'te' ? 'సాథిని సంప్రదించలేకపోయాం. మళ్లీ ప్రయత్నించండి.' : 'Could not reach Saathi. Check your connection and try again.'); }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const error = new Error(typeof body?.detail === 'string' ? body.detail : 'Request failed (' + response.status + ').');
    error.status = response.status;
    throw error;
  }
  return response;
}
function getSession(renew = false) {
  if (!session) session = (async () => {
    const saved = localStorage.getItem('saathi-web-session');
    if (!renew && /^[a-f0-9]{32}$/.test(saved || '')) return saved;
    const { token } = await (await raw('/sessions', { method: 'POST' })).json();
    localStorage.setItem('saathi-web-session', token);
    return token;
  })().catch((error) => { session = undefined; throw error; });
  return session;
}
async function api(path, payload, audio = false) {
  const active = getSession();
  const send = async (token) => {
    const headers = { Authorization: 'Bearer ' + token };
    const options = { headers, method: payload === undefined ? 'GET' : 'POST' };
    if (payload instanceof Blob) {
      headers['Content-Type'] = payload.type || 'application/octet-stream';
      options.body = payload;
    } else if (payload !== undefined) {
      headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(payload);
    }
    const response = await raw(path, options);
    return audio ? response.blob() : response.json();
  };
  try { return await send(await active); }
  catch (error) {
    if (error.status !== 401) throw error;
    if (session === active) session = undefined;
    return send(await getSession(true));
  }
}

function button(key, fn, { primary = false, glyph, disabled = false } = {}) {
  return el('button', { type: 'button', class: primary ? 'primary' : 'quiet', disabled: disabled || state.busy, onclick: fn },
    glyph ? symbol(glyph) : null, tr(key));
}
function content(tag, text, attrs = {}) {
  return el(tag, { 'data-read': '', ...attrs }, text);
}
function actions(...children) { return el('div', { class: 'actions' }, children); }
function heading(key, note) {
  return el('section', { class: 'hero' }, content('h1', tr(key)), note ? content('p', tr(note)) : null);
}
function marketSelect(value, change) {
  const select = el('select', { disabled: state.busy, onchange: (event) => change(event.target.value) },
    markets.map((market) => el('option', { value: market }, market)));
  select.value = value || 'Amazon Karigar';
  return el('label', {}, tr('market'), select);
}
function navigate(page) {
  stopReading();
  if (page === 'chat' && !['chat', 'history'].includes(state.page)) state.chatFrom = state.page;
  state.page = page;
  state.notice = '';
  render();
  window.scrollTo(0, 0);
  main.focus({ preventScroll: true });
}
async function run(fn) {
  if (state.busy) return;
  state.busy = true;
  state.notice = '';
  render();
  try { await fn(); }
  catch (error) { state.notice = error.message; }
  finally { state.busy = false; render(); }
}
function selectMarket(market, page = 'market') {
  if (state.market !== market) state.question = '';
  state.market = market;
  navigate(page);
}
function newDraft() {
  if (state.draft?.url) URL.revokeObjectURL(state.draft.url);
  state.draft = { market: state.market || 'Amazon Karigar', title: '', description: '' };
  navigate('edit');
}
function choosePhoto(file) {
  if (!file) return;
  run(async () => {
    const photo = await jpeg(file);
    if (state.draft.url) URL.revokeObjectURL(state.draft.url);
    Object.assign(state.draft, { photo, url: URL.createObjectURL(photo), imageId: null, analysis: null });
  });
}
async function jpeg(file) {
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    const ratio = Math.min(1, 1600 / Math.max(image.naturalWidth, image.naturalHeight));
    if (!ratio || !image.naturalWidth) throw new Error(tr('photoRequired'));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(image.naturalWidth * ratio);
    canvas.height = Math.round(image.naturalHeight * ratio);
    const context = canvas.getContext('2d');
    context.fillStyle = '#fff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', .86));
    if (!blob) throw new Error(tr('photoRequired'));
    return blob;
  } finally { URL.revokeObjectURL(url); }
}
async function imageId(draft) {
  if (!draft.photo) throw new Error(tr('photoRequired'));
  if (!draft.imageId) draft.imageId = (await api('/images', draft.photo)).image_id;
  return draft.imageId;
}
function listingPhoto() {
  return state.draft?.url ? el('img', { class: 'preview', src: state.draft.url, alt: tr('photo') }) : null;
}
function homePage() {
  return [
    heading('hero', 'welcome'),
    el('section', { class: 'section' }, content('h2', tr('choose')),
      el('div', { class: 'grid' }, markets.map((market, i) =>
        el('button', { class: 'card market-card', type: 'button', disabled: state.busy, onclick: () => selectMarket(market) },
          el('span', { class: 'market-icon' }, symbol('bag')),
          el('span', {}, content('strong', market), content('small', tr(i ? 'flipkart' : 'karigar'))),
          symbol('next')))))
  ];
}
function marketPage() {
  return [
    el('section', { class: 'hero' }, content('h1', state.market), content('p', tr('helpDesc'))),
    el('div', { class: 'grid section' },
      el('section', { class: 'card' }, content('h2', tr('help')), content('p', tr('helpDesc')),
        actions(button('help', () => navigate('chat'), { primary: true, glyph: 'chat' }))),
      el('section', { class: 'card' }, content('h2', tr('start')), content('p', tr('startDesc')),
        actions(button('start', newDraft, { primary: true }))))
  ];
}
function safeSources(reply) {
  const urls = new Map();
  const entries = [...(reply.sources || []), ...(reply.agent_result?.reference_excerpts || [])]
    .map((source) => [source.url, source.title]);
  for (const [link, title] of entries) {
    try {
      const url = new URL(link);
      if (url.protocol === 'https:' && !url.username && !url.password && !urls.has(url.href)) {
        urls.set(url.href, title || url.hostname);
      }
    } catch { /* Ignore invalid URLs from assistant output. */ }
  }
  return urls;
}
async function sendQuestion(message, { voiceQuestion = false } = {}) {
  const market = state.market;
  let response;
  await run(async () => {
    response = await api('/conversation', { market, message, language: lang, voice_question: voiceQuestion });
    state.chats.set(market, [...(state.chats.get(market) || []), { message, response, voiceQuestion }]);
    if (!voiceQuestion) state.question = '';
  });
  return response;
}
function focusQuestion(text) {
  if (!state.market) state.market = 'Amazon Karigar';
  state.question = text;
  navigate('chat');
  $('question').focus();
}
function chatPage() {
  const messages = state.chats.get(state.market) || [];
  const question = el('textarea', { id: 'question', maxlength: 1500, required: true,
    placeholder: tr('example'), disabled: state.busy, oninput: (event) => { state.question = event.target.value; } });
  question.value = state.question;
  const send = el('button', { class: 'primary', type: 'submit', disabled: state.busy }, symbol('chat'), tr('send'));
  const form = el('form', { class: 'form-card', onsubmit: (event) => {
    event.preventDefault();
    const message = state.question.trim();
    if (message) sendQuestion(message);
  } }, marketSelect(state.market, (market) => selectMarket(market, 'chat')),
  el('label', { for: 'question' }, tr('question'), question), send);
  const thread = el('div', { class: 'thread', 'aria-label': tr('help') }, messages.flatMap(({ message, response, voiceQuestion }) => {
    const sources = safeSources(response);
    const text = response.reply.split('\n').filter((line) => !sources.has(line.trim())).join('\n').trim();
    return [
      el('section', { class: 'message user' }, content('strong', tr(voiceQuestion ? 'heard' : 'you')),
        content('p', message), voiceQuestion ? button('editQuestion', () => focusQuestion(message)) : null),
      el('section', { class: 'message', tabindex: -1 }, content('strong', 'Saathi'), content('p', text),
        sources.size ? el('ul', { class: 'sources', 'aria-label': tr('sources') }, Array.from(sources, ([href, title]) =>
          el('li', {}, el('a', { href, target: '_blank', rel: 'noopener noreferrer' }, title)))) : null,
        actions(button('hearReply', () => speakReply(response), { glyph: 'volume' })))
    ];
  }));
  const humanHelp = button('humanHelp', () => run(async () => {
    await api('/assistance', { message: 'Please help me with ' + state.market + '.', market: state.market, language: lang });
    state.notice = tr('helpSaved');
  }));
  return [heading('help', 'helpDesc'), el('section', { class: 'section stack' }, thread, form, actions(humanHelp))];
}
function editPage() {
  const draft = state.draft;
  const form = el('form', { class: 'form-card section', onsubmit: (event) => {
    event.preventDefault();
    run(async () => {
      const photo = await imageId(draft);
      const result = await api('/products', { market: draft.market, title: draft.title.trim(),
        description: draft.description.trim(), image_id: photo });
      Object.assign(draft, { productId: result.product_id, approvalId: null });
      state.market = draft.market;
      navigate('review');
    });
  } });
  const fields = [['title', 150, 'input'], ['description', 1500, 'textarea']].map(([key, size, tag]) => {
    const input = el(tag, { id: key, maxlength: size, required: true, disabled: state.busy,
      oninput: (event) => { draft[key] = event.target.value; } });
    input.value = draft[key];
    return el('label', { for: key }, tr(key), input);
  });
  const analysis = draft.analysis;
  const info = analysis ? el('section', { class: 'card' }, content('h3', tr('guidance')),
    content('p', analysis.suggestions?.join(' ') || tr('manual')),
    analysis.product_data ? button('useSuggestions', () => {
      if (analysis.product_data.name) draft.title = analysis.product_data.name.slice(0, 150);
      if (analysis.product_data.description) draft.description = analysis.product_data.description.slice(0, 1500);
      render();
    }) : null) : null;
  const photoChoices = el('div', { class: 'photo-choices' });
  for (const [label, options] of [['takePhoto', { capture: 'environment' }], ['choosePhoto', {}]]) {
    const input = el('input', { type: 'file', accept: 'image/*', hidden: true, ...options,
      onchange: (event) => choosePhoto(event.target.files[0]) });
    photoChoices.append(button(label, () => input.click()), input);
  }
  form.append(marketSelect(draft.market, (market) => { draft.market = market; }),
    el('div', {}, content('h3', tr('photo')), photoChoices));
  if (draft.url) form.append(listingPhoto(), button('analyse', () => run(async () => {
    const photo = await imageId(draft);
    draft.analysis = await api('/images/' + photo + '/analysis', {});
  })));
  if (info) form.append(info);
  form.append(...fields, el('button', { class: 'primary', type: 'submit', disabled: state.busy }, tr('preview')));
  return [heading('start', 'startDesc'), form];
}
function listingPage() {
  const draft = state.draft;
  const status = state.page;
  const submitted = status === 'submitted';
  const approved = status === 'approved';
  const controls = submitted
    ? [button('start', newDraft, { primary: true }), button('history', showHistory)]
    : [button(approved ? 'submit' : 'approve', () => run(async () => {
        if (approved) {
          const saved = await api('/submissions', { product_id: draft.productId, approval_id: draft.approvalId });
          draft.receipt = saved.receipt;
          navigate('submitted');
        } else {
          const decision = await api('/products/' + draft.productId + '/decision', { decision: 'approve' });
          draft.approvalId = decision.approval_id;
          navigate('approved');
        }
      }), { primary: true }),
      button('edit', () => run(async () => {
        await api('/products/' + draft.productId + '/decision', { decision: 'reject' });
        draft.approvalId = null;
        navigate('edit');
      }))];
  return [heading(status, 'demo'), el('section', { class: 'card section stack' },
    listingPhoto(), content('h2', draft.title), content('p', draft.market, { class: 'muted' }),
    content('p', draft.description),
    submitted ? el('p', { 'data-read': '' }, tr('receipt') + ' ', el('code', {}, draft.receipt)) : null,
    actions(controls))];
}
function showHistory() {
  return run(async () => {
    state.history = (await api('/submissions')).listings;
    if (state.page !== 'history') state.historyFrom = state.page;
    navigate('history');
  });
}
function historyPage() {
  return [heading('history', 'demo'), el('div', { class: 'section stack' },
    state.history.length ? state.history.map((item) => el('article', { class: 'card stack' },
      content('h2', item.title), content('p', item.market), content('p', item.description),
      el('p', { 'data-read': '' }, tr('receipt') + ' ', el('code', {}, item.receipt)))) : content('p', tr('empty')))];
}
const pages = { home: homePage, market: marketPage, chat: chatPage, edit: editPage,
  review: listingPage, approved: listingPage, submitted: listingPage, history: historyPage };
const backTo = { market: 'home', edit: 'market', review: 'edit',
  approved: 'review', submitted: 'market', history: 'home' };
function render() {
  document.documentElement.lang = lang;
  $('language').textContent = lang === 'en' ? 'తెలుగు' : 'English';
  $('language').lang = lang === 'en' ? 'te' : 'en';
  $('nav-home').textContent = tr('home');
  $('nav-talk').textContent = tr('talk');
  $('nav-listings').textContent = tr('history');
  document.querySelectorAll('[data-nav]').forEach((control) => {
    control.disabled = state.busy;
    if (control.dataset.nav === state.page) control.setAttribute('aria-current', 'page');
    else control.removeAttribute('aria-current');
  });
  $('talk').disabled = state.busy;
  $('language').disabled = state.busy;
  const read = el('button', { id: 'read-screen', class: 'quiet read', type: 'button', onclick: readScreen },
    symbol('volume'), reading ? tr('stopRead') : tr('read'));
  const previous = { chat: state.chatFrom, history: state.historyFrom }[state.page] || backTo[state.page];
  main.replaceChildren(el('div', { class: 'toolbar' },
    previous ? button('back', () => navigate(previous), { glyph: 'back' }) : null, read),
    el('p', { class: 'status', role: 'status' }, state.busy ? tr('working') : state.notice),
    ...pages[state.page]());
}

let reading = false;
let readRun = 0;
let player;
let audioUrl;
let utterance;
function stopReading() {
  reading = false;
  readRun += 1;
  window.speechSynthesis?.cancel();
  utterance = undefined;
  if (player) { player.pause(); player = undefined; }
  if (audioUrl) { URL.revokeObjectURL(audioUrl); audioUrl = undefined; }
}
function updateReadButton() {
  const control = $('read-screen');
  if (control) control.replaceChildren(symbol('volume'), reading ? tr('stopRead') : tr('read'));
}
async function readScreen() {
  if (reading) { stopReading(); updateReadButton(); return; }
  const text = Array.from(main.querySelectorAll('[data-read]'), (node) => node.innerText.trim())
    .filter(Boolean).join('. ');
  await playSpeech(text, lang);
}
function speakReply(response, automatic = false) {
  return playSpeech(response.spoken || response.reply, response.reply_language || lang, automatic);
}
async function playSpeech(text, language, automatic = false) {
  text = text.replace(/https?:\/\/\S+/g, '').trim();
  if (!text) return;
  stopReading();
  const base = language.split('-')[0];
  const version = ++readRun;
  reading = true;
  updateReadButton();
  const finish = () => {
    if (version !== readRun) return;
    stopReading();
    updateReadButton();
  };
  const playbackError = (error) => {
    if (version !== readRun) return;
    state.notice = automatic && ['NotAllowedError', 'not-allowed'].includes(error) ? tr('tapToHear') : tr('readError');
    main.querySelector('.status').textContent = state.notice;
  };
  const synth = window.speechSynthesis;
  const nativeVoice = synth?.getVoices().find((item) => item.lang.toLowerCase().split('-')[0] === base);
  if (nativeVoice) {
    utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = nativeVoice.lang;
    utterance.voice = nativeVoice;
    utterance.rate = .9;
    utterance.onend = finish;
    utterance.onerror = (event) => { playbackError(event.error); finish(); };
    synth.speak(utterance);
    return;
  }
  try {
    if (!['en', 'te', 'hi', 'as', 'mwr'].includes(base)) throw new Error('Unsupported speech language');
    const chunks = text.match(/\S+(?:\s+\S+){0,39}/g) || [];
    for (const chunk of chunks) {
      for (let offset = 0; offset < chunk.length && version === readRun; offset += 450) {
        const audio = await api('/voice/speak', { language: base, text: chunk.slice(offset, offset + 450) }, true);
        if (version !== readRun) return;
        audioUrl = URL.createObjectURL(audio);
        player = new Audio(audioUrl);
        await new Promise((resolve, reject) => {
          player.addEventListener('ended', resolve, { once: true });
          player.addEventListener('pause', resolve, { once: true });
          player.addEventListener('error', reject, { once: true });
          player.play().catch(reject);
        });
        if (version !== readRun) return;
        URL.revokeObjectURL(audioUrl);
        audioUrl = undefined;
      }
    }
  } catch (error) { playbackError(error.name); }
  finally { finish(); }
}

const voiceConsentKey = 'saathi-auto-send-voice-consent';
const recording = { stream: null, recorder: null, timer: null, version: 0, requesting: false };
function releaseMic() {
  clearTimeout(recording.timer);
  recording.stream?.getTracks().forEach((track) => track.stop());
  recording.stream = null;
}
function voiceView(status, ...controls) {
  $('voice-status').textContent = status;
  $('voice-controls').replaceChildren(...controls);
}
function typeInstead() {
  closeVoice();
  focusQuestion(state.question);
}
function voiceReady(message = tr('voiceStart'), retry = false) {
  voiceView(message,
    button(retry ? 'again' : 'record', beginRecording, { primary: true, glyph: 'mic' }),
    button('type', () => typeInstead(), { glyph: 'chat' }));
}
async function beginRecording() {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    voiceReady(tr('cannotRecord'));
    return;
  }
  const version = ++recording.version;
  recording.requesting = true;
  voiceView(tr('working'));
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    if (version !== recording.version || !voice.open) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    if (document.hidden) {
      stream.getTracks().forEach((track) => track.stop());
      voice.close();
      return;
    }
    recording.stream = stream;
    const types = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'];
    const mimeType = types.find((type) => MediaRecorder.isTypeSupported(type));
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    recording.recorder = recorder;
    const chunks = [];
    recorder.addEventListener('dataavailable', (event) => { if (event.data.size) chunks.push(event.data); });
    recorder.addEventListener('error', () => {
      if (version !== recording.version || !voice.open) return;
      recording.version += 1;
      releaseMic();
      voiceReady(tr('cannotRecord'), true);
    });
    recorder.addEventListener('stop', () => {
      if (version !== recording.version || !voice.open) return;
      releaseMic();
      const clip = new Blob(chunks, { type: recorder.mimeType });
      if (!clip.size) { voiceReady(tr('unclear'), true); return; }
      sendClip(clip, version);
    }, { once: true });
    const stop = () => { if (recorder.state !== 'inactive') recorder.stop(); };
    recorder.start();
    localStorage.setItem(voiceConsentKey, 'yes');
    recording.timer = setTimeout(stop, 30000);
    const stopButton = button('stop', stop, { primary: true });
    voiceView(tr('recording'), stopButton);
    stopButton.focus();
  } catch {
    if (version === recording.version && voice.open) {
      releaseMic();
      voiceReady(tr('cannotRecord'), true);
    }
  } finally {
    if (version === recording.version) recording.requesting = false;
  }
}
async function sendClip(clip, version) {
  voiceView(tr('working'));
  let message;
  try {
    const result = await api('/voice/transcribe?language=' + lang, clip);
    if (version !== recording.version || !voice.open) return;
    message = (result.normalized || result.original || '').trim();
    if (!message) { voiceReady(tr('unclear'), true); return; }
  } catch (error) {
    if (version === recording.version && voice.open) {
      voiceReady(error.status === 422 ? tr('unclear') : error.message, true);
    }
    return;
  }
  closeVoice();
  if (!state.market) state.market = 'Amazon Karigar';
  navigate('chat');
  const response = await sendQuestion(message, { voiceQuestion: true });
  if (state.notice && !state.question) {
    state.question = message;
    render();
  }
  if (response) {
    const reply = main.querySelector('.thread .message:last-child');
    reply?.focus({ preventScroll: true });
    reply?.scrollIntoView({ block: 'center' });
    speakReply(response, true);
  }
}
function closeVoice() {
  recording.version += 1;
  recording.requesting = false;
  if (recording.recorder?.state === 'recording') recording.recorder.stop();
  releaseMic();
  recording.recorder = null;
  voice.close();
}
voice.addEventListener('cancel', (event) => { event.preventDefault(); closeVoice(); });
document.addEventListener('visibilitychange', () => {
  if (document.hidden && voice.open && !recording.requesting) closeVoice();
});
$('voice-close').addEventListener('click', closeVoice);
$('talk').addEventListener('click', () => {
  stopReading();
  updateReadButton();
  $('voice-title').textContent = tr('talk');
  $('voice-close').setAttribute('aria-label', tr('close'));
  voice.showModal();
  if (localStorage.getItem(voiceConsentKey) === 'yes') beginRecording();
  else voiceReady();
});
$('language').addEventListener('click', () => {
  stopReading();
  lang = lang === 'en' ? 'te' : 'en';
  localStorage.setItem('saathi-language', lang);
  render();
  $('language').focus();
});
document.querySelectorAll('[data-icon]').forEach((node) => { node.innerHTML = icon(node.dataset.icon); });
document.querySelector('[data-nav="home"]').addEventListener('click', () => navigate('home'));
document.querySelector('[data-nav="history"]').addEventListener('click', showHistory);
document.querySelector('.brand').addEventListener('click', (event) => {
  event.preventDefault();
  if (!state.busy) navigate('home');
});
render();
