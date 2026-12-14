// ═══════════════════════════════════════════════════════
// DOCUMENTS
// ═══════════════════════════════════════════════════════
async function loadDocuments() {
  try {
    const r  = await apiFetch('/documents');
    _allDocs = r.documents || [];
    renderDocuments(_allDocs);
    // Populate case-link dropdown
    const cr = await apiFetch('/cases');
    const sel = document.getElementById('doc-case-link');
    sel.innerHTML = '<option value="">None</option>' + (cr.cases||[]).map(c=>`<option value="${c.id}">${esc(c.title)}</option>`).join('');
  } catch(e) {}
}

function renderDocuments(docs) {
  const el = document.getElementById('doc-list');
  if (!docs.length) { el.innerHTML='<div class="empty-state"><div class="empty-icon">&#128194;</div><div class="empty-title">No documents yet</div></div>'; return; }
  el.innerHTML = docs.map(d=>`
    <div class="doc-list-item">
      <div class="doc-icon">${fileIcon(d.file_type)}</div>
      <div class="doc-info">
        <div class="doc-name">${esc(d.original_name)}</div>
        <div class="doc-meta">${capitalize(d.doc_category)} &bull; ${fmtFileSize(d.file_size)} &bull; ${fmtDate(d.created_at)}</div>
      </div>
      ${d.has_analysis?`<span class="tag tag-green">Analysed</span>`:`<span class="tag tag-gray">Raw</span>`}
      <div class="doc-actions">
        <button class="btn btn-ghost btn-sm" onclick="analyseDoc('${d.id}',this)">Analyse</button>
        ${d.doc_category==='contract'||d.doc_category==='agreement'?`<button class="btn btn-ghost btn-sm" onclick="reviewContract('${d.id}')">Review</button>`:''}
        <button class="btn btn-danger btn-sm" onclick="deleteDoc('${d.id}')">&#128465;</button>
      </div>
    </div>
    ${d.analysis?renderDocAnalysis(d.analysis):''}`).join('');
}

function renderDocAnalysis(analysis) {
  if (!analysis) return '';
  const rs = analysis.risk_score || 'low';
  const rn = analysis.risk_score_numeric || 0;
  const riskClass = `risk-${rs}`;
  let html = `<div class="risk-meter ${riskClass}" style="margin:0 0 10px 0">
    <div class="risk-circle">${rn}</div>
    <div>
      <div style="font-weight:700;font-size:14px">${capitalize(rs)} Risk</div>
      <div style="font-size:12px;color:var(--muted)">${esc(analysis.summary||'')}</div>
      ${(analysis.flags||[]).map(f=>`<span class="tag tag-warn" style="margin-right:4px;margin-top:4px">${esc(f)}</span>`).join('')}
    </div>
  </div>`;
  if (analysis.clauses?.length) {
    html += `<div style="padding:0 0 10px 0">`;
    analysis.clauses.forEach(c=>{
      const ct = c.risk_level==='high'?'tag-red':c.risk_level==='medium'?'tag-warn':'tag-green';
      html+=`<div style="display:flex;gap:8px;margin-bottom:6px;font-size:12px">
        <span class="tag ${ct}" style="flex-shrink:0">${c.risk_level}</span>
        <span><strong>${esc(c.name)}</strong> — ${esc(c.explanation||c.text||'')}</span>
      </div>`;
    });
    html += `</div>`;
  }
  return html;
}

function onDragOver(e) { e.preventDefault(); document.getElementById('drop-zone').classList.add('drag-over'); }
function onDragLeave(e) { document.getElementById('drop-zone').classList.remove('drag-over'); }
function onDrop(e) { e.preventDefault(); document.getElementById('drop-zone').classList.remove('drag-over'); if (e.dataTransfer.files[0]) handleFileSelect({files:e.dataTransfer.files}); }
function handleFileSelect(input) {
  const file = input.files[0]; if (!file) return;
  _pendingFile = file;
  document.getElementById('upload-fname').textContent = file.name;
  document.getElementById('upload-fmeta').textContent = fmtFileSize(file.size);
  document.getElementById('upload-preview').style.display = 'block';
  document.getElementById('upload-btn').style.display = 'inline-flex';
}

async function uploadDocument() {
  if (!_pendingFile) return;
  const category = document.getElementById('doc-category').value;
  const caseId   = document.getElementById('doc-case-link').value;
  const fd = new FormData();
  fd.append('file', _pendingFile);
  fd.append('category', category);
  if (caseId) fd.append('case_id', caseId);

  showLoading('Uploading & extracting text…');
  try {
    const resp = await fetch(`${API}/documents/upload`, {
      method:'POST', headers:{'Authorization':'Bearer '+_token}, body:fd
    });
    if (!resp.ok) { const e=await resp.json(); throw new Error(e.error||'Upload failed'); }
    hideLoading(); showToast('Document uploaded!','success');
    _pendingFile = null;
    document.getElementById('upload-preview').style.display='none';
    document.getElementById('upload-btn').style.display='none';
    document.getElementById('file-input').value='';
    loadDocuments();
  } catch(e) { hideLoading(); showToast('Upload error: '+e.message,'error'); }
}

async function analyseDoc(id, btn) {
  showLoading('Analysing document…');
  try {
    await apiFetch(`/documents/${id}/analyse`,'POST',{});
    hideLoading(); showToast('Analysis complete!','success'); loadDocuments();
  } catch(e) { hideLoading(); showToast('Analysis failed: '+e.message,'error'); }
}

async function reviewContract(id) {
  const party = prompt('Your role in this contract? (employee / employer / buyer / seller / tenant / landlord)', 'employee') || 'employee';
  const juris = prompt('Jurisdiction? (e.g. UK, US, India)', 'unspecified') || 'unspecified';
  showLoading('Reviewing contract for risky clauses…');
  try {
    const r = await apiFetch(`/documents/${id}/contract-review`,'POST',{party_role:party,jurisdiction:juris});
    hideLoading();
    const cr = r.contract_review;
    let msg = `Contract Review — ${capitalize(cr.overall_assessment||'unknown')} (Fairness: ${cr.fairness_score}/100)\n\n`;
    if (cr.risky_clauses?.length) {
      msg += cr.risky_clauses.map(c=>`[${c.severity?.toUpperCase()}] ${c.clause_type}\n→ ${c.risk_explanation}\n✏️ ${c.recommendation}`).join('\n\n');
    }
    showToast('Contract review complete — see document details','success');
    loadDocuments();
  } catch(e) { hideLoading(); showToast('Review failed: '+e.message,'error'); }
}

async function deleteDoc(id) {
  if (!confirm('Delete this document?')) return;
  try { await apiFetch(`/documents/${id}`,'DELETE',{}); showToast('Deleted','success'); loadDocuments(); } catch(e) {}
}

