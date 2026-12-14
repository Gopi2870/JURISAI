// ═══════════════════════════════════════════════════════
// AUTH
// ═══════════════════════════════════════════════════════
function showAuthTab(tab) {
  ['li-err','su-err','fp-err','fp-err2'].forEach(clearErr);
  ['login','signup','forgot'].forEach(t => {
    document.getElementById('auth-'+t).style.display = t===tab ? 'block' : 'none';
  });
  document.querySelectorAll('.auth-tab').forEach((el,i) => {
    el.classList.toggle('active', (i===0&&tab==='login')||(i===1&&tab==='signup'));
  });
  if (tab==='forgot') document.querySelectorAll('.auth-tab').forEach(e=>e.classList.remove('active'));
}

function selectRole(el) {
  document.querySelectorAll('.role-opt').forEach(r=>r.classList.remove('selected'));
  el.classList.add('selected');
  _selectedRole = el.dataset.role;
}

function isValidEmailClient(email) {
  return /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email || '');
}

async function doLogin() {
  clearErr('li-err');
  const email = document.getElementById('li-email').value.trim();
  const pass  = document.getElementById('li-pass').value;
  if (!email || !pass) return setErr('li-err','Email and password required');
  if (!isValidEmailClient(email)) return setErr('li-err','Please enter a valid email address');
  showLoading('Signing in…');
  try {
    const r = await apiFetch('/auth/login', 'POST', {email, password:pass}, false);
    _token = r.token; _user = r.user;
    localStorage.setItem('la_token', _token);
    localStorage.setItem('la_user', JSON.stringify(_user));
    hideLoading(); showApp();
  } catch(e) { hideLoading(); setErr('li-err', e.message); }
}

async function doSignup() {
  clearErr('su-err');
  const name  = document.getElementById('su-name').value.trim();
  const email = document.getElementById('su-email').value.trim();
  const pass  = document.getElementById('su-pass').value;
  if (!name||!email||!pass) return setErr('su-err','All fields required');
  if (!isValidEmailClient(email)) return setErr('su-err','Please enter a valid email address');
  if (pass.length < 8) return setErr('su-err','Password must be at least 8 characters');
  showLoading('Creating account…');
  try {
    const r = await apiFetch('/auth/signup','POST',{full_name:name,email,password:pass,role:_selectedRole},false);
    _token = r.token; _user = r.user;
    localStorage.setItem('la_token',_token);
    localStorage.setItem('la_user',JSON.stringify(_user));
    hideLoading(); showApp();
  } catch(e) { hideLoading(); setErr('su-err',e.message); }
}

async function doForgotPassword() {
  const email = document.getElementById('fp-email').value.trim();
  if (!email) return setErr('fp-err','Email required');
  showLoading('Sending OTP…');
  try {
    const r = await apiFetch('/auth/forgot-password','POST',{email},false);
    _forgotUserId = r.user_id || '';
    _forgotEmail  = email;
    hideLoading();
    document.getElementById('forgot-step1').style.display = 'none';
    document.getElementById('forgot-step2').style.display = 'block';
    if (r.otp) showToast(`Dev mode — OTP: ${r.otp}`, 'info');
  } catch(e) { hideLoading(); setErr('fp-err',e.message); }
}

async function doResetPassword() {
  const otp  = document.getElementById('fp-otp').value.trim();
  const pass = document.getElementById('fp-newpass').value;
  if (!otp || !pass) return setErr('fp-err2','OTP and new password required');
  showLoading('Resetting password…');
  try {
    await apiFetch('/auth/reset-password','POST',{user_id:_forgotUserId,email:_forgotEmail,otp,new_password:pass},false);
    hideLoading(); showToast('Password reset! Please sign in.','success');
    showAuthTab('login');
  } catch(e) { hideLoading(); setErr('fp-err2',e.message); }
}

function doLogout() {
  _token=''; _user=null; _activeCaseId=null;
  localStorage.removeItem('la_token'); localStorage.removeItem('la_user');
  const sbAdmin = document.getElementById('sb-admin');
  const sbDiv = document.getElementById('sb-admin-div');
  if (sbAdmin) sbAdmin.style.display = 'none';
  if (sbDiv) sbDiv.style.display = 'none';
  document.getElementById('app-shell').classList.remove('visible');
  document.getElementById('auth-screen').style.display='flex';
  showAuthTab('login');
}


// ═══════════════════════════════════════════════════════
// PROFILE
// ═══════════════════════════════════════════════════════
function loadProfile() {
  clearErr('profile-err');
  document.getElementById('profile-avatar').textContent = (_user?.full_name||'U').split(' ').map(w=>w[0]).join('').toUpperCase().slice(0,2);
  document.getElementById('profile-name').textContent  = _user?.full_name||'';
  document.getElementById('profile-email').textContent = _user?.email||'';
  document.getElementById('profile-role').textContent  = _user?.role||'citizen';
  document.getElementById('p-name').value  = _user?.full_name||'';
  document.getElementById('p-email').value = _user?.email||'';
  document.getElementById('p-curpass').value = '';
  document.getElementById('p-newpass').value = '';
  document.getElementById('p-confirmpass').value = '';
}

async function saveProfile() {
  clearErr('profile-err');
  const fullName = document.getElementById('p-name').value.trim();
  const curPass  = document.getElementById('p-curpass').value;
  const newPass  = document.getElementById('p-newpass').value;
  const confPass = document.getElementById('p-confirmpass').value;

  if (!fullName) return setErr('profile-err', 'Full name cannot be empty');
  if (newPass || confPass) {
    if (newPass.length < 8) return setErr('profile-err', 'New password must be at least 8 characters');
    if (newPass !== confPass) return setErr('profile-err', 'New passwords do not match');
    if (!curPass) return setErr('profile-err', 'Current password is required to change password');
  }

  showLoading('Saving profile…');
  try {
    if (fullName !== (_user?.full_name || '')) {
      const res = await apiFetch('/auth/profile', 'PATCH', { full_name: fullName });
      _user = res.user;
      localStorage.setItem('la_user', JSON.stringify(_user));
      const initials = (_user.full_name || 'U').split(' ').map(w=>w[0]).join('').toUpperCase().slice(0,2);
      document.getElementById('tb-avatar').textContent = initials;
      document.getElementById('tb-user-name').textContent = _user.full_name;
    }
    if (newPass) {
      await apiFetch('/auth/change-password', 'POST', {
        current_password: curPass,
        new_password: newPass,
      });
    }
    hideLoading();
    loadProfile();
    showToast('Profile updated!', 'success');
  } catch (e) {
    hideLoading();
    setErr('profile-err', e.message);
  }
}

