// ═══════════════════════════════════════════════════════
// NAVIGATION
// ═══════════════════════════════════════════════════════
function navigate(panel, opts = {}) {
  document.querySelectorAll('.panel').forEach(p=>p.classList.remove('active'));
  document.querySelectorAll('.sb-item').forEach(s=>s.classList.remove('active'));
  const el = document.getElementById('panel-'+panel);
  if (el) el.classList.add('active');
  const sb = document.querySelector(`.sb-item[data-panel="${panel}"]`);
  if (sb) sb.classList.add('active');

  if (panel === 'dashboard')   loadDashboard();
  if (panel === 'cases')       loadCases();
  if (panel === 'documents')   loadDocuments();
  if (panel === 'reports')     loadReports();
  if (panel === 'admin')       loadAdmin();
  if (panel === 'profile')     loadProfile();
  if (panel === 'assistant')   initAssistant();
  if (panel === 'consultation' && !opts.preserveCase) resetConsultation();

  if (window.innerWidth <= 700) document.body.classList.remove('sidebar-open');
}

function toggleSidebar() { document.body.classList.toggle('sidebar-open'); }

// ═══════════════════════════════════════════════════════
// DASHBOARD
// ═══════════════════════════════════════════════════════
async function loadDashboard() {
  try {
    const r = await apiFetch('/dashboard');
    document.getElementById('s-active').textContent   = r.stats.pending_cases;
    document.getElementById('s-docs').textContent     = r.stats.total_documents;
    document.getElementById('s-reports').textContent  = r.stats.total_reports;
    document.getElementById('s-notifs').textContent   = r.stats.unread_notifications;

    // Notifications badge
    const badge = document.getElementById('notif-badge');
    if (r.stats.unread_notifications > 0) {
      badge.style.display = 'block';
    } else { badge.style.display = 'none'; }

    renderNotifList(r.notifications);
    renderRecentCases(r.recent_cases);
  } catch(e) { console.error('Dashboard load failed:', e.message); }
}

function renderRecentCases(cases) {
  const el = document.getElementById('dash-recent-cases');
  if (!cases || !cases.length) {
    el.innerHTML = `<div class="empty-state"><div class="empty-icon">&#128196;</div><div class="empty-title">No cases yet</div><p>Start a new consultation.</p></div>`;
    return;
  }
  el.innerHTML = cases.map(c => `
    <div class="doc-list-item" style="cursor:pointer" onclick="openCase('${c.id}')">
      <div class="doc-icon">${domainIcon(c.case_type)}</div>
      <div class="doc-info">
        <div class="doc-name">${esc(c.title)}</div>
        <div class="doc-meta">${capitalize(c.case_type)} &bull; ${esc(c.country||'')}${c.state?', '+esc(c.state):''} &bull; ${fmtDate(c.updated_at)}</div>
      </div>
      <span class="tag ${statusTag(c.status)}">${c.status}</span>
      <span class="tag ${urgencyTag(c.urgency)}">${c.urgency}</span>
    </div>`).join('');
}

function renderNotifList(notifs) {
  const el = document.getElementById('notif-list');
  if (!notifs || !notifs.length) { el.innerHTML='<div style="padding:20px;text-align:center;color:var(--muted)">No notifications</div>'; return; }
  el.innerHTML = notifs.map(n=>`
    <div class="notif-item ${n.is_read?'':'unread'}" onclick="markNotifRead('${n.id}',this)">
      <div class="notif-title">${esc(n.title)}</div>
      <div class="notif-msg">${esc(n.message||'')}</div>
      <div class="notif-time">${fmtDate(n.created_at)}</div>
    </div>`).join('');
}

async function markNotifRead(id, el) {
  try { await apiFetch(`/notifications/${id}/read`,'PATCH',{}); el.classList.remove('unread'); } catch(e) {}
}
async function markAllRead() {
  try { await apiFetch('/notifications/read-all','POST',{}); document.querySelectorAll('.notif-item.unread').forEach(e=>e.classList.remove('unread')); document.getElementById('notif-badge').style.display='none'; } catch(e) {}
}
function toggleNotifPanel() {
  const p = document.getElementById('notif-panel');
  _notifOpen = !_notifOpen;
  p.style.display = _notifOpen ? 'block' : 'none';
}

function handleGlobalSearch(q) {
  if (q.length < 2) return;
  navigate('cases');
  document.getElementById('case-search').value = q;
  filterCases();
}

// ═══════════════════════════════════════════════════════
// CONSULTATION FORM
// ═══════════════════════════════════════════════════════
function selectDomain(el) {
  document.querySelectorAll('.domain-opt').forEach(d=>d.classList.remove('selected'));
  el.classList.add('selected');
  _selectedDomain = el.dataset.domain;
  loadDomainTemplate(_selectedDomain);
}

let _lastDomainStarterPrompt = '';
async function loadDomainTemplate(domain) {
  const hint = document.getElementById('domain-template-hint');
  if (!hint || !domain) return;
  try {
    const r = await apiFetch('/templates/intake/' + encodeURIComponent(domain));
    const tpl = r.template;
    _lastDomainStarterPrompt = tpl.starter_prompt || '';
    const qs = (tpl.questions || []).map(q => `<li>${esc(q)}</li>`).join('');
    const ev = (tpl.recommended_evidence || []).map(e => esc(e)).join(', ');
    hint.innerHTML = `<strong>${esc(tpl.label)} Guidance:</strong><ul style="margin:4px 0 6px 18px">${qs}</ul>`
      + (ev ? `<div style="font-size:12px;margin-bottom:6px"><strong>Helpful documents:</strong> ${ev}</div>` : '')
      + (_lastDomainStarterPrompt ? `<button type="button" class="btn btn-secondary btn-sm" onclick="applyTemplateStarter()">Insert Starter Outline</button>` : '');
    hint.style.display = 'block';
  } catch (e) { hint.style.display = 'none'; }
}

function applyTemplateStarter() {
  const desc = document.getElementById('cf-description');
  if (desc && _lastDomainStarterPrompt && !desc.value.trim()) {
    desc.value = _lastDomainStarterPrompt;
  }
}

function selectUrgency(el, val) {
  document.querySelectorAll('.urgency-opt').forEach(u=>u.classList.remove('selected'));
  el.classList.add('selected');
  _selectedUrgency = val;
}

async function startConsultation() {
  const title = document.getElementById('cf-title').value.trim();
  const country = document.getElementById('cf-country').value.trim();
  const state   = document.getElementById('cf-state').value.trim();
  const language = document.getElementById('cf-language').value;
  const description = document.getElementById('cf-description').value.trim();

  if (!title) return setErr('cf-err','Please enter a case title');
  if (!_selectedDomain) return setErr('cf-err','Please select a case type');

  document.getElementById('cf-err').style.display='none';
  showLoading('Creating case…');

  try {
    const r = await apiFetch('/cases','POST',{
      title, case_type:_selectedDomain,
      country, state, language,
      urgency:_selectedUrgency, description
    });
    _activeCaseId = r.case.id;
    hideLoading();

    // Switch to chat view
    document.getElementById('consult-form-view').style.display = 'none';
    document.getElementById('consult-chat-view').style.display = 'flex';
    document.getElementById('consult-report-view').style.display = 'none';

    // Seed initial greeting
    const chatArea = document.getElementById('chat-area');
    chatArea.innerHTML = '';
    appendMsg(chatArea, 'sys-msg', `Case opened: "${title}" · ${capitalize(_selectedDomain)} · ${urgencyLabel(_selectedUrgency)} urgency`);

    // Initial message to start the intake
    await sendChatRaw("Hello, I need help with my legal issue.");
  } catch(e) { hideLoading(); setErr('cf-err', e.message); }
}

function resetConsultation() {
  _activeCaseId = null;
  _selectedDomain = '';
  _selectedUrgency = 'medium';
  document.getElementById('consult-form-view').style.display = 'block';
  document.getElementById('consult-chat-view').style.display = 'none';
  document.getElementById('consult-report-view').style.display = 'none';
  document.getElementById('cf-title').value = '';
  document.getElementById('cf-description').value = '';
  document.getElementById('cf-country').value = '';
  document.getElementById('cf-state').value = '';
  document.querySelectorAll('.domain-opt').forEach(d=>d.classList.remove('selected'));
  document.querySelectorAll('.urgency-opt').forEach(u=>{u.classList.remove('selected'); if(u.classList.contains('medium'))u.classList.add('selected');});
  document.getElementById('chat-area').innerHTML = '';
  document.getElementById('cf-err').style.display = 'none';
  const hint = document.getElementById('domain-template-hint');
  if (hint) { hint.style.display = 'none'; hint.innerHTML = ''; }
  const backBtn = document.getElementById('chat-back-report-btn');
  if (backBtn) backBtn.style.display = 'none';
  updateQuickReplies('intake');
  setProgressStep('intake');
}

function updateQuickReplies(stage) {
  const qr = document.getElementById('chat-quick-replies');
  if (qr) qr.style.display = stage === 'document_choice' ? 'flex' : 'none';
}

async function sendQuickReply(text) {
  if (!_activeCaseId) return;
  updateQuickReplies('processing');
  await sendChatRaw(text);
}

function setProgressStep(stage) {
  const stageIdx = {intake:1,post_intake:1,research:2,advice:3,document_choice:4,complete:5};
  const idx = stageIdx[stage] || 1;
  for (let i = 1; i <= 5; i++) {
    const ps = document.getElementById('ps-' + i);
    if (!ps) continue;

    ps.classList.remove('done', 'active');

    if (i < idx) {
        ps.classList.add('done');
    } else if (i === idx) {
        ps.classList.add('active');
    }

    const pc = document.getElementById('pc-' + i);
    if (pc) {
        pc.classList.toggle('done', i < idx);
    }
}
}

// ═══════════════════════════════════════════════════════
// CHAT
// ═══════════════════════════════════════════════════════
async function sendChatMessage() {
  const input = document.getElementById('chat-input');
  const text  = input.value.trim();
  if (!text || !_activeCaseId) return;
  input.value = ''; input.style.height = '44px';
  await sendChatRaw(text);
}

async function sendChatRaw(text) {
  if (!_activeCaseId) return;
  const chatArea = document.getElementById('chat-area');
  const sendBtn  = document.getElementById('chat-send-btn');

  if (text !== 'Hello, I need help with my legal issue.') {
    appendMsg(chatArea,'user', text);
  }
  sendBtn.disabled = true;
  const typing = appendTyping(chatArea);

  try {
    const r = await apiFetch(`/cases/${_activeCaseId}/chat`,'POST',{message:text});
    typing.remove();
    appendMsg(chatArea,'assistant', r.reply);
    setProgressStep(r.stage);
    updateQuickReplies(r.stage);

    if (r.complete && r.outputs) {
      showConsultReport(r.outputs);
    }
  } catch(e) {
    typing.remove();
    appendMsg(chatArea,'err-msg', '⚠️ Error: '+e.message);
  }
  sendBtn.disabled = false;
  chatArea.scrollTop = chatArea.scrollHeight;
}

function showConsultViewMode(mode) {
  const chatView = document.getElementById('consult-chat-view');
  const repView  = document.getElementById('consult-report-view');
  if (mode === 'report') {
    chatView.style.display = 'none';
    repView.style.display  = 'flex';
  } else {
    repView.style.display  = 'none';
    chatView.style.display = 'flex';
  }
}

function downloadDraftText() {
  const el = document.getElementById('r-doc-text');
  if (!el) return;
  const blob = new Blob([el.textContent], { type: 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `legal_draft_${(_activeCaseId || 'document').slice(0, 8)}.txt`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function showConsultReport(outputs) {
  showConsultViewMode('report');
  const backBtn = document.getElementById('chat-back-report-btn');
  if (backBtn) backBtn.style.display = 'inline-flex';
  setProgressStep('complete');
  const firstTab = document.querySelector('#consult-report-view .rtab');
  if (firstTab) showReportTab('r-summary', firstTab);

  // Summary
  const intake = outputs.intake || {};
  let sh = `<h2>Case Summary</h2>`;
  sh += `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">`;
  if(intake.domain)       sh+=`<span class="tag tag-blue">${capitalize(intake.domain)}</span>`;
  if(intake.jurisdiction) sh+=`<span class="tag tag-green">${esc(intake.jurisdiction)}</span>`;
  if(intake.urgency)      sh+=`<span class="tag ${urgencyTag(intake.urgency)}">${capitalize(intake.urgency)} urgency</span>`;
  sh += `</div>`;
  if(intake.summary) sh+=`<p style="margin-bottom:12px">${esc(intake.summary)}</p>`;
  if(intake.key_facts?.length) {
    sh+=`<strong>Key Facts</strong><ul style="padding-left:18px;margin-top:6px">`;
    intake.key_facts.forEach(f=>{sh+=`<li style="margin-bottom:4px">${esc(f)}</li>`;});
    sh+=`</ul>`;
  }
  document.getElementById('r-summary').innerHTML = sh;

  // Research & Advice
  document.getElementById('r-research').innerHTML = `<h2>Legal Research Brief</h2>${mdToHtml(outputs.research||'Not available.')}`;
  document.getElementById('r-advice').innerHTML   = `<h2>Legal Advice</h2>${mdToHtml(outputs.advice||'Not available.')}`;

  // Compliance
  const comp = outputs.compliance;
  if (comp && comp.checks) {
    let ch = `<h2>Compliance Check</h2>`;
    const statusCls = {compliant:'tag-green',partially_compliant:'tag-warn',non_compliant:'tag-red',unknown:'tag-gray'};
    ch += `<div style="display:flex;align-items:center;gap:12px;margin-bottom:14px;flex-wrap:wrap">
      <span class="tag ${statusCls[comp.overall_status]||'tag-gray'}" style="font-size:13px;padding:4px 12px">${(comp.overall_status||'unknown').replace(/_/g,' ')}</span>
      <span style="font-size:13px;color:var(--muted)">Score: <b>${comp.compliance_score||0}/100</b></span>
    </div>`;
    if (comp.applicable_laws?.length) {
      ch += `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px">${comp.applicable_laws.map(l=>`<span class="tag tag-blue">${esc(l)}</span>`).join('')}</div>`;
    }
    if (comp.checks.length) {
      ch += `<div>`;
      comp.checks.forEach(c=>{
        const cls = c.status==='PASS'?'ci-pass':c.status==='FAIL'?'ci-fail':'ci-warn';
        ch+=`<div class="compliance-item">
          <span class="ci-status ${cls}">${c.status}</span>
          <div><div style="font-weight:600;font-size:13px">${esc(c.requirement)}</div>
          <div style="font-size:12px;color:var(--muted);margin-top:2px">${esc(c.explanation||'')}${c.law_reference?` <em>[${esc(c.law_reference)}]</em>`:''}</div></div>
        </div>`;
      });
      ch += `</div>`;
    }
    if (comp.remediation?.length) {
      ch+=`<div style="margin-top:14px"><strong>Remediation Steps</strong><ol style="padding-left:18px;margin-top:6px">`;
      comp.remediation.forEach(r=>{ch+=`<li style="margin-bottom:4px;font-size:13px">${esc(r)}</li>`;});
      ch+=`</ol></div>`;
    }
    document.getElementById('r-compliance').innerHTML = ch;
  } else {
    document.getElementById('r-compliance').innerHTML = '<h2>Compliance Check</h2><p style="color:var(--muted)">Not available for this case.</p>';
  }

  // Document
  if (outputs.document) {
    document.getElementById('r-document').innerHTML = `<h2>Drafted Legal Document</h2>
      <div style="display:flex;justify-content:flex-end;gap:8px;margin-bottom:10px">
        <button class="btn btn-ghost btn-sm" onclick="downloadDraftText()">&#11015; Download .txt</button>
        <button class="btn btn-ghost btn-sm" onclick="copyToClipboard('r-doc-text')">&#128203; Copy</button>
      </div>
      <pre id="r-doc-text" style="white-space:pre-wrap;font-size:13px;line-height:1.7;font-family:inherit">${esc(outputs.document)}</pre>
      <div class="disclaimer">${esc(outputs.document.includes('DISCLAIMER')?'':'⚠️ Template only. Consult a lawyer before using.')}</div>`;
  } else {
    document.getElementById('r-document').innerHTML = '<h2>Document Drafting</h2><p style="color:var(--muted)">No document was drafted for this session.</p>';
  }
}

function showReportTab(id, tabEl) {
  const tabs = ['r-summary','r-research','r-advice','r-compliance','r-document'];
  tabs.forEach(t=>{const e=document.getElementById(t); if(e) e.style.display=t===id?'block':'none';});
  document.querySelectorAll('#consult-report-view .rtab').forEach(t=>t.classList.remove('active'));
  tabEl.classList.add('active');
}

async function generatePdfReport() {
  if (!_activeCaseId) return;
  showLoading('Generating PDF report…');
  try {
    const r = await apiFetch(`/cases/${_activeCaseId}/report`,'POST',{});
    hideLoading();
    if (r.pdf_ready) {
      showToast('PDF report ready! Downloading…','success');
      await downloadReport(r.report.id);
    } else {
      showToast('Report saved (PDF generation requires reportlab package)','info');
    }
    loadReports();
  } catch(e) { hideLoading(); showToast('Report error: '+e.message,'error'); }
}

// ═══════════════════════════════════════════════════════
// CASES
// ═══════════════════════════════════════════════════════
async function loadCases() {
  try {
    const r = await apiFetch('/cases');
    _allCases = r.cases || [];
    renderCases(_allCases);
  } catch(e) { showToast('Failed to load cases','error'); }
}

function renderCases(cases) {
  const tbody = document.getElementById('cases-tbody');
  const empty = document.getElementById('cases-empty');
  if (!cases.length) { tbody.innerHTML=''; empty.style.display='block'; return; }
  empty.style.display='none';
  tbody.innerHTML = cases.map(c=>`
    <tr>
      <td><span style="font-weight:600">${esc(c.title)}</span></td>
      <td>${domainIcon(c.case_type)} ${capitalize(c.case_type)}</td>
      <td>${esc(c.country||'')}${c.state?', '+esc(c.state):''}</td>
      <td><span class="tag ${urgencyTag(c.urgency)}">${c.urgency}</span></td>
      <td><span class="tag ${statusTag(c.status)}">${c.status}</span></td>
      <td style="color:var(--muted)">${fmtDate(c.updated_at)}</td>
      <td><div style="display:flex;gap:6px">
        <button class="btn btn-ghost btn-sm" onclick="openCase('${c.id}')">Open</button>
        <button class="btn btn-danger btn-sm" onclick="deleteCase('${c.id}')">&#128465;</button>
      </div></td>
    </tr>`).join('');
}

function filterCases() {
  const q = (document.getElementById('case-search').value||'').toLowerCase();
  const st = document.getElementById('case-status-filter').value;
  const dm = document.getElementById('case-domain-filter').value;
  let filtered = _allCases.filter(c => {
    if (q && !(c.title||'').toLowerCase().includes(q)) return false;
    if (st && c.status !== st) return false;
    if (dm && c.case_type !== dm) return false;
    return true;
  });
  renderCases(filtered);
}

async function openCase(id) {
  navigate('consultation', { preserveCase: true });
  _activeCaseId = id;
  document.getElementById('consult-form-view').style.display = 'none';
  document.getElementById('consult-chat-view').style.display = 'flex';
  document.getElementById('consult-report-view').style.display = 'none';
  const chatArea = document.getElementById('chat-area');
  chatArea.innerHTML = '';
  showLoading('Loading case…');
  try {
    const res = await apiFetch(`/cases/${id}`);
    hideLoading();
    const c = res.case;
    setProgressStep(c.stage || 'intake');
    updateQuickReplies(c.stage || 'intake');
    appendMsg(chatArea, 'sys-msg', `Case: "${c.title}" · ${capitalize(c.case_type)} · ${urgencyLabel(c.urgency)}`);
    (c.chat_history || []).forEach(m => {
      if (m.role === 'user' || m.role === 'assistant') {
        appendMsg(chatArea, m.role, m.content);
      }
    });
    if (c.stage === 'complete' && (c.research || c.advice)) {
      showConsultReport({
        intake: c.intake_data || {},
        research: c.research,
        advice: c.advice,
        compliance: c.compliance || null,
        document: c.document || null,
      });
    }
  } catch (e) {
    hideLoading();
    appendMsg(chatArea, 'err-msg', '⚠️ Failed to restore case: ' + e.message);
  }
}

async function deleteCase(id) {
  if (!confirm('Delete this case? This cannot be undone.')) return;
  try { await apiFetch(`/cases/${id}`,'DELETE',{}); showToast('Case deleted','success'); loadCases(); } catch(e) { showToast('Delete failed','error'); }
}


// ═══════════════════════════════════════════════════════
// LEGAL ASSISTANT
// ═══════════════════════════════════════════════════════
function initAssistant() {
  const el = document.getElementById('assistant-chat-area');
  if (!el.children.length) {
    appendMsg(el,'assistant','Hello! I\'m your AI legal assistant. Ask me any legal question and I\'ll explain it in plain language with relevant law citations.\n\n⚠️ I provide general information only — not legal advice.');
  }
}

async function sendAssistantMessage() {
  const input = document.getElementById('assistant-input');
  const text  = input.value.trim(); if (!text) return;
  input.value=''; input.style.height='44px';
  const el  = document.getElementById('assistant-chat-area');
  const btn = document.getElementById('assistant-send-btn');
  appendMsg(el,'user',text);
  _assistantHistory.push({role:'user',content:text});
  btn.disabled=true;
  const typing=appendTyping(el);
  try {
    const r = await apiFetch('/assistant/chat','POST',{messages:_assistantHistory});
    typing.remove();
    appendMsg(el,'assistant',r.reply);
    _assistantHistory.push({role:'assistant',content:r.reply});
  } catch(e) { typing.remove(); appendMsg(el,'err-msg','⚠️ '+e.message); }
  btn.disabled=false;
  el.scrollTop=el.scrollHeight;
}

function clearAssistant() { document.getElementById('assistant-chat-area').innerHTML=''; _assistantHistory=[]; initAssistant(); }

// ═══════════════════════════════════════════════════════
// SEARCH LAWS
// ═══════════════════════════════════════════════════════
async function searchLaws() {
  const query = document.getElementById('law-query').value.trim();
  if (!query) return showToast('Please enter a query','info');
  const domain = document.getElementById('law-domain').value;
  const juris  = document.getElementById('law-jurisdiction').value.trim();
  showLoading('Researching law…');
  try {
    const r = await apiFetch('/assistant/chat','POST',{
      messages:[{role:'user',content:`Legal research request:\nDomain: ${domain||'general'}\nJurisdiction: ${juris||'unspecified'}\n\nQuestion: ${query}`}],
      context:{domain,jurisdiction:juris}
    });
    hideLoading();
    document.getElementById('law-result').style.display='block';
    document.getElementById('law-result-body').textContent = r.reply;
  } catch(e) { hideLoading(); showToast('Search failed: '+e.message,'error'); }
}

