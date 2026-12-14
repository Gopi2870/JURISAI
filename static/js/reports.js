// ═══════════════════════════════════════════════════════
// REPORTS
// ═══════════════════════════════════════════════════════
async function loadReports() {
  try {
    const r = await apiFetch('/reports');
    _allReports = r.reports || [];
    renderReports(_allReports);
  } catch(e) {}
}

function renderReports(reports) {
  const tbody = document.getElementById('reports-tbody');
  const empty = document.getElementById('reports-empty');
  if (!reports.length) { tbody.innerHTML=''; empty.style.display='block'; return; }
  empty.style.display='none';
  tbody.innerHTML = reports.map(r=>`
    <tr>
      <td style="font-weight:600">${esc(r.title)}</td>
      <td><span class="tag tag-blue">${capitalize(r.report_type)}</span></td>
      <td style="color:var(--muted)">${fmtDate(r.created_at)}</td>
      <td><div style="display:flex;gap:6px">
        ${r.file_path?`<button class="btn btn-ghost btn-sm" onclick="downloadReport('${r.id}')">&#11015; PDF</button>`:''}
        <button class="btn btn-danger btn-sm" onclick="deleteReport('${r.id}')">&#128465;</button>
      </div></td>
    </tr>`).join('');
}

function filterReports() {
  const q = (document.getElementById('report-search').value||'').toLowerCase();
  renderReports(_allReports.filter(r=>(r.title||'').toLowerCase().includes(q)));
}

async function downloadReport(id) {
  try {
    const resp = await fetch(`${API}/reports/${id}/download`, {
      headers: { 'Authorization': 'Bearer ' + _token }
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.error || `HTTP ${resp.status}`);
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `legal_aid_report_${id.slice(0, 8)}.pdf`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  } catch(e) {
    showToast('Download failed: ' + e.message, 'error');
  }
}

async function deleteReport(id) {
  if (!confirm('Delete this report?')) return;
  try { await apiFetch(`/reports/${id}`,'DELETE',{}); showToast('Report deleted','success'); loadReports(); } catch(e) {}
}

