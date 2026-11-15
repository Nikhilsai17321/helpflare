const form = document.querySelector('#authForm');
const error = document.querySelector('#authError');
const submit = document.querySelector('#authSubmit');
const switchMode = document.querySelector('#switchMode');
let csrfToken = '';
let registering = false;
submit.disabled = true;

switchMode.addEventListener('click', () => {
  registering = !registering;
  document.querySelector('#loginTitle').textContent = registering ? 'Create your account.' : 'Welcome to HelpFlare.';
  document.querySelector('#loginIntro').textContent = registering
    ? 'Create an account to access the support finder.'
    : 'Sign in to find support pathways that may fit your situation.';
  document.querySelector('#password').autocomplete = registering ? 'new-password' : 'current-password';
  document.querySelector('#passwordHint').hidden = !registering;
  submit.textContent = registering ? 'Create account' : 'Sign in';
  document.querySelector('#switchText').textContent = registering ? 'Already have an account?' : 'New to HelpFlare?';
  switchMode.textContent = registering ? 'Sign in' : 'Create an account';
  error.hidden = true;
});

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  submit.disabled = true;
  error.hidden = true;
  try {
    const response = await fetch(`/api/auth/${registering ? 'register' : 'login'}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
      body: JSON.stringify({
        username: document.querySelector('#username').value.trim(),
        password: document.querySelector('#password').value,
      }),
      cache: 'no-store',
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Could not sign in. Try again.');
    window.location.assign('/');
  } catch (exception) {
    error.textContent = exception.message || 'Could not reach HelpFlare. Try again.';
    error.hidden = false;
  } finally {
    submit.disabled = false;
  }
});

fetch('/api/auth/session', { cache: 'no-store' })
  .then((response) => response.json())
  .then((data) => {
    csrfToken = data.csrf_token;
    if (data.authenticated) window.location.replace('/');
    else submit.disabled = false;
  })
  .catch(() => {
    error.textContent = 'Could not connect to HelpFlare. Refresh this page and try again.';
    error.hidden = false;
    submit.disabled = true;
  });
