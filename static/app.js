const form = document.querySelector('#searchForm');
const situationInput = document.querySelector('#situation');
const regionInput = document.querySelector('#region');
const resultList = document.querySelector('#resultsList');
const emptyState = document.querySelector('#emptyState');
const resultCount = document.querySelector('#resultCount');
const resultsIntro = document.querySelector('#resultsIntro');
const formError = document.querySelector('#formError');
const searchButton = document.querySelector('#searchButton');
let lastQuery = false;
let liveStream = null;
let searchController = null;
let authCsrfToken = '';

const node = (tag, className, text) => {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
};

function listDetail(parent, title, items) {
  if (!items?.length) return;
  const section = node('div', 'match-detail');
  section.append(node('strong', '', title));
  const list = node('ul');
  for (const item of items) list.append(node('li', '', item));
  section.append(list);
  parent.append(section);
}

function renderEligibilityScreening(card, screening) {
  if (!screening) return;
  const section = node('div', 'screening-result');
  const statusClass = screening.status === 'no_conflict_found' ? 'screening-likely'
    : screening.status === 'possible_conflict' ? 'screening-unlikely' : 'screening-check';
  const statusText = screening.status === 'no_conflict_found' ? 'No conflict found in answered checks'
    : screening.status === 'possible_conflict' ? 'Possible eligibility conflict' : 'Needs checking';
  section.append(node('strong', statusClass, `Screening: ${statusText}`));
  section.append(node('p', '', screening.summary));
  const list = node('ul');
  for (const check of screening.checks || []) list.append(node('li', '', check.message));
  if (list.childElementCount) section.append(list);
  card.append(section);
}

function renderMatches(matches) {
  resultList.replaceChildren();
  emptyState.hidden = matches.length > 0;
  resultCount.textContent = `${matches.length} ${matches.length === 1 ? 'lead' : 'leads'}`;
  if (!matches.length) {
    resultsIntro.textContent = 'No records matched this description yet. For local support, include your state and try again.';
    return;
  }
  resultsIntro.textContent = 'These possible leads are ordered by keyword overlap, not by a probability or eligibility score. Check each detail and official source.';
  for (const match of matches) {
    const card = node('article', 'match-card');
    const top = node('div', 'match-top');
    const titleGroup = node('div');
    titleGroup.append(node('h3', '', match.name), node('span', 'category', match.category));
    top.append(titleGroup);
    card.append(top);
    if (match.is_demo) card.append(node('span', 'demo-tag', 'Illustrative example'));
    card.append(node('p', '', match.description));
    listDetail(card, 'Available in', match.regions);
    listDetail(card, 'Matching needs', match.matched_needs);
    renderEligibilityScreening(card, match.eligibility_screening);
    listDetail(card, 'What to confirm', match.eligibility_checks);
    listDetail(card, 'Documents to check', match.documents);
    if (match.deadline_notes) {
      const deadline = node('div', 'match-detail');
      deadline.append(node('strong', '', 'Deadline information'), node('p', '', match.deadline_notes));
      card.append(deadline);
    }
    listDetail(card, 'How to proceed', match.application_steps);
    if (match.source_url && match.source_url.startsWith('https://')) {
      const link = node('a', 'source-link', `Check ${match.source_name} ↗`);
      link.href = match.source_url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      card.append(link);
    } else {
      card.append(node('div', 'no-source', 'No official source added yet. Do not use this example to apply.'));
    }
    if (match.last_verified_on) card.append(node('div', 'verified', `Source checked ${match.last_verified_on}`));
    resultList.append(card);
  }
}

async function search() {
  const situation = situationInput.value.trim();
  if (situation.length < 3) return;
  searchController?.abort();
  const controller = new AbortController();
  searchController = controller;
  formError.hidden = true;
  searchButton.disabled = true;
  searchButton.firstElementChild.textContent = 'Looking for possible support…';
  try {
    const response = await fetch('/api/recommendations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        situation,
        region: regionInput.value.trim(),
        eligibility_answers: {
          post_matric_student: document.querySelector('#postMatricStudent').value,
          welfare_category: document.querySelector('#welfareCategory').value,
          residence_type: document.querySelector('#residenceType').value,
          annual_income_band: document.querySelector('#annualIncomeBand').value,
          epass_excluded_course_or_admission: document.querySelector('#epassExcluded').value,
          application_type: document.querySelector('#applicationType').value,
          epass_renewal_requirements_met: document.querySelector('#renewalRequirements').value,
          bpl_card: document.querySelector('#bplCard').value,
          cheyutha_coverage_confirmed: document.querySelector('#cheyuthaCoverage').value,
          owns_pucca_house: document.querySelector('#ownsPuccaHouse').value,
          prior_housing_benefit: document.querySelector('#priorHousingBenefit').value,
        },
      }),
      cache: 'no-store',
      signal: controller.signal,
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Could not search the catalogue. Try again.');
    renderMatches(data.matches);
    lastQuery = true;
  } catch (error) {
    if (error.name === 'AbortError') return;
    formError.textContent = error.message || 'Could not reach HelpFlare. Check your connection and try again.';
    formError.hidden = false;
  } finally {
    if (searchController === controller) {
      searchButton.disabled = false;
      searchButton.firstElementChild.textContent = 'Find possible support';
    }
  }
}

form.addEventListener('submit', (event) => {
  event.preventDefault();
  search();
});

document.querySelector('#userLogout').addEventListener('click', async () => {
  try {
    const response = await fetch('/api/auth/logout', {
      method: 'POST',
      headers: { 'X-CSRF-Token': authCsrfToken },
      cache: 'no-store',
    });
    if (!response.ok) throw new Error('Could not sign out. Refresh and try again.');
    window.location.assign('/login');
  } catch (error) {
    document.querySelector('#liveStatus').textContent = error.message;
  }
});

situationInput.addEventListener('input', () => {
  document.querySelector('#charCount').textContent = `${situationInput.value.length.toLocaleString()} / 1,200`;
});

for (const button of document.querySelectorAll('.example-chip')) {
  button.addEventListener('click', () => {
    situationInput.value = button.dataset.example;
    if (button.dataset.region) regionInput.value = button.dataset.region;
    situationInput.dispatchEvent(new Event('input'));
    situationInput.focus();
  });
}

async function refreshCatalog() {
  try {
    const response = await fetch('/api/catalog', { cache: 'no-store' });
    const data = await response.json();
    const demos = data.programs.filter((program) => program.is_demo).length;
    const real = data.programs.length - demos;
    const banner = document.querySelector('#catalogBanner');
    banner.textContent = real === 0
      ? `Example catalogue (${demos} illustrative records). These are not real benefits; an administrator must add verified official support records before public use.`
      : `Live catalogue: ${real} verified record${real === 1 ? '' : 's'} and ${demos} illustrative example${demos === 1 ? '' : 's'}. Always confirm details with the official source.`;
    document.querySelector('#liveStatus').textContent = 'Live catalogue connected';
  } catch {
    document.querySelector('#liveStatus').textContent = 'Catalogue connection unavailable';
  }
}

function startApplication() {
  fetch('/api/auth/session', { cache: 'no-store' })
    .then((response) => response.json())
    .then((data) => {
      authCsrfToken = data.csrf_token;
      document.querySelector('#userGreeting').textContent = data.username || '';
      document.querySelector('#userLogout').hidden = !data.authenticated;
    });
  document.querySelector('#liveStatus').textContent = 'Connecting to the live catalogue…';
  refreshCatalog();
  if ('EventSource' in window && !liveStream) {
    liveStream = new EventSource('/api/events');
    liveStream.addEventListener('catalog-updated', () => {
      refreshCatalog();
      if (lastQuery) search();
    });
    liveStream.onerror = () => {
      document.querySelector('#liveStatus').textContent = 'Reconnecting to live catalogue…';
    };
  } else if (!('EventSource' in window)) {
    document.querySelector('#liveStatus').textContent = 'Live updates need a newer browser';
  }
}

startApplication();
