const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const state = { token: sessionStorage.getItem('omniops-token'), user: null, conversation: null, busy: false, config: null };
const titles = {assistant:'AI workspace', orders:'Orders', knowledge:'Knowledge', requests:'My requests', tickets:'Human queue', insights:'Insights'};
function el(tag, cls, text) { const node = document.createElement(tag); if(cls) node.className = cls; if(text !== undefined) node.textContent = text; return node; }
function button(text, cls, action) { const node = el('button', cls, text); node.type = 'button'; node.addEventListener('click', action); return node; }
function toast(message) { $('#global-error').textContent = message; $('#global-error').hidden = false; clearTimeout(toast.timer); toast.timer = setTimeout(() => $('#global-error').hidden = true, 6000); }
async function api(path, options = {}) {
  const token = state.token;
  const headers = {'Content-Type':'application/json', ...options.headers};
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  const response = await fetch('/api' + path, {...options, headers});
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401 && path !== '/auth/login' && state.token === token) logout();
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Please check the submitted fields.');
  }
  return data;
}
function logout() {
  if ($('#review-dialog').open) $('#review-dialog').close();
  if ($('#support-dialog').open) $('#support-dialog').close();
  activeSupport = null;
  ++queueGeneration;
  unread = {requests:{}, tickets:{}};
  paintUnread();
  sessionStorage.removeItem('omniops-token'); state.token = null; state.user = null; state.conversation = null; $('#workspace').hidden = true; $('#login').hidden = false; $('#password').value = '';
}
function detail(title, text) { $('#detail-title').textContent = title; $('#detail-body').replaceChildren(el('div','dialog-copy',text)); $('#detail-dialog').showModal(); }
function sourceDetail(source) { detail(source.title, `${source.synthetic ? 'SYNTHETIC SAMPLE DATA\n\n' : ''}${source.excerpt}\n\nSource: ${source.source_id}`); }
// Switch the visible application screen.
function showView(name) {
  const panel = name === 'requests' ? 'tickets' : name;
  $$('.view').forEach(node => node.hidden = node.id !== `${panel}-view`);
  $$('.nav-button').forEach(node => node.classList.toggle('active', node.dataset.view === name));
  $('#view-title').textContent = titles[name];
  const loaders = {orders:loadOrders, knowledge:loadKnowledge, requests:()=>loadTickets(true), tickets:loadTickets, insights:loadInsights};
  if (loaders[name]) loaders[name]().catch(e => toast(e.message));
}
async function enter() {
  state.user = await api('/me');
  $('#login').hidden = true; $('#workspace').hidden = false;
  $('#profile-name').textContent = state.user.name;
  $('#profile-role').textContent = state.user.role;
  $('#avatar').textContent = state.user.name[0];
  $('#business-name').textContent = state.user.tenant_id === 'demo-store' ? 'Orbit · Sample store' : state.user.tenant_id;
  $$('.staff-only').forEach(node => node.hidden = state.user.role === 'customer');
  $$('.admin-only').forEach(node => node.hidden = state.user.role !== 'admin');
  $('#demo-banner').hidden = state.config.engine !== 'demo';
  $('#mode-badge').textContent = state.config.engine === 'demo' ? 'Offline demo' : 'Gemini mode';
  if (state.config.database === 'postgresql') {
    $('#mode-badge').textContent += ' · PostgreSQL';
  }
  resetChat(); window.scrollTo(0,0); await loadHistory(); pollSupport();
}
// Load saved conversations for the sidebar.
async function loadHistory() {
  const rows = await api('/conversations'); $('#history').replaceChildren();
  rows.forEach(row => $('#history').append(button(row.title, 'history-item', () => {
    if (row.review_ticket) openSupport(row.review_ticket, true);
    else loadConversation(row.id).catch(e=>toast(e.message));
  })));
  if (!rows.length) $('#history').append(el('p','fine','Your conversations will appear here.'));
}
// Clear the current chat view for a new conversation.
function resetChat() {
  if (state.busy) return;
  state.replyLanguage = 'en';
  state.conversation = null; $('#messages').replaceChildren(welcomeTemplate.cloneNode(true));
  $('#trace').replaceChildren(el('div','empty-state compact','Your agent activity will appear here.'));
  $('#sources').replaceChildren(el('div','empty-state compact','Verified source passages will appear with your answer.'));
  $('#source-count').textContent = '0'; $('#run-meta').textContent = ''; showView('assistant'); $('#message').value = '';
}
// Open a saved conversation in the chat screen.
async function loadConversation(id) {
  if (state.busy) return;
  const rows = await api(`/conversations/${id}`); state.conversation = id; $('#messages').replaceChildren();
  rows.forEach(row => { addMessage(row.role, row.body, row.details); if(row.role === 'assistant') renderContext(row.details); });
  showView('assistant'); scrollMessages();
}
// Draw a chat message and its supporting details.
function addMessage(role, text, data) {
  $('#welcome')?.remove();
  const wrap = el('article', `message ${role}`);
  if(role !== 'user') wrap.append(el('span','message-avatar','✳'));
  const body = el('div','message-body');
  const author = role === 'staff' ? 'Support · ' + (data?.author || 'Team member') :
    role === 'user' ? 'You' : 'OmniOps · ' + (data?.engine === 'gemini' ? 'Gemini' : 'Offline demo');
  body.append(el('div','message-label',author));
  let readable = text;
  for(const source of data?.citations || []) readable = readable.split(`[${source.id}]`).join('');
  body.append(el('div','message-text',readable));
  for(const source of data?.citations || []) body.append(button('▥ ' + source.title,'citation-chip',()=>sourceDetail(source)));
  if(data?.ticket_id) body.append(button('Open support conversation','handoff-status',()=>openSupport(data.ticket_id,true)));
  if ((data?.ticket_id || data?.citations?.some(source => source.kind === 'order')) &&
      state.config.order_reviews && state.user.role === 'customer') {
    body.append(button('Refund or cancel an order', 'handoff-status', () => showView('orders')));
  }
  wrap.append(body); $('#messages').append(wrap); return wrap;
}
// Show the sources and routing details for a reply.
function renderContext(data) {
  if(!data) return;
  state.replyLanguage = data.language;
  $('#trace').replaceChildren();
  for(const step of data.trace || []) { const row = el('div','trace-step'); row.append(el('strong','',step.agent),el('p','',step.action)); $('#trace').append(row); }
  $('#sources').replaceChildren(); $('#source-count').textContent = String(data.citations?.length || 0);
  for(const source of data.citations || []) { const node = button('','source-card',()=>sourceDetail(source)); node.append(el('strong','',source.title),el('span','',source.kind === 'order' ? 'Structured order record' : 'Retrieved document passage')); $('#sources').append(node); }
  if(!data.citations?.length) $('#sources').append(el('div','empty-state compact',data.outcome === 'escalated' ? 'Handed off for human review. No unverified business answer shown.' : 'No business source needed for this response.'));
  $('#run-meta').textContent = `${data.language} · ${data.route} · ${data.outcome}\n${data.latency_ms?.toFixed(0) || 0} ms application processing`;
}
function scrollMessages() { $('#messages').scrollTop = $('#messages').scrollHeight; }
// Send the customer message and display the returned reply.
async function send(text) {
  if (state.busy || !text.trim()) return;
  state.busy = true; $('#send').disabled = true; $('#message').disabled = true; $('#message').value = ''; showView('assistant');
  const userMessage = addMessage('user',text);
  const pending = el('div','thinking','Finding the right specialist and checking your sources…'); $('#messages').append(pending); scrollMessages();
  try {
    const result = await api('/chat',{method:'POST',body:JSON.stringify({message:text,language:$('#language').value,conversation_id:state.conversation})});
    pending.remove(); state.conversation = result.conversation_id; addMessage('assistant',result.answer,result); renderContext(result); await loadHistory();
  } catch(error) { pending.remove(); userMessage.remove(); $('#message').value = text; toast(error.message); }
  finally { state.busy = false; $('#send').disabled = false; $('#message').disabled = false; $('#message').focus(); scrollMessages(); }
}
function table(headers, rows) {
  const wrap = el('div','table-wrap'), node = el('table'), head = el('thead'), headrow = el('tr'), body = el('tbody');
  headers.forEach(text => headrow.append(el('th','',text))); head.append(headrow);
  rows.forEach(cells => { const row = el('tr'); cells.forEach(cell => { const td = el('td'); td.append(typeof cell === 'string' ? document.createTextNode(cell) : cell); row.append(td); }); body.append(row); });
  node.append(head,body); wrap.append(node); return wrap;
}
// Load and display the order list.
async function loadOrders() {
  const token = state.token;
  const rows = await api('/orders');
  if (token !== state.token) return;
  $('#orders-list').replaceChildren();
  if(!rows.length) return $('#orders-list').append(el('div','empty-state','No orders available to this account.'));
  const headers = ['ORDER','ITEM','STATUS','ESTIMATED ARRIVAL'];
  const canRequest = state.config.order_reviews && state.user.role === 'customer';
  if (canRequest) headers.push('ORDER REVIEW');
  $('#orders-list').append(table(headers,rows.map(row=>{
    const id = el('div'); id.append(el('div','table-item',row.number),el('div','table-sub',row.synthetic ? 'Synthetic sample' : 'Business record'));
    const cells = [id,row.item,el('span','status',row.status),row.eta];
    if (canRequest) {
      let action = '—';
      if (row.pending_ticket) action = button('View pending request', 'secondary', () => openSupport(row.pending_ticket,true));
      else if (row.available_action) {
        action = button('Request ' + row.available_action, 'secondary', () => openReview(row));
      }
      cells.push(action);
    }
    return cells;
  })));
}
let reviewForm = null;
// Open the sample order review form.
function openReview(order, thread = null) {
  const action = order.available_action || order.action;
  reviewForm = {thread, order, action, id:crypto.randomUUID()};
  $('#review-form').reset();
  $('#review-title').textContent = (thread ? 'Review ' : 'Request ') + action;
  $('#review-order').textContent = order.number + ' · ' + order.item;
  $('#review-reason').hidden = !thread;
  $('#review-reason').textContent = order.reason || '';
  $('#review-policy').textContent = action === 'refund'
    ? 'Full-order refunds require delivery and a verified return inspection.'
    : 'Cancellation is available while the order is processing, before dispatch.';
  $('#review-label').textContent = thread ? 'Decision note for the customer' : 'Reason for your request';
  $('#decision-field').hidden = !thread;
  $('#review-decision').disabled = !thread;
  $('#submit-review').disabled = false;
  $('#review-error').textContent = '';
  updateDecision();
  $('#review-dialog').showModal();
}
function updateDecision() {
  const decision = $('#review-decision').value;
  const inspect = reviewForm.action === 'refund' && decision === 'approved';
  $('#inspection-field').hidden = !inspect;
  $('#inspection').required = inspect;
  $('#submit-review').textContent = !reviewForm.thread ? 'Submit request' :
    decision === 'approved' ? 'Confirm approval' : decision === 'declined' ? 'Confirm decline' : 'Save decision';
}
$('#review-decision').addEventListener('change', updateDecision);
$('#close-review').addEventListener('click', () => $('#review-dialog').close());
$('#review-dialog').addEventListener('close', () => { reviewForm = null; });
$('#review-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = reviewForm;
  const note = $('#review-note').value.trim();
  if (!note) { $('#review-error').textContent = 'Enter a reason before submitting.'; return; }
  const {thread, order, action} = form;
  const path = thread ? thread.path + '/decision' : '/orders/' + order.number + '/reviews';
  const payload = thread
    ? {decision:$('#review-decision').value, note, inspection_confirmed:$('#inspection').checked}
    : {action, reason:note, request_id:form.id, language:$('#language').value};
  $('#submit-review').disabled = true;
  $('#review-error').textContent = '';
  try {
    const result = await api(path, {method:'POST', body:JSON.stringify(payload)});
    if (form !== reviewForm) return;
    $('#review-dialog').close();
    if (thread) {
      await refreshSupport(thread);
      if (state.user && !$('#tickets-view').hidden) loadTickets(false).catch(e=>toast(e.message));
    } else {
      showView('requests');
      openSupport(result.ticket_id, true);
      loadHistory().catch(e=>toast(e.message));
    }
  } catch (error) {
    if (reviewForm === form) {
      $('#review-error').textContent = error.message;
      $('#submit-review').disabled = false;
    }
  }
});
function showReview(thread, review) {
  if (!review || thread.reviewStatus === review.status) return;
  thread.reviewStatus = review.status;
  const section = $('#order-review');
  section.hidden = false;
  section.replaceChildren(el('strong', '', 'Demo ' + review.action + ' · ' + review.status),
    el('p', '', review.number + ' · ' + review.item));
  if (review.status === 'pending' && !thread.personal && state.config.order_reviews) {
    section.append(button('Review ' + review.action, 'primary', () => openReview(review, thread)));
  } else if (review.decided_at) {
    section.append(el('small', '', 'Decided ' + new Date(review.decided_at).toLocaleString()));
  }
}
// Display the available business knowledge sources.
async function loadKnowledge() {
  const rows = await api('/knowledge'); $('#knowledge-list').replaceChildren();
  rows.forEach(row=>{ const card = el('article','knowledge-card'); card.append(el('div','document-icon','▥'),el('h3','',row.title),el('p','',row.text));
    const footer=el('div','card-footer'); footer.append(el('span','',`${row.chunks} passage${row.chunks===1?'':'s'} · ${row.synthetic?'Synthetic':'Business data'}`),button('View source','secondary',()=>detail(row.title,row.text+'\n\nEmbedding model: '+row.embedding_model))); card.append(footer); $('#knowledge-list').append(card); });
  if(!rows.length) $('#knowledge-list').append(el('div','empty-state','No knowledge sources yet. An administrator can add a source.'));
}
let personalQueue = false;
let queueGeneration = 0;
let queueSnapshot = '';
let unread = {requests:{}, tickets:{}};
function showUnread(badge, count) {
  badge.hidden = !count;
  badge.textContent = count ? count + ' unread' : '';
}
function paintUnread() {
  for (const view of ['requests', 'tickets']) {
    showUnread($('#' + view + '-unread'), Object.values(unread[view]).reduce((sum, n) => sum + n, 0));
  }
  const counts = personalQueue ? unread.requests : unread.tickets;
  for (const badge of $$('#ticket-list [data-ticket]')) showUnread(badge, counts[badge.dataset.ticket]);
}
let unreadVersion = 0;
// Refresh unread counts for support conversations.
async function syncUnread() {
  const version = ++unreadVersion;
  const token = state.token;
  const next = await api('/support/unread');
  if (token !== state.token || version !== unreadVersion) return;
  const key = personalQueue ? 'requests' : 'tickets';
  const missing = Object.keys(next[key]).some(id => !unread[key][id] &&
    !$('#ticket-list [data-ticket="' + id + '"]'));
  unread = next;
  paintUnread();
  if (!$('#tickets-view').hidden && (missing || !personalQueue)) await loadTickets(personalQueue, true);
}
// Load the support queue or the customer request list.
async function loadTickets(personal=false, background=false) {
  personalQueue = personal;
  const generation = ++queueGeneration;
  $('#tickets-view h1').textContent = personal ? 'My requests' : 'Support queue';
  $('#tickets-view .page-heading .muted').textContent = personal ? 'Read replies from the support team and continue your conversation.' : 'Open requests appear first, sorted by priority and unread replies.';
  if (!background) {
    queueSnapshot = '';
    $('#ticket-list').replaceChildren();
  }
  const rows = await api(personal ? '/my-tickets' : '/tickets');
  if(generation !== queueGeneration) return;
  const snapshot = JSON.stringify(rows);
  if (background && snapshot === queueSnapshot) return;
  queueSnapshot = snapshot;
  $('#ticket-list').replaceChildren();
  for(const row of rows) {
    const card=el('article','ticket-card'), copy=el('div'), actions=el('div','ticket-actions');
    copy.append(el('span','badge',row.status),el('h3','',row.reason),el('p','',`${row.id.slice(0,8)} · ${row.language} · ${new Date(row.created_at).toLocaleString()}`));
    const badge = el('small', 'unread-badge');
    badge.dataset.ticket = row.id;
    showUnread(badge, (personal ? unread.requests : unread.tickets)[row.id]);
    copy.firstChild.after(badge);
    if (!personal) {
      const level = row.priority;
      const name = level[0].toUpperCase() + level.slice(1);
      copy.prepend(el('span', 'priority-tag ' + level, name));
      if (row.priority_message_id && row.priority_reason !== row.reason) {
        copy.querySelector('h3').textContent = row.priority_reason;
      }
    }
    actions.append(button('Open conversation','secondary',()=>openSupport(row.id,personal)));
    if (row.review_status) copy.append(el('span','review-state','Order review · ' + row.review_status));
    else if (!personal) actions.append(button(row.status==='open'?'Mark resolved':'Reopen','secondary',async()=>{try {await api(`/tickets/${row.id}`,{method:'PATCH',body:JSON.stringify({status:row.status==='open'?'resolved':'open'})});await loadTickets();} catch(e){toast(e.message);}}));
    card.append(copy,actions); $('#ticket-list').append(card);
  }
  if(!rows.length) $('#ticket-list').append(el('div','empty-state','All clear. Requests for human assistance will appear here.'));
}
let activeSupport = null;
// Display the priority and reason on a ticket.
function showPriority(thread, data) {
  if (thread.personal || thread.savingPriority) return;
  $('#support-priority').hidden = false;
  const level = $('#priority-level');
  if (document.activeElement !== level || thread.priority !== data.priority) level.value = data.priority;
  level.disabled = data.status !== 'open';
  thread.priority = data.priority;
  $('#support-priority').dataset.level = data.priority;
  $('#priority-reason').textContent = data.priority_reason || 'Routine support request';
  $('#priority-jump').hidden = !data.priority_message_id;
  $('#priority-jump').onclick = () => jumpToMessage(data.priority_message_id);
}
$('#priority-level').addEventListener('change', async event => {
  const thread = activeSupport;
  const level = event.target;
  if (!thread || thread.personal || thread.savingPriority) return;
  thread.savingPriority = true;
  level.disabled = true;
  $('#priority-feedback').textContent = 'Saving…';
  try {
    await api(thread.path + '/priority', {method:'PUT', body:JSON.stringify({priority:level.value})});
    if (activeSupport !== thread) return;
    $('#priority-feedback').textContent = 'Saved';
    if (!$('#tickets-view').hidden && !personalQueue) await loadTickets(false, true);
  } catch (error) {
    if (activeSupport !== thread) return;
    level.value = thread.priority;
    $('#priority-feedback').textContent = error.message;
  } finally {
    thread.savingPriority = false;
    if (activeSupport === thread) await refreshSupport(thread);
  }
});
function jumpToMessage(id) {
  const entry = document.getElementById('support-message-' + id);
  if (!entry) return;
  entry.focus({preventScroll:true});
  entry.scrollIntoView({block:'center'});
}
function briefExcerpt(source) {
  if (source.kind === 'order') {
    try {
      const order = JSON.parse(source.excerpt);
      const facts = el('dl', 'brief-excerpt');
      for (const [key, label] of [['item', 'Item'], ['status', 'Status'], ['eta', 'Arrival']]) {
        if (order[key]) facts.append(el('dt', '', label), el('dd', '', order[key]));
      }
      if (facts.childElementCount) return facts;
    } catch {
      // Historical records may use plain text.
    }
  }
  return el('p', 'brief-excerpt', source.excerpt);
}
// Show the handoff summary and cited evidence.
function renderBrief(thread, brief) {
  if (!brief || thread.briefId === brief.id) return;
  thread.briefId = brief.id;
  const pane = $('#handoff-brief');
  pane.open = true;
  pane.replaceChildren(el('summary', '', 'Handoff brief · ' + brief.language));
  pane.append(el('h4', '', 'Reason for review'), el('p', '', brief.reason));
  if (brief.request) {
    pane.append(button(brief.request.text, 'brief-quote', () => jumpToMessage(brief.request.id)));
  }
  if (brief.specialists.length) pane.append(el('p', 'brief-route', brief.specialists.join(' → ')));
  if (brief.previous_question && !brief.checks.some(check => check.question?.id === brief.previous_question.id)) {
    pane.append(el('h4', '', 'Previous message'),
      button(brief.previous_question.text, 'brief-quote', () => jumpToMessage(brief.previous_question.id)));
  }
  pane.append(el('h4', '', 'Previous answers and sources'));
  if (!brief.checks.length) pane.append(el('p', '', 'The AI had no earlier cited answer in this conversation.'));
  for (const check of brief.checks) {
    const section = el('section', 'brief-check');
    if (check.question) section.append(el('p', '', check.question.text));
    section.append(button('Show answer in chat', 'brief-jump', () => jumpToMessage(check.id)));
    for (const source of check.sources) {
      const details = el('details');
      details.append(el('summary', '', source.title),
        el('small', '', (source.synthetic ? 'Synthetic sample · ' : '') + 'Saved at reply time'),
        briefExcerpt(source), el('small', '', source.source_id));
      section.append(details);
    }
    pane.append(section);
  }
  pane.hidden = false;
  pane.scrollTop = 0;
  $('#support-dialog').classList.add('with-brief');
}
// Open a support conversation and its reply controls.
async function openSupport(id, personal) {
  const path = (personal ? '/my-tickets/' : '/tickets/') + id;
  const thread = {path, personal, pending:null, count:null, reading:new Set(), seen:new Set(), generation:0, sending:false};
  activeSupport = thread;
  $('#order-review').hidden = true;
  $('#support-priority').hidden = true;
  $('#priority-feedback').textContent = '';
  thread.translations = new Map();
  $('#translate-reply').hidden = personal;
  $('#restore-reply').hidden = true;
  $('#draft-tools').hidden = true;
  $('#draft-language').value = 'auto';
  clearDraft(thread);
  $('#handoff-brief').replaceChildren();
  $('#handoff-brief').hidden = true;
  $('#support-dialog').classList.remove('with-brief');
  $('#support-title').textContent = 'Support conversation · ' + id.slice(0,8);
  $('#support-label').textContent = personal ? 'Reply to support' : 'Reply to the customer';
  $('#support-text').value = '';
  $('#support-text').readOnly = false;
  $('#support-feedback').textContent = '';
  $('#support-status').textContent = 'Loading conversation…';
  $('#support-transcript').replaceChildren();
  $('#support-form').hidden = true;
  $('#support-dialog').showModal();
  await refreshSupport(thread);
}
// Refresh the messages and details in the open ticket.
async function refreshSupport(thread) {
  if (!thread || activeSupport !== thread || thread.sending) return;
  const version = ++thread.generation;
  $('#support-refresh').disabled = true;
  try {
    const params = new URLSearchParams();
    if (!thread.personal) params.set('include_brief', 'true');
    if (thread.count !== null) params.set('known_count', thread.count);
    const data = await api(thread.path + (params.size ? '?' + params : ''));
    if (activeSupport !== thread || version !== thread.generation || document.hidden) return;
    if (data.messages) {
      const incoming = thread.personal ? 'staff' : 'user';
      for (const message of data.messages) {
        if (message.role === incoming && message.channel === 'human_support' && !thread.seen.has(message.id)) {
          thread.reading.add(message.id);
        }
      }
      if (!thread.personal) renderBrief(thread, data.brief);
      renderTranscript(thread, data.messages);
      thread.count = data.messages.length;
      thread.lastId = data.messages.at(-1)?.id;
    }
    const open = data.status === 'open';
    showReview(thread, data.review);
    showPriority(thread, data);
    $('#draft-tools').hidden = thread.personal || !open;
    if (!open) clearDraft(thread);
    if (thread.draft && thread.draft.last_message_id !== thread.lastId) {
      clearDraft(thread, 'The conversation changed. Draft a new reply.');
    }
    $('#support-status').textContent = open ? 'Open · Replies update automatically.' : 'Resolved · This conversation is read-only.';
    $('#support-form').hidden = !open;
    $('#support-send').disabled = !open;
    if (thread.reading.size) {
      const ids = [...thread.reading];
      for (let i = 0; i < ids.length; i += 200) {
        if (activeSupport !== thread || document.hidden) return;
        const batch = ids.slice(i, i + 200);
        await api(thread.path + '/read', {method:'POST', body:JSON.stringify({message_ids:batch})});
        for (const id of batch) {
          thread.reading.delete(id);
          thread.seen.add(id);
        }
      }
      if (state.user && activeSupport === thread) await syncUnread();
    }
  } catch (error) {
    if (activeSupport === thread && version === thread.generation) $('#support-status').textContent = 'Unable to update. ' + error.message;
  } finally {
    if (activeSupport === thread && version === thread.generation) $('#support-refresh').disabled = false;
  }
}
// Draw the support conversation in message order.
function renderTranscript(thread, messages) {
    const transcript = $('#support-transcript');
    const atEnd = transcript.scrollHeight - transcript.scrollTop - transcript.clientHeight < 30;
    const position = transcript.scrollTop;
    transcript.replaceChildren();
    for (const message of messages) {
      const entry = el('article', 'support-entry ' + message.role);
      entry.id = 'support-message-' + message.id;
      entry.tabIndex = -1;
      const author = message.role === 'assistant' ? 'OmniOps AI' :
        message.role === 'staff' ? 'Support · ' + (message.author || 'Team member') :
        thread.personal ? 'You' : (message.author || 'Customer');
      entry.append(el('strong', '', author), el('time', '', new Date(message.created_at).toLocaleString()),
                   el('p', '', message.body));
      if (!thread.personal && message.role === 'user') {
        const read = button('Read in English', 'brief-jump', () => readEnglish(thread, message.id, read));
        const english = el('p', 'translation', thread.translations.get(message.id));
        english.hidden = !thread.translations.has(message.id);
        read.hidden = !english.hidden;
        entry.append(read, english);
      }
      transcript.append(entry);
    }
    transcript.scrollTop = atEnd ? transcript.scrollHeight : position;
}
// Show an English translation of a support message.
async function readEnglish(thread, id, read) {
  read.disabled = true;
  read.textContent = 'Translating…';
  try {
    const result = await api(thread.path + '/messages/' + id + '/english', {method:'POST'});
    if (activeSupport !== thread) return;
    const label = result.engine === 'demo' ? 'English · Offline phrasebook' : 'English · Gemini';
    const text = label + '\n' + result.text;
    thread.translations.set(id, text);
    const entry = document.getElementById('support-message-' + id);
    entry.querySelector('.brief-jump').hidden = true;
    const output = entry.querySelector('.translation');
    output.textContent = text;
    output.hidden = false;
  } catch (error) {
    if (activeSupport !== thread) return;
    read.textContent = 'Retry translation';
    read.disabled = false;
    read.nextElementSibling.textContent = error.message;
    read.nextElementSibling.hidden = false;
  }
}
let polling = false;
// Check for new support messages while the screen is open.
async function pollSupport() {
  if (!state.user || document.hidden || polling) return;
  polling = true;
  try {
    await syncUnread();
    if (activeSupport && !$('#support-refresh').disabled) await refreshSupport(activeSupport);
  } catch {
    // A transient network error is retried on the next visible tick.
  } finally { polling = false; }
}
setInterval(pollSupport, 5000);
document.addEventListener('visibilitychange', pollSupport);
$('#support-refresh').addEventListener('click', () => refreshSupport(activeSupport));
$('#close-support').addEventListener('click', () => $('#support-dialog').close());
$('#support-dialog').addEventListener('close', () => { activeSupport = null; });
for (const option of $('#language').options) {
  $('#draft-language').append(option.cloneNode(true));
}
$('#draft-language').options[0].textContent = 'Customer language';
function clearDraft(thread, status = '') {
  thread.draft = null;
  thread.draftRequest = null;
  $('#draft-reply').disabled = false;
  $('#translate-reply').disabled = false;
  $('#draft-preview').hidden = true;
  $('#draft-copy').textContent = '';
  $('#draft-evidence').replaceChildren();
  $('#draft-status').textContent = status;
}
// Show the suggested reply for editing.
function displayDraft(thread, draft) {
  if (draft.last_message_id !== thread.lastId) {
    clearDraft(thread, 'The conversation changed. Refresh and draft a new reply.');
    return;
  }
  thread.draft = draft;
  $('#use-draft').textContent = draft.original ? 'Use translation' : 'Insert draft';
  const labels = {template:'Clarification template', demo:'Offline demo', gemini:'Gemini'};
  const label = draft.original && draft.engine === 'demo' ? 'Offline phrasebook' : labels[draft.engine];
  $('#draft-status').textContent = [label, draft.language_name, 'Private preview'].join(' · ');
  $('#draft-copy').textContent = draft.text;
  for (const source of draft.citations || []) {
    const details = el('details', 'brief-check');
    details.append(el('summary', '', source.title), briefExcerpt(source),
      el('small', '', (source.synthetic ? 'Synthetic sample · ' : '') + source.source_id));
    $('#draft-evidence').append(details);
  }
  $('#draft-preview').hidden = false;
  $('#draft-preview').scrollIntoView({block:'nearest'});
}
// Request a draft or translation preview from the server.
async function requestPreview(translate) {
  const thread = activeSupport;
  if (!thread || thread.personal || thread.sending) return;
  const body = {language:$('#draft-language').value};
  if (translate) {
    body.text = $('#support-text').value;
    if (!body.text.trim()) {
      $('#support-feedback').textContent = 'Type a reply first. Try “Please share your order number.”';
      $('#support-text').focus();
      return;
    }
  }
  $('#support-feedback').textContent = '';
  clearDraft(thread, translate ? 'Translating…' : 'Checking customer records and policies…');
  const request = Symbol();
  thread.draftRequest = request;
  $('#draft-reply').disabled = true;
  $('#translate-reply').disabled = true;
  try {
    const draft = await api(thread.path + (translate ? '/translate' : '/draft'), {
      method:'POST', body:JSON.stringify(body)
    });
    if (translate) draft.original = body.text;
    if (activeSupport === thread && request === thread.draftRequest) displayDraft(thread, draft);
  } catch (error) {
    if (activeSupport === thread && request === thread.draftRequest) clearDraft(thread, error.message);
  } finally {
    if (activeSupport === thread && request === thread.draftRequest) {
      $('#draft-reply').disabled = false;
      $('#translate-reply').disabled = false;
    }
  }
}
$('#draft-reply').addEventListener('click', () => requestPreview(false));
$('#translate-reply').addEventListener('click', () => requestPreview(true));
$('#restore-reply').addEventListener('click', () => {
  if (!activeSupport || activeSupport.sending) return;
  $('#support-text').value = activeSupport.original;
  $('#restore-reply').hidden = true;
  clearDraft(activeSupport);
});
$('#support-text').addEventListener('input', () => {
  $('#restore-reply').hidden = true;
  if (activeSupport?.draft?.original) clearDraft(activeSupport);
});
$('#draft-language').addEventListener('change', () => clearDraft(activeSupport));
$('#dismiss-draft').addEventListener('click', () => clearDraft(activeSupport));
$('#use-draft').addEventListener('click', () => {
  const thread = activeSupport;
  if (!thread?.draft || thread.sending) return;
  const input = $('#support-text');
  const original = thread.draft.original;
  if (original && input.value !== original) {
    clearDraft(thread, 'The text changed. Translate the updated reply.');
    return;
  }
  const next = input.value && !original ? input.value + '\n\n' + thread.draft.text : thread.draft.text;
  if (next.length > input.maxLength) {
    $('#draft-status').textContent = 'Shorten your reply before inserting this draft.';
    return;
  }
  input.value = next;
  thread.original = original;
  $('#restore-reply').hidden = !original;
  clearDraft(thread);
  $('#support-feedback').textContent = 'Review your reply before sending.';
  input.focus();
});
$('#support-form').addEventListener('submit', async event => {
  event.preventDefault();
  const thread = activeSupport;
  const input = $('#support-text');
  const message = input.value.trim();
  if (!thread || $('#support-send').disabled) return;
  if (!message) { $('#support-feedback').textContent = 'Enter a reply before sending.'; return; }
  if (thread.pending?.message !== message) thread.pending = {message, request_id: crypto.randomUUID()};
  thread.sending = true;
  clearDraft(thread);
  ++thread.generation;
  $('#support-send').disabled = true;
  $('#support-refresh').disabled = true;
  input.readOnly = true;
  $('#support-feedback').textContent = 'Sending…';
  try {
    await api(thread.path + '/messages', {method:'POST', body:JSON.stringify(thread.pending)});
    if (activeSupport !== thread) return;
    thread.pending = null;
    input.value = '';
    $('#restore-reply').hidden = true;
    $('#support-feedback').textContent = 'Reply sent.';
  } catch (error) {
    if (activeSupport === thread) $('#support-feedback').textContent = error.message;
  } finally {
    if (activeSupport === thread) {
      thread.sending = false;
      $('#support-send').disabled = false;
      input.readOnly = false;
      await refreshSupport(thread);
    }
  }
});
// Load the recorded run metrics for the insights screen.
async function loadInsights() {
  const data=await api('/metrics'); $('#metrics').replaceChildren();
  const metrics=[['Requests handled',String(data.requests),'Measured requests'],['Human escalations',String(data.escalations),data.requests?`${(data.escalations/data.requests*100).toFixed(1)}% of requests`:'No requests yet'],['p95 response time',data.p95_ms === null?'—':`${data.p95_ms.toFixed(0)} ms`,'Application processing'],['Gemini requests',String(data.engines.gemini),`${data.engines.demo} offline demo requests`]];
  metrics.forEach(([label,value,note])=>{const card=el('div','metric-card');card.append(el('p','',label),el('strong','',value),el('small','',note));$('#metrics').append(card);});
  $('#language-metrics').replaceChildren(); for(const [code,label] of [['en','English'],['ta','தமிழ் · Tamil'],['hi','हिन्दी · Hindi'],['te','తెలుగు · Telugu'],['hi-en','Hinglish'],['ta-en','Tanglish'],['te-en','Tenglish']]) {const row=el('div','language-row');row.append(el('span','',label),el('strong','',String(data.languages[code])+' requests'));$('#language-metrics').append(row);}
  $('#metric-scope').textContent=data.scope;
}
const welcomeTemplate = $('#welcome').cloneNode(true);
$('#login-form').addEventListener('submit',async e=>{e.preventDefault();$('#login-error').textContent='';$('#login-submit').disabled=true;try {const result=await api('/auth/login',{method:'POST',body:JSON.stringify({email:$('#email').value,password:$('#password').value})});state.token=result.access_token;sessionStorage.setItem('omniops-token',state.token);await enter();} catch(error){$('#login-error').textContent=error.message;} finally{$('#login-submit').disabled=false;}});
$$('[data-persona]').forEach(node=>node.addEventListener('click',()=>{$('#email').value=node.dataset.persona+'@demo.omniops';$('#password').value='OmniOps-Demo-2026!';$('#login-submit').focus();}));
$$('[data-view]').forEach(node=>node.addEventListener('click',()=>showView(node.dataset.view)));
$('#messages').addEventListener('click',event=>{const prompt=event.target.closest('[data-prompt]');if(prompt) send(prompt.dataset.prompt);});
$('#chat-form').addEventListener('submit',event=>{event.preventDefault();send($('#message').value);});
$('#message').addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();send($('#message').value);}});
$('#logout').addEventListener('click',logout); $('#new-chat').addEventListener('click',resetChat); $('#clear-chat').addEventListener('click',resetChat);
$('#handoff').addEventListener('click', () => {
  const handoffRequests = state.config.handoff_requests;
  const selected = $('#language').value;
  const language = selected === 'auto' ? state.replyLanguage : selected;
  send(handoffRequests[language] || handoffRequests.en);
});
$('#close-detail').addEventListener('click',()=>$('#detail-dialog').close()); $('#close-source').addEventListener('click',()=>$('#source-dialog').close());
$('#add-source').addEventListener('click',()=>$('#source-dialog').showModal());
for(const [id,fn] of [['orders',loadOrders],['tickets',()=>loadTickets(personalQueue)],['insights',loadInsights]]) $(`#refresh-${id}`).addEventListener('click',()=>fn().catch(e=>toast(e.message)));
$('#source-form').addEventListener('submit',async event=>{event.preventDefault();const form=new FormData(event.target);$('#source-error').textContent='';$('#save-source').disabled=true;try {await api('/knowledge',{method:'POST',body:JSON.stringify({source_id:form.get('source_id'),title:form.get('title'),text:form.get('text'),language:form.get('language'),synthetic:form.has('synthetic')})});$('#source-dialog').close();event.target.reset();await loadKnowledge();} catch(error){$('#source-error').textContent=error.message;} finally{$('#save-source').disabled=false;}});
(async()=>{try{state.config=await api('/config');$('#demo-login').hidden=!state.config.demo_accounts;if(state.token) await enter();}catch(error){$('#login-error').textContent=error.message;}})();
