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
        ${d.doc_category==='contract'||d.doc_category==='agreement'?`<button class="btn btn-ghost btn-sm" onclick="openDocModal('contract','${d.id}')">Review</button>`:''}
        <button class="btn btn-ghost btn-sm" onclick="openDocModal('compliance','${d.id}')">Compliance</button>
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
        <span class="tag ${ct}" style="flex-shrink:0">${esc(c.risk_level)}</span>
        <span><strong>${esc(c.name)}</strong> — ${esc(c.explanation||c.text||'')}</span>
      </div>`;
    });
    html += `</div>`;
  }
  if (analysis.contract_review) {
    const cr = analysis.contract_review;
    html += `<div class="card" style="margin:6px 0 10px;padding:12px">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
        <strong>Contract Review</strong>
        <span class="tag tag-blue">${capitalize(cr.overall_assessment||'unknown')} (${cr.fairness_score??0}/100)</span>
      </div>
      <div style="font-size:12px;color:var(--muted);margin-bottom:8px">${esc(cr.negotiation_summary||'')}</div>
      ${(cr.risky_clauses||[]).map(rc=>{
        const st = rc.severity==='critical'||rc.severity==='high'?'tag-red':rc.severity==='medium'?'tag-warn':'tag-green';
        return `<div style="font-size:12px;margin-bottom:6px"><span class="tag ${st}">${esc(rc.severity||'medium')}</span> <strong>${esc(rc.clause_type||'')}</strong>: ${esc(rc.risk_explanation||'')} <em>(${esc(rc.recommendation||'')})</em></div>`;
      }).join('')}
    </div>`;
  }
  if (analysis.compliance) {
    const comp = analysis.compliance;
    html += `<div class="card" style="margin:6px 0 10px;padding:12px">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
        <strong>Document Compliance</strong>
        <span class="tag tag-purple">${capitalize(comp.overall_status||'unknown')} (${comp.compliance_score??0}/100)</span>
      </div>
      ${(comp.checks||[]).map(ch=>{
        const cls = ch.status==='PASS'?'ci-pass':ch.status==='FAIL'?'ci-fail':'ci-warn';
        return `<div class="compliance-item"><span class="ci-status ${cls}">${esc(ch.status)}</span><div><div style="font-size:12px;font-weight:600">${esc(ch.requirement)}</div><div style="font-size:11px;color:var(--muted)">${esc(ch.explanation||'')}</div></div></div>`;
      }).join('')}
    </div>`;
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
    await apiUpload('/documents/upload', fd);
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

let _docModalState = { mode: 'contract', docId: null };

function openDocModal(mode, docId) {
  _docModalState = { mode, docId };
  document.getElementById('doc-modal-title').textContent =
    mode === 'contract' ? 'Contract Risk Review' : 'Document Compliance Check';
  document.getElementById('doc-modal-contract-fields').style.display = mode === 'contract' ? 'block' : 'none';
  document.getElementById('doc-modal-compliance-fields').style.display = mode === 'compliance' ? 'block' : 'none';
  document.getElementById('doc-action-modal').classList.add('show');
}

function closeDocModal() {
  document.getElementById('doc-action-modal').classList.remove('show');
}

async function submitDocModal() {
  const { mode, docId } = _docModalState;
  if (!docId) return;
  const juris = document.getElementById('dm-jurisdiction').value.trim() || 'unspecified';
  closeDocModal();
  if (mode === 'contract') {
    const party = document.getElementById('dm-party-role').value;
    showLoading('Reviewing contract for risky clauses…');
    try {
      await apiFetch(`/documents/${docId}/contract-review`, 'POST', { party_role: party, jurisdiction: juris });
      hideLoading();
      showToast('Contract review complete!', 'success');
      loadDocuments();
    } catch (e) { hideLoading(); showToast('Review failed: ' + e.message, 'error'); }
  } else {
    const domain = document.getElementById('dm-domain').value;
    const scenario = document.getElementById('dm-scenario').value.trim() || 'Document compliance review';
    showLoading('Running compliance audit…');
    try {
      await apiFetch(`/documents/${docId}/compliance`, 'POST', { domain, jurisdiction: juris, scenario });
      hideLoading();
      showToast('Compliance check complete!', 'success');
      loadDocuments();
    } catch (e) { hideLoading(); showToast('Compliance failed: ' + e.message, 'error'); }
  }
}

async function deleteDoc(id) {
  if (!confirm('Delete this document?')) return;
  try { await apiFetch(`/documents/${id}`,'DELETE',{}); showToast('Deleted','success'); loadDocuments(); } catch(e) {}
}

