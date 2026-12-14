// Global API & application state helpers
const API = '/api';
let _token = localStorage.getItem('la_token') || '';
let _user  = JSON.parse(localStorage.getItem('la_user') || 'null');
let _activeCaseId = null;
let _pendingFile  = null;
let _selectedRole = 'citizen';
let _selectedDomain = '';
let _selectedUrgency = 'medium';
let _notifOpen = false;
let _allCases  = [];
let _allDocs   = [];
let _allReports = [];
let _assistantHistory = [];
let _forgotUserId = '';
let _forgotEmail  = '';
let _dark = localStorage.getItem('la_dark') === '1';

function _handleSessionExpired() {
  if (_token && typeof doLogout === 'function') {
    doLogout();
    if (typeof showToast === 'function') {
      showToast('Session expired. Please sign in again.', 'info');
    }
  }
}

// ═══════════════════════════════════════════════════════
// API HELPERS
// ═══════════════════════════════════════════════════════
async function apiFetch(path, method='GET', body=null, auth=true) {
  const opts = { method, headers:{'Content-Type':'application/json'} };
  if (auth && _token) opts.headers['Authorization'] = 'Bearer ' + _token;
  if (body && method!=='GET') opts.body = JSON.stringify(body);
  const resp = await fetch(API + path, opts);
  const data = await resp.json().catch(()=>({}));
  if (resp.status === 401 && auth) {
    _handleSessionExpired();
  }
  if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
  return data;
}

async function apiUpload(path, formData) {
  const opts = { method: 'POST', headers: {}, body: formData };
  if (_token) opts.headers['Authorization'] = 'Bearer ' + _token;
  const resp = await fetch(API + path, opts);
  const data = await resp.json().catch(()=>({}));
  if (resp.status === 401) {
    _handleSessionExpired();
  }
  if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
  return data;
}
