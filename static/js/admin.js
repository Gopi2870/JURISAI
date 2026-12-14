// ═══════════════════════════════════════════════════════
// ADMIN
// ═══════════════════════════════════════════════════════
async function loadAdmin() {
  if (_user?.role !== 'admin') return;
  try {
    const [analytics, users] = await Promise.all([apiFetch('/admin/analytics'), apiFetch('/admin/users')]);
    const g = document.getElementById('admin-analytics');
    g.innerHTML = [
      ['Total Users',analytics.total_users,'&#128100;'],
      ['Total Cases',analytics.total_cases,'&#128196;'],
      ['Active Cases',analytics.active_cases,'&#9654;'],
      ['Complete Cases',analytics.complete_cases,'&#9989;'],
      ['Documents',analytics.total_documents,'&#128194;'],
      ['Reports',analytics.total_reports,'&#128202;'],
      ['Active Sessions',analytics.active_sessions,'&#129302;'],
    ].map(([lbl,val,icon])=>`<div class="analytics-card"><div style="font-size:22px">${icon}</div><div class="analytics-val">${val}</div><div class="analytics-lbl">${lbl}</div></div>`).join('');
    renderAdminUsers(users.users||[]);
    loadKnowledgeBase();
  } catch(e) { showToast('Admin load failed','error'); }
}

function renderAdminUsers(users) {
  const tbody = document.getElementById('admin-users-tbody');
  tbody.innerHTML = users.map(u=>`
    <tr>
      <td style="font-weight:600">${esc(u.full_name)}</td>
      <td>${esc(u.email)}</td>
      <td><span class="tag ${u.role==='admin'?'tag-red':u.role==='lawyer'?'tag-purple':'tag-blue'}">${u.role}</span></td>
      <td><span class="tag tag-gray">${u.provider}</span></td>
      <td>${u.is_active?'<span class="tag tag-green">Active</span>':'<span class="tag tag-red">Disabled</span>'}</td>
      <td><button class="btn btn-ghost btn-sm" onclick="toggleUserActive('${u.id}',${!u.is_active})">${u.is_active?'Disable':'Enable'}</button></td>
    </tr>`).join('');
}

async function adminSearchUsers() {
  const q = document.getElementById('admin-user-search').value;
  const r = document.getElementById('admin-role-filter').value;
  try {
    const res = await apiFetch(`/admin/users?q=${encodeURIComponent(q)}&role=${r}`);
    renderAdminUsers(res.users||[]);
  } catch(e) {}
}

async function toggleUserActive(id, active) {
  try { await apiFetch(`/admin/users/${id}`,'PATCH',{is_active:active}); showToast('User updated','success'); loadAdmin(); } catch(e) {}
}

function showAdminTab(id, el) {
  ['admin-users','admin-kb'].forEach(t=>{const e=document.getElementById(t);if(e)e.style.display=t===id?'block':'none';});
  document.querySelectorAll('#panel-admin .rtab').forEach(t=>t.classList.remove('active'));
  el.classList.add('active');
}

async function loadKnowledgeBase() {
  try {
    const r = await apiFetch('/admin/knowledge');
    const el = document.getElementById('kb-list');
    const docs = r.docs||[];
    if (!docs.length) { el.innerHTML='<p style="color:var(--muted);font-size:13px">No knowledge base documents yet.</p>'; return; }
    el.innerHTML = docs.map(d=>`<div class="doc-list-item">
      <div class="doc-icon">&#128218;</div>
      <div class="doc-info"><div class="doc-name">${esc(d.title)}</div>
      <div class="doc-meta">${capitalize(d.domain||'general')} &bull; ${esc(d.jurisdiction||'all')} &bull; ${capitalize(d.doc_type)}</div></div>
      <button class="btn btn-danger btn-sm" onclick="deleteKbDoc('${d.id}')">&#128465;</button>
    </div>`).join('');
  } catch(e) {}
}

function showAddKbDoc() { document.getElementById('kb-add-form').style.display='block'; }

async function addKbDoc() {
  const title   = document.getElementById('kb-title').value.trim();
  const content = document.getElementById('kb-content').value.trim();
  if (!title||!content) return showToast('Title and content required','error');
  try {
    await apiFetch('/admin/knowledge','POST',{
      title, content,
      domain:document.getElementById('kb-domain').value.trim(),
      jurisdiction:document.getElementById('kb-juris').value.trim(),
      doc_type:document.getElementById('kb-type').value,
      source_url:document.getElementById('kb-source').value.trim(),
    });
    showToast('Document added to knowledge base','success');
    document.getElementById('kb-add-form').style.display='none';
    loadKnowledgeBase();
  } catch(e) { showToast('Failed: '+e.message,'error'); }
}

async function deleteKbDoc(id) {
  if (!confirm('Delete this knowledge base document?')) return;
  try { await apiFetch(`/admin/knowledge/${id}`,'DELETE',{}); showToast('Deleted','success'); loadKnowledgeBase(); } catch(e) {}
}

