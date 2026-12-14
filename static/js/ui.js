// ═══════════════════════════════════════════════════════
// UI HELPERS
// ═══════════════════════════════════════════════════════
function _cleanAssistantDisplay(text) {
  return (text || '').replace(/```json[\s\S]*?```/gi, '').trim() || text || '';
}

function appendMsg(container, cls, text) {
  const d = document.createElement('div');
  d.className = 'msg ' + cls;
  if (cls === 'assistant') {
    d.innerHTML = mdToHtml(_cleanAssistantDisplay(text));
  } else {
    d.textContent = text;
  }
  container.appendChild(d);
  container.scrollTop = container.scrollHeight;
  return d;
}
function appendTyping(container) {
  const d = document.createElement('div');
  d.className = 'typing-indicator';
  d.textContent = 'Agents working…';
  container.appendChild(d);
  container.scrollTop = container.scrollHeight;
  return d;
}
function showLoading(text='Processing…') {
  document.getElementById('loading-text').textContent = text;
  document.getElementById('loading-overlay').classList.add('show');
}
function hideLoading() { document.getElementById('loading-overlay').classList.remove('show'); }
function showToast(msg, type='info') {
  const el = document.createElement('div');
  el.className = `toast toast-${type}`;
  el.textContent = msg;
  document.getElementById('toast-container').appendChild(el);
  setTimeout(()=>el.remove(), 4000);
}
function setErr(id, msg) {
  const el = document.getElementById(id);
  if (el) { el.textContent = msg; el.style.display = 'block'; }
}
function clearErr(id) {
  const el = document.getElementById(id);
  if (el) { el.textContent = ''; el.style.display = 'none'; }
}
function copyToClipboard(id) {
  const el = document.getElementById(id);
  if (!el) return;
  navigator.clipboard.writeText(el.textContent).then(()=>showToast('Copied!','success'));
}
function mdToHtml(md) {
  return esc(md)
    .replace(/^## (.+)$/gm,'<strong style="display:block;font-size:14px;font-weight:700;margin:14px 0 4px;color:var(--accent)">$1</strong>')
    .replace(/^### (.+)$/gm,'<strong style="display:block;font-size:13px;font-weight:700;margin:10px 0 2px">$1</strong>')
    .replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>')
    .replace(/^- (.+)$/gm,'&nbsp;&nbsp;&bull; $1')
    .replace(/^\d+\. (.+)$/gm,'&nbsp;&nbsp;&#8226; $1')
    .replace(/\[(.+?)\]/g,'<em style="color:var(--accent)">[$1]</em>')
    .replace(/\n/g,'<br/>');
}
function esc(s) { return (s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
function capitalize(s) { return s?(s.charAt(0).toUpperCase()+s.slice(1).replace(/_/g,' ')):'' }
function fmtDate(iso) { if(!iso) return '—'; try { return new Date(iso).toLocaleDateString('en-GB',{day:'2-digit',month:'short',year:'numeric'}); } catch(e){return iso;} }
function fmtFileSize(b) { if(!b) return ''; if(b<1024) return b+'B'; if(b<1024*1024) return (b/1024).toFixed(1)+'KB'; return (b/1024/1024).toFixed(1)+'MB'; }
function urgencyLabel(u) { return {high:'High Urgency',medium:'Medium Urgency',low:'Low Urgency'}[u]||u; }
function urgencyTag(u) { return {high:'tag-red',medium:'tag-warn',low:'tag-green'}[u]||'tag-gray'; }
function statusTag(s) { return {active:'tag-blue',complete:'tag-green',archived:'tag-gray',pending:'tag-warn'}[s]||'tag-gray'; }
function domainIcon(d) { return {employment:'&#128188;',family:'&#128106;',housing:'&#127968;',criminal:'&#9878;',immigration:'&#127758;',consumer:'&#128722;',civil_rights:'&#9878;',business:'&#128200;',other:'&#128196;'}[d]||'&#128196;'; }
function fileIcon(ext) { return {pdf:'&#128196;',docx:'&#128196;',doc:'&#128196;',txt:'&#128220;',png:'&#128247;',jpg:'&#128247;',jpeg:'&#128247;',gif:'&#128247;',webp:'&#128247;'}[ext]||'&#128196;'; }

// ═══════════════════════════════════════════════════════
// DARK MODE
// ═══════════════════════════════════════════════════════
function toggleDark() {
  _dark = !_dark;
  document.body.classList.toggle('dark', _dark);
  localStorage.setItem('la_dark', _dark?'1':'0');
}

