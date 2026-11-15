const errorBox = document.querySelector('#adminError');
const recordList = document.querySelector('#recordList');
const form = document.querySelector('#programForm');
const loginForm = document.querySelector('#adminLogin');
const workspace = document.querySelector('#adminWorkspace');
const logoutButton = document.querySelector('#adminLogout');
let csrfToken = '';
const fields = {
  name: document.querySelector('#programName'),
  description: document.querySelector('#programDescription'),
  category: document.querySelector('#programCategory'),
  regions: document.querySelector('#programRegions'),
  needs: document.querySelector('#programNeeds'),
  eligibility_checks: document.querySelector('#programChecks'),
  screening_profile: document.querySelector('#screeningProfile'),
  documents: document.querySelector('#programDocuments'),
  deadline_notes: document.querySelector('#deadlineNotes'),
  application_steps: document.querySelector('#applicationSteps'),
  source_name: document.querySelector('#sourceName'),
  source_url: document.querySelector('#sourceUrl'),
  last_verified_on: document.querySelector('#verifiedDate'),
};
let editingId = null;

const node = (tag, className, text) => {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
};

function showError(message) {
  errorBox.textContent = message;
  errorBox.hidden = !message;
}

async function request(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase();
  const headers = { 'Content-Type': 'application/json', ...options.headers };
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method) && csrfToken) headers['X-CSRF-Token'] = csrfToken;
  const response = await fetch(path, {
    ...options,
    method,
    headers,
    credentials: 'same-origin',
    cache: 'no-store',
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || 'The request could not be completed.');
  return data;
}

function clearForm() {
  editingId = null;
  form.reset();
  document.querySelector('#formTitle').textContent = 'Add a verified record';
  document.querySelector('#saveProgram').textContent = 'Publish support record';
  document.querySelector('#cancelEdit').hidden = true;
}

function splitList(value) {
  return value.split(',').map((item) => item.trim()).filter(Boolean);
}

function splitLines(value) {
  return value.split('\n').map((item) => item.trim()).filter(Boolean);
}

function programPayload() {
  return {
    name: fields.name.value.trim(),
    description: fields.description.value.trim(),
    category: fields.category.value.trim(),
    regions: splitList(fields.regions.value),
    needs: splitList(fields.needs.value),
    eligibility_checks: splitList(fields.eligibility_checks.value),
    screening_profile: fields.screening_profile.value,
    documents: splitList(fields.documents.value),
    deadline_notes: fields.deadline_notes.value.trim(),
    application_steps: splitLines(fields.application_steps.value),
    source_name: fields.source_name.value.trim(),
    source_url: fields.source_url.value.trim() || null,
    last_verified_on: fields.last_verified_on.value || null,
    is_demo: document.querySelector('#isDemo').checked,
    status: 'published',
  };
}

function editProgram(program) {
  editingId = program.id;
  for (const [field, input] of Object.entries(fields)) {
    const value = program[field];
    input.value = Array.isArray(value) ? value.join(field === 'application_steps' ? '\n' : ', ') : (value || '');
  }
  document.querySelector('#isDemo').checked = program.is_demo;
  document.querySelector('#formTitle').textContent = 'Update support record';
  document.querySelector('#saveProgram').textContent = 'Save and publish update';
  document.querySelector('#cancelEdit').hidden = false;
  form.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function renderRecords(programs) {
  recordList.replaceChildren();
  document.querySelector('#recordCount').textContent = `${programs.length} records`;
  if (!programs.length) {
    recordList.append(node('p', 'muted', 'No support records in the catalogue yet.'));
    return;
  }
  for (const program of programs) {
    const row = node('article', 'admin-row');
    const top = node('div', 'admin-row-top');
    const info = node('div');
    info.append(node('h3', '', program.name));
    info.append(node('p', '', `${program.category} · ${program.status}${program.is_demo ? ' · illustrative demo' : ''}`));
    const actions = node('div', 'admin-row-actions');
    const edit = node('button', 'small-button', 'Edit');
    edit.type = 'button';
    edit.addEventListener('click', () => editProgram(program));
    const remove = node('button', 'small-button danger', 'Delete');
    remove.type = 'button';
    remove.addEventListener('click', async () => {
      if (!window.confirm(`Delete “${program.name}” from the catalogue?`)) return;
      try {
        await request(`/api/admin/programs/${program.id}`, { method: 'DELETE' });
        await loadRecords();
      } catch (error) {
        showError(error.message);
      }
    });
    actions.append(edit, remove);
    top.append(info, actions);
    row.append(top);
    row.append(program.source_url
      ? node('p', '', `${program.source_name} · verified ${program.last_verified_on || 'date not set'}`)
      : node('p', 'muted', 'No source URL — keep this clearly marked as example data.'));
    recordList.append(row);
  }
}

async function loadRecords() {
  showError('');
  try {
    const data = await request('/api/admin/programs');
    renderRecords(data.programs);
  } catch (error) {
    recordList.replaceChildren(node('p', 'muted', 'Could not load the catalogue.'));
    document.querySelector('#recordCount').textContent = 'Unavailable';
    showError(error.message);
  }
}

document.querySelector('#cancelEdit').addEventListener('click', clearForm);

loginForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  showError('');
  try {
    const data = await request('/api/admin/login', {
      method: 'POST',
      body: JSON.stringify({ password: document.querySelector('#adminPassword').value }),
    });
    csrfToken = data.csrf_token;
    document.querySelector('#adminPassword').value = '';
    loginForm.hidden = true;
    logoutButton.hidden = false;
    workspace.hidden = false;
    document.querySelector('#adminStatus').textContent = 'Signed in. Catalogue changes are protected by your admin session.';
    await loadRecords();
  } catch (error) {
    showError(error.message);
  }
});

logoutButton.addEventListener('click', async () => {
  try {
    await request('/api/admin/logout', { method: 'POST' });
    csrfToken = '';
    logoutButton.hidden = true;
    workspace.hidden = true;
    loginForm.hidden = false;
    document.querySelector('#adminStatus').textContent = 'Sign in to manage the catalogue.';
    await refreshSession();
  } catch (error) {
    showError(error.message);
  }
});

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  showError('');
  const button = document.querySelector('#saveProgram');
  button.disabled = true;
  try {
    const path = editingId ? `/api/admin/programs/${editingId}` : '/api/admin/programs';
    await request(path, { method: editingId ? 'PUT' : 'POST', body: JSON.stringify(programPayload()) });
    clearForm();
    await loadRecords();
  } catch (error) {
    showError(error.message);
  } finally {
    button.disabled = false;
  }
});

async function refreshSession() {
  try {
    const data = await request('/api/admin/session');
    csrfToken = data.csrf_token;
    loginForm.hidden = data.authenticated;
    logoutButton.hidden = !data.authenticated;
    workspace.hidden = !data.authenticated;
    document.querySelector('#adminStatus').textContent = data.authenticated
      ? 'Signed in. Catalogue changes are protected by your admin session.'
      : 'Sign in to manage the catalogue.';
    if (data.authenticated) await loadRecords();
  } catch (error) {
    loginForm.hidden = true;
    workspace.hidden = true;
    document.querySelector('#adminStatus').textContent = 'Admin access is not configured or available.';
    showError(error.message);
  }
}

refreshSession();
