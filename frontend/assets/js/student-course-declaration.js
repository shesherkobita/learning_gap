const $ = s => document.querySelector(s);
let catalog;
const labels = { religion: 'religion', optional_subject: 'optional_subject', science_main: 'science_main', fourth_subject: 'fourth_subject' };
const safe = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function optionsFor(kind, group) {
  return catalog.choices.filter(item => item.choice_group === labels[kind] &&
    (!item.eligible_group || item.eligible_group === group) &&
    (item.student_group === group || item.student_group === 'All Groups' || item.student_group === 'General'));
}

function fill(select, items, placeholder, selectedId) {
  const uniq = [...new Map(items.map(item => [item.subject_id, item])).values()];
  select.innerHTML = `<option value="">${placeholder}</option>` + uniq.map(x => `<option value="${x.subject_id}" ${String(x.subject_id) === String(selectedId || '') ? 'selected' : ''}>${safe(x.subject_name)}</option>`).join('');
}

function refreshChoices() {
  const group = $('#student-group').value;
  fill($('#religion-subject'), optionsFor('religion', group), 'Choose a religion subject', catalog.declaration?.religion_subject_id);
  if (catalog.grade <= 8) {
    $('#optional-field').classList.remove('hidden');
    $('#main-field').classList.add('hidden');
    $('#fourth-field').classList.add('hidden');
    fill($('#optional-subject'), optionsFor('optional_subject', group), 'Choose one optional subject', catalog.declaration?.fourth_subject_id);
  } else {
    $('#optional-field').classList.add('hidden');
    $('#fourth-field').classList.remove('hidden');
    fill($('#fourth-subject'), optionsFor('fourth_subject', group), 'Choose one fourth subject', catalog.declaration?.fourth_subject_id);
    $('#main-field').classList.toggle('hidden', group !== 'Science');
    fill($('#main-subject'), optionsFor('science_main', group), 'Choose one main subject', catalog.declaration?.main_subject_id);
  }
}

$('#student-group').addEventListener('change', refreshChoices);
$('#declaration-form').addEventListener('submit', async event => {
  event.preventDefault();
  const message = $('#declaration-message');
  message.textContent = '';
  const group = $('#student-group').value;
  const payload = { student_group: group, religion_subject_id: Number($('#religion-subject').value) };
  if (catalog.grade <= 8) payload.optional_subject_id = Number($('#optional-subject').value);
  else {
    payload.fourth_subject_id = Number($('#fourth-subject').value);
    if (group === 'Science') payload.main_subject_id = Number($('#main-subject').value);
  }
  if (!payload.religion_subject_id || (catalog.grade <= 8 && !payload.optional_subject_id) || (catalog.grade >= 9 && (!payload.fourth_subject_id || (group === 'Science' && !payload.main_subject_id)))) {
    message.textContent = 'Please complete each required subject choice.';
    return;
  }
  const button = $('#save-declaration'); button.disabled = true;
  try {
    const response = await fetch('/api/student/curriculum/declaration', { method: 'POST', credentials: 'same-origin', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const data = await response.json();
    if (!response.ok) throw Error(data.detail || 'Could not save your choices');
    location.href = data.redirect;
  } catch (error) { message.textContent = error.message; button.disabled = false; }
});

document.querySelector('[data-logout]').addEventListener('click', async () => {
  await fetch('/api/auth/logout', {method:'POST', credentials:'same-origin'}); location.href='/';
});

(async () => {
  try {
    const response = await fetch('/api/student/curriculum/options', {credentials:'same-origin'});
    if (response.status === 401) { location.replace('/'); return; }
    if (!response.ok) throw Error('Could not load your curriculum options. Apply the database update and try again.');
    catalog = await response.json();
    const profile = await fetch('/api/auth/me', {credentials:'same-origin'}).then(r => r.json());
    const initial = profile.account.name[0].toUpperCase();
    $('#side-name').textContent = profile.account.name; $('#avatar').textContent = initial; $('#top-avatar').textContent = initial;
    $('#side-subtitle').textContent = `Class ${catalog.grade}`;
    $('#declaration-intro').textContent = catalog.grade <= 8
      ? 'Required class subjects are added automatically. Choose your religion and one optional subject.'
      : 'Required class and group subjects are added automatically. Choose your religion and fourth subject. Science students also choose one main subject.';
    const group = $('#student-group');
    group.innerHTML = catalog.groups.map(x => `<option value="${safe(x)}">${safe(x)}</option>`).join('');
    if (catalog.declaration?.student_group) group.value = catalog.declaration.student_group;
    $('#group-field').classList.toggle('hidden', catalog.grade <= 8);
    refreshChoices();
  } catch (error) { $('#declaration-message').textContent = error.message; }
})();
