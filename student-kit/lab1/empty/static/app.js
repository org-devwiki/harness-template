const $ = (id) => document.getElementById(id);
let mode = 'login';
let busy = false;

async function api(path, data) {
  const response = await fetch(path, {
    method: data === undefined ? 'GET' : 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'login-app' },
    ...(data === undefined ? {} : { body: JSON.stringify(data) }),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || '요청을 처리하지 못했어요. 다시 시도해 주세요.');
  return result;
}

function showUser(user) {
  $('loading').hidden = true;
  $('auth').hidden = Boolean(user);
  $('dashboard').hidden = !user;
  $('user-email').textContent = user?.email || '';
  $('password').value = '';
  $('password').type = 'password';
  $('toggle-password').textContent = '표시';
  $('toggle-password').setAttribute('aria-pressed', 'false');
  $('message').textContent = '';
  document.title = user ? '내 공간 · 모아' : '로그인 · 모아';
}

function setMode(next) {
  if (busy) return;
  mode = next;
  const register = mode === 'register';
  for (const name of ['login', 'register']) {
    $(`${name}-tab`).classList.toggle('active', name === mode);
    $(`${name}-tab`).setAttribute('aria-pressed', String(name === mode));
  }
  $('heading').textContent = register ? '새로운 시작을 함께해요' : '다시 만나 반가워요';
  $('description').textContent = register ? '이메일로 간편하게 나만의 공간을 만들어 보세요.' : '이메일로 나만의 공간에 로그인하세요.';
  $('password').autocomplete = register ? 'new-password' : 'current-password';
  $('password').value = '';
  $('submit').firstChild.textContent = register ? '계정 만들기 ' : '로그인 ';
  $('message').textContent = '';
}

$('login-tab').addEventListener('click', () => setMode('login'));
$('register-tab').addEventListener('click', () => setMode('register'));
$('toggle-password').addEventListener('click', () => {
  const visible = $('password').type === 'password';
  $('password').type = visible ? 'text' : 'password';
  $('toggle-password').textContent = visible ? '숨기기' : '표시';
  $('toggle-password').setAttribute('aria-pressed', String(visible));
});

$('auth-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  if (busy) return;
  busy = true;
  $('submit').disabled = true;
  $('submit').firstChild.textContent = '처리 중… ';
  $('message').textContent = '';
  try {
    const result = await api(`/api/${mode}`, { email: $('email').value, password: $('password').value });
    showUser(result.user);
    $('logout').focus();
  } catch (error) {
    $('message').textContent = error instanceof TypeError ? '서버에 연결할 수 없어요. 연결을 확인한 후 다시 시도해 주세요.' : error.message;
  } finally {
    busy = false;
    $('submit').disabled = false;
    $('submit').firstChild.textContent = mode === 'register' ? '계정 만들기 ' : '로그인 ';
  }
});

$('logout').addEventListener('click', async () => {
  $('logout').disabled = true;
  $('logout-message').textContent = '';
  try {
    await api('/api/logout', {});
    showUser(null);
    setMode('login');
    $('email').focus();
  } catch {
    $('logout-message').textContent = '로그아웃하지 못했어요. 연결을 확인하고 다시 시도해 주세요.';
  } finally {
    $('logout').disabled = false;
  }
});

async function refreshSession() {
  try {
    const result = await api('/api/session');
    showUser(result.user);
  } catch {
    showUser(null);
    $('message').textContent = '계정을 확인하지 못했어요. 서버 연결을 확인해 주세요.';
  }
}
refreshSession();
// Recheck after navigating back or changing accounts in another tab.
window.addEventListener('pageshow', (event) => { if (event.persisted) refreshSession(); });
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && !busy && !$('dashboard').hidden) refreshSession();
});
