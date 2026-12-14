// ═══════════════════════════════════════════════════════
// BOOT
// ═══════════════════════════════════════════════════════
window.addEventListener('DOMContentLoaded', () => {
  if (_dark) document.body.classList.add('dark');
  if (_token && _user) {
    showApp();
  } else {
    document.getElementById('auth-screen').style.display = 'flex';
  }
  // Close notif panel on outside click
  document.addEventListener('click', e => {
    if (!e.target.closest('#notif-btn') && !e.target.closest('#notif-panel')) {
      document.getElementById('notif-panel').style.display = 'none';
      _notifOpen = false;
    }
  });
  // Auto-resize chat textareas
  ['chat-input','assistant-input'].forEach(id => {
    const el = document.getElementById(id);
    if (!el) return;
    el.addEventListener('input', () => {
      el.style.height = '44px';
      el.style.height = Math.min(el.scrollHeight, 120) + 'px';
    });
    el.addEventListener('keydown', ev => {
      if (ev.key === 'Enter' && !ev.shiftKey) {
        ev.preventDefault();
        id === 'chat-input' ? sendChatMessage() : sendAssistantMessage();
      }
    });
  });
  // Auth form Enter-key submission
  const bindEnter = (id, fn) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('keydown', ev => { if (ev.key === 'Enter') { ev.preventDefault(); fn(); } });
  };
  bindEnter('li-pass', doLogin);
  bindEnter('su-pass', doSignup);
  bindEnter('fp-email', doForgotPassword);
  // Global Escape handler for modals, dropdowns, and mobile drawer
  document.addEventListener('keydown', ev => {
    if (ev.key === 'Escape') {
      if (typeof closeDocModal === 'function') closeDocModal();
      const np = document.getElementById('notif-panel');
      if (np) np.style.display = 'none';
      _notifOpen = false;
      document.body.classList.remove('sidebar-open');
    }
  });
});

function showApp() {
  document.getElementById('auth-screen').style.display = 'none';
  const shell = document.getElementById('app-shell');
  shell.classList.add('visible');
  // Update top bar
  const initials = (_user?.full_name || 'U').split(' ').map(w=>w[0]).join('').toUpperCase().slice(0,2);
  document.getElementById('tb-avatar').textContent = initials;
  document.getElementById('tb-user-name').textContent = _user?.full_name || '';
  document.getElementById('dash-welcome').textContent = `Welcome back, ${(_user?.full_name||'').split(' ')[0] || 'Counsellor'}!`;
  const isAdmin = _user?.role === 'admin';
  document.getElementById('sb-admin').style.display = isAdmin ? 'flex' : 'none';
  document.getElementById('sb-admin-div').style.display = isAdmin ? 'block' : 'none';
  navigate('dashboard');
  loadDashboard();
}

