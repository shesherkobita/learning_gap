const $ = (s) => document.querySelector(s); const $$ = (s) => [...document.querySelectorAll(s)];

const esc = (s) =>
    String(s ?? '').replace(/[&<>"']/g, (c) => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;',
    }[c]));

const toast = (message) => {
    const el = $('#toast');
    if (!el) return;
    el.textContent = message;
    el.classList.add('show');
    setTimeout(() => el.classList.remove('show'), 2600);
};

const json = async (response) => {
    let data;
    try {
        data = await response.json();
    } catch {
        throw Error('The server did not return a valid response');
    }
    if (response.status === 401) {
        location.href = '/';
        throw Error('Please sign in again');
    }
    if (!response.ok) throw Error(data.detail || 'The request failed');
    return data;
};

async function api(url, options = {}) {
    return json(
        await fetch(url, {
            credentials: 'same-origin',
            ...options,
            headers: {
                ...(options.body ? { 'Content-Type': 'application/json' } : {}),
                ...(options.headers || {}),
            },
        })
    );
}

async function profile() {
    const d = await api('/api/auth/me');
    $('#side-name') && ($('#side-name').textContent = d.account.name);
    $('#avatar') && ($('#avatar').textContent = d.account.name[0].toUpperCase());
    $('#top-avatar') && ($('#top-avatar').textContent = d.account.name[0].toUpperCase());
    return d.account;
}

$$('[data-logout]').forEach((b) => b.addEventListener('click', async () => { try { await api('/api/auth/logout', { method: 'POST' }); } finally { location.href = '/'; } })); $$
    ('[data-close]').forEach((b) =>
        b.addEventListener('click', () => $('#' + b.dataset.close)?.close())
    );

function dateLabel(value) {
    return value
        ? new Date(value).toLocaleString(undefined, {
            month: 'short',
            day: 'numeric',
            hour: 'numeric',
            minute: '2-digit',
        })
        : 'No due date';
}

function dateShort(value) {
    return value
        ? new Date(value).toLocaleDateString(undefined, {
            month: 'short',
            day: 'numeric',
            year: 'numeric',
        })
        : '—';
}

async function loadTeacherDashboard() {
    const who = await profile();
    const d = await api('/api/teacher/dashboard');

    $('#teacher-greeting').textContent = who.name.split(' ')[0];
    $('#teacher-department').textContent = d.department || 'Teacher overview';
    $('#teacher-date').textContent = new Intl.DateTimeFormat(undefined, {
        weekday: 'short',
        month: 'short',
        day: 'numeric',
    }).format(new Date());

    $('#t-active-classes').textContent = d.stats.active_classes;
    $('#t-students').textContent = d.stats.students;
    $('#t-pending').textContent = d.stats.pending_gradings;
    $('#t-at-risk').textContent = d.at_risk.length;

    $('#teacher-risk-list').innerHTML = d.at_risk.length
        ? d.at_risk
            .map(
                (s) =>
                    `<div class="teacher-list-row"><span class="risk-avatar">!</span><div class="teacher-list-copy"><b>${esc(s.name)}</b><small>${esc(s.class)} · ${s.scored_attempts} scored attempts</small></div><strong class="risk-score">${Number(s.average_score).toFixed(0)}%</strong></div>`
            )
            .join('')
        : '<div class="empty-note">No students are currently below the at-risk threshold.</div>';

    $('#teacher-deadlines').innerHTML = d.deadlines.length
        ? d.deadlines
            .map(
                (a) =>
                    `<div class="teacher-list-row"><span class="deadline-icon">◷</span><div class="teacher-list-copy"><b>${esc(a.title)}</b><small>${esc(a.class_title)} · ${esc(a.kind)}</small></div><time>${dateLabel(a.due_at)}</time></div>`
            )
            .join('')
        : '<div class="empty-note">No upcoming published assessments.</div>';

    $('#teacher-student-rows').innerHTML = d.students.length
        ? d.students
            .map(
                (s) =>
                    `<tr><td>${esc(s.name)}</td><td>${esc(s.class_name)}</td><td>${s.assessments}</td><td>${s.assessments ? `${Math.round(s.average)}%` : '—'}</td></tr>`
            )
            .join('')
        : '<tr><td colspan="4" class="empty-cell">No students are linked to your teacher account yet.</td></tr>';
}

let teacherClasses = [];
let managedCourseId = null;
let gradebookState = null;

async function loadClasses() {
    await profile();
    const d = await api('/api/teacher/classes');
    teacherClasses = d.classes;

    const root = $('#teacher-class-grid');
    root.innerHTML = teacherClasses.length
        ? teacherClasses
            .map(
                (c) =>
                    `<article class="teacher-class-card"><div class="teacher-class-art"><span>▦</span><span class="class-status ${c.is_published ? 'published' : 'draft'}">${c.is_published ? 'Available' : 'Paused'}</span></div><div class="teacher-class-card-body"><span class="course-dept">${esc(c.target_class)}${c.student_group && !['General','All Groups'].includes(c.student_group) ? ` · ${esc(c.student_group)}` : ''}</span><h3>${esc(c.title)}</h3><div class="class-card-meta"><span>${c.student_count} students</span><span>${c.material_count} materials</span><span>${c.announcement_count} notices</span></div><div class="course-card-actions"><button class="button primary manage-class" data-id="${c.course_id}">Manage course</button></div><button class="publish-toggle" data-id="${c.course_id}" data-published="${c.is_published}">${c.is_published ? 'Pause availability' : 'Make available'}</button></div></article>`
            )
            .join('')
        : '<div class="empty-course"><span>▦</span><h3>No courses yet</h3><p>Add a class and course from your department to make it available to matching students.</p></div>';

    root
        .querySelectorAll('.manage-class')
        .forEach((b) => b.addEventListener('click', () => manageClass(Number(b.dataset.id))));
    root.querySelectorAll('.publish-toggle').forEach((b) =>
        b.addEventListener('click', async () => {
            try {
                const published = b.dataset.published !== 'true';
                await api(`/api/teacher/classes/${b.dataset.id}/publish?published=${published}`, { method: 'PATCH' });
                await loadClasses();
                toast('Class visibility updated');
            } catch (e) {
                toast(e.message);
            }
        })
    );
}

async function loadGradebook(courseId = '') {
    const body = $('#gradebook-body');
    body.innerHTML = '<tr><td class="loading-line">Loading assessment marks…</td></tr>';
    const query = courseId ? `?course_id=${encodeURIComponent(courseId)}` : '';
    const data = await api(`/api/teacher/gradebook${query}`);
    gradebookState = data;

    const select = $('#gradebook-course');
    const previous = String(data.selected_course_id || courseId || '');
    select.innerHTML = data.classes.length
        ? data.classes.map(c => `<option value="${c.course_id}">${esc(c.title)}</option>`).join('')
        : '<option value="">No courses available</option>';
    select.value = previous;
    select.disabled = data.classes.length === 0;
    $('#refresh-gradebook').disabled = data.classes.length === 0;
    renderGradebook(data);
}

function renderGradebook(data) {
    const head = $('#gradebook-head');
    const body = $('#gradebook-body');
    const assessments = data.assessments || [];
    const entries = data.entries || [];
    const manualItems = [...new Map(entries.filter(e => e.assessment_id == null)
        .map(e => [`${e.category}::${e.item_name}`, { category: e.category, item_name: e.item_name }])).values()];

    $('#gradebook-count').textContent = `${data.students.length} student${data.students.length === 1 ? '' : 's'}`;
    head.innerHTML = `<tr><th>Student</th><th>Class</th>${assessments.map(a => `<th>${esc(a.title)}<small>${esc(a.kind)} · ${Number(a.total_points)} pts</small></th>`).join('')}${manualItems.map(i => `<th>${esc(i.item_name)}<small>${esc(i.category)}</small></th>`).join('')}</tr>`;

    if (!data.classes.length) {
        head.innerHTML = '';
        body.innerHTML = '<tr><td class="empty-cell">Create and publish a course first. Assessment marks will appear here for its enrolled students.</td></tr>';
        $('#gradebook-count').textContent = '0 students';
        return;
    }
    if (!data.students.length) {
        body.innerHTML = `<tr><td colspan="${2 + assessments.length + manualItems.length}" class="empty-cell">No students are enrolled in this course yet.</td></tr>`;
        return;
    }

    const entryForAssessment = new Map();
    const entryForManual = new Map();
    entries.forEach(entry => {
        if (entry.assessment_id != null) entryForAssessment.set(`${entry.student_id}:${entry.assessment_id}`, entry);
        else entryForManual.set(`${entry.student_id}:${entry.category}::${entry.item_name}`, entry);
    });
    body.innerHTML = data.students.map(student => {
        const assessmentCells = assessments.map(assessment => {
            const entry = entryForAssessment.get(`${student.student_id}:${assessment.assessment_id}`);
            if (!entry) return '<td>—</td>';
            if (entry.status !== 'graded' || entry.score == null) return '<td><span class="pending-pill">Pending grading</span></td>';
            return `<td><b>${Number(entry.score).toFixed(2).replace(/\.00$/, '')}</b><small>out of ${Number(entry.max_score).toFixed(2).replace(/\.00$/, '')}</small></td>`;
        }).join('');
        const manualCells = manualItems.map(item => {
            const entry = entryForManual.get(`${student.student_id}:${item.category}::${item.item_name}`);
            return entry ? `<td><b>${Number(entry.score).toFixed(2).replace(/\.00$/, '')}</b><small>out of ${Number(entry.max_score).toFixed(2).replace(/\.00$/, '')}</small></td>` : '<td>—</td>';
        }).join('');
        return `<tr><td><b>${esc(student.name)}</b><small>${esc(student.email)}</small></td><td>${esc(student.class)}</td>${assessmentCells}${manualCells}</tr>`;
    }).join('');

    if (!assessments.length && !manualItems.length) {
        head.innerHTML = '<tr><th>Student</th><th>Class</th></tr>';
        body.innerHTML = data.students.map(student => `<tr><td><b>${esc(student.name)}</b><small>${esc(student.email)}</small></td><td>${esc(student.class)}</td></tr>`).join('');
        body.insertAdjacentHTML('afterbegin', `<tr><td colspan="2" class="empty-cell">No published assessments yet. Marks will appear here after students submit and teachers grade them.</td></tr>`);
    }
}

$('#gradebook-course')?.addEventListener('change', e => {
    loadGradebook(e.currentTarget.value).catch(error => toast(error.message));
});
$('#refresh-gradebook')?.addEventListener('click', () => {
    loadGradebook($('#gradebook-course').value).catch(error => toast(error.message));
});

function openCourseDialog() {
    const form = $('#class-form');
    const dialog = $('#class-dialog');
    if (!form || !dialog) return;
    form.reset();
    $('#class-dialog-title').textContent = 'Add a course';
    const subjectSelect = form.elements.namedItem('subject_id');
    if (subjectSelect) {
        subjectSelect.innerHTML = '<option value="">Choose a class first</option>';
        subjectSelect.disabled = true;
    }
    $('#class-message').textContent = '';
    if (typeof dialog.showModal === 'function') dialog.showModal();
    else dialog.setAttribute('open', '');
}

async function loadCourseOptions() {
    const form = $('#class-form');
    const grade = Number(form.elements.grade.value);
    const select = form.elements.subject_id;
    if (!grade) { select.innerHTML = '<option value="">Choose a class first</option>'; select.disabled = true; return; }
    select.innerHTML = '<option value="">Loading courses…</option>';
    select.disabled = true;
    try {
        const data = await api(`/api/teacher/curriculum-subjects?grade=${grade}`);
        select.innerHTML = '<option value="">Choose a course</option>' + data.courses.map(c => `<option value="${c.subject_id}">${esc(c.subject_name)}</option>`).join('');
        select.disabled = data.courses.length === 0;
        if (!data.courses.length) select.innerHTML = '<option value="">No courses from your department for this class</option>';
    } catch (error) { select.innerHTML = `<option value="">${esc(error.message)}</option>`; }
}

$('#new-class')?.addEventListener('click', openCourseDialog);

const courseForm = $('#class-form');
courseForm?.elements.namedItem('grade')?.addEventListener('change', loadCourseOptions);

$('#class-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const f = e.currentTarget;
    const fields = Object.fromEntries(new FormData(f));
    const payload = { grade: Number(fields.grade), subject_id: Number(fields.subject_id) };
    const msg = $('#class-message');
    msg.textContent = '';

    try {
        await api('/api/teacher/classes', {
            method: 'POST',
            body: JSON.stringify(payload),
        });
        $('#class-dialog').close();
        await loadClasses();
        toast('Course added and published for matching students');
    } catch (err) {
        msg.textContent = err.message;
    }
});

async function manageClass(id) {
    managedCourseId = id;
    const c = teacherClasses.find((x) => x.course_id === id);
    $('#manage-class-title').textContent = c?.title || 'Class workspace';
    $('#class-content-dialog').showModal();
    await loadClassContent('materials');
}

$$('.workspace-tab').forEach((b) => b.addEventListener('click', () => {
    $$
        ('.workspace-tab').forEach((x) => x.classList.toggle('active', x === b));
    loadClassContent(b.dataset.workspace);
})
);

async function loadClassContent(mode) {
    const root = $('#class-workspace-content');
    root.innerHTML = '<div class="loading-line">Loading class content…</div>';

    try {
        const d = await api(`/api/teacher/classes/${managedCourseId}/content`);
        if (mode === 'materials') {
            root.innerHTML = `<form class="inline-create" id="material-form"><input name="title" required placeholder="Material title"><select name="material_type"><option value="link">Link</option><option value="notes">Study notes</option><option value="worksheet">Worksheet</option><option value="video">Video</option></select><input name="resource_url" type="url" required placeholder="https://…"><button class="button primary">Add material</button></form><div class="workspace-list">${d.materials.length
                ? d.materials
                    .map(
                        (m) =>
                            `<a class="workspace-record" href="${esc(m.resource_url)}" target="_blank" rel="noopener"><span>↗</span><div><b>${esc(m.title)}</b><small>${esc(m.material_type)} ·${dateShort(m.created_at)}</small></div></a>`
                    )
                    .join('')
                : '<div class="empty-note">No materials added yet.</div>'
                }</div>`;
        } else if (mode === 'announcements') {
            root.innerHTML = `<form class="inline-create announcement-create" id="announcement-form"><input name="title" required placeholder="Announcement title"><textarea name="body" required placeholder="Write a class announcement"></textarea><button class="button primary">Post announcement</button></form><div class="workspace-list">${d.announcements.length
                ? d.announcements
                    .map(
                        (a) =>
                            `<article class="workspace-record"><span>✦</span><div><b>${esc(a.title)}</b><p>${esc(a.body)}</p><small>${dateShort(a.created_at)}</small></div></article>`
                    )
                    .join('')
                : '<div class="empty-note">No announcements yet.</div>'
                }</div>`;
        } else {
            root.innerHTML = d.students.length
                ? `<div class="table-scroll"><table><thead><tr><th>STUDENT</th><th>EMAIL</th><th>CLASS</th></tr></thead><tbody>${d.students
                    .map((s) => `<tr><td>${esc(s.name)}</td><td>${esc(s.email)}</td><td>${esc(s.class)}</td></tr>`)
                    .join('')}</tbody></table></div>`
                : '<div class="empty-note">No students enrolled in this class yet.</div>';
        }

        $('#material-form')?.addEventListener('submit', (e) => saveClassContent(e, 'materials'));
        $('#announcement-form')?.addEventListener('submit', (e) => saveClassContent(e, 'announcements'));
    } catch (e) {
        root.innerHTML = `<div class="empty-note">${esc(e.message)}</div>`;
    }
}

async function saveClassContent(e, mode) {
    e.preventDefault();
    const form = e.currentTarget;
    const body = JSON.stringify(Object.fromEntries(new FormData(form)));
    try {
        await api(`/api/teacher/classes/${managedCourseId}/${mode}`, { method: 'POST', body });
        await loadClassContent(mode);
        await loadClasses();
        toast(mode === 'materials' ? 'Material added' : 'Announcement posted');
    } catch (err) {
        toast(err.message);
    }
}

let assessmentData = { assessments: [], classes: [] };
let activeStudentAssessment = null;

async function loadAssessments() {
    await profile();
    assessmentData = await api('/api/teacher/assessments');
    const classes = assessmentData.classes;
    $('#assessment-course').innerHTML = classes.map(c => `<option value="${c.course_id}">${esc(c.title)}</option>`).join('') || '<option value="">No classes available</option>';
    const items = assessmentData.assessments;
    $('#a-scheduled').textContent = items.filter(a => a.is_published).length;
    $('#a-submissions').textContent = items.reduce((sum, a) => sum + Number(a.submission_count), 0);
    $('#a-pending').textContent = items.reduce((sum, a) => sum + Number(a.pending_count), 0);
    $('#a-drafts').textContent = items.filter(a => !a.is_published).length;
    $('#assessment-rows').innerHTML = items.length ? items.map(a => `<tr>
      <td>${esc(a.title)}</td><td>${esc(a.class_title)}</td><td>${esc(a.kind)}</td><td>${dateLabel(a.due_at)}</td>
      <td>${a.submission_count}${a.pending_count ? ` <span class="pending-pill">${a.pending_count} pending</span>` : ''}</td>
      <td><span class="class-status ${a.is_published ? 'published' : 'draft'}">${a.is_published ? 'Published' : 'Draft'}</span></td>
      <td><button class="table-action view-submissions" data-id="${a.assessment_id}">Submissions</button><button class="table-action assessment-publish" data-id="${a.assessment_id}">${a.is_published ? 'Unpublish' : 'Publish'}</button></td>
    </tr>`).join('') : '<tr><td colspan="7" class="empty-cell">No assessments created yet.</td></tr>';
    $$('.view-submissions').forEach(b => b.addEventListener('click', () => viewSubmissions(Number(b.dataset.id))));
    $$('.assessment-publish').forEach(b => b.addEventListener('click', async () => {
        try { await api(`/api/teacher/assessments/${b.dataset.id}/publish`, { method: 'PATCH' }); await loadAssessments(); toast('Assessment status updated'); }
        catch (e) { toast(e.message); }
    }));
}

$('#new-assessment')?.addEventListener('click', () => {
    $('#assessment-form').reset(); $('#question-builder').innerHTML = ''; $('#assessment-message').textContent = '';
    const hasClasses = assessmentData.classes.length > 0;
    $('#assessment-course').disabled = !hasClasses;
    $('#assessment-class-needed').classList.toggle('hidden', hasClasses);
    $('#assessment-save').disabled = !hasClasses;
    $('#add-question').disabled = !hasClasses;
    $('#assessment-dialog').showModal();
});
$('#add-question')?.addEventListener('click', addQuestionRow);

function addQuestionRow() {
    const root = $('#question-builder');
    const row = document.createElement('section');
    row.className = 'teacher-question-row';
    row.innerHTML = `<div class="question-builder-head"><b>Question ${root.children.length + 1}</b><button type="button" class="remove-question">Remove</button></div>
      <label>Question<textarea class="tq-prompt" required minlength="2" rows="2" placeholder="Write the question"></textarea></label>
      <div class="dialog-two"><label>Question type<select class="tq-type"><option value="multiple_choice">MCQ</option><option value="short_answer">Theoretical</option></select></label><label>Points<input class="tq-points" type="number" min="0.1" step="0.1" value="1" required></label></div>
      <div class="mcq-fields"><div class="dialog-two"><label>Option A<input class="tq-option" data-letter="A" required></label><label>Option B<input class="tq-option" data-letter="B" required></label><label>Option C<input class="tq-option" data-letter="C" required></label><label>Option D<input class="tq-option" data-letter="D" required></label></div>
      <label>Correct option<select class="tq-correct"><option value="A">A</option><option value="B">B</option><option value="C">C</option><option value="D">D</option></select></label></div>
      <p class="muted-copy theoretical-note hidden">Students will write an answer. You will grade it manually after submission.</p>`;
    root.append(row);
    const type = row.querySelector('.tq-type');
    const updateType = () => {
        const isMcq = type.value === 'multiple_choice';
        row.querySelector('.mcq-fields').classList.toggle('hidden', !isMcq);
        row.querySelectorAll('.tq-option').forEach(input => input.required = isMcq);
        row.querySelector('.theoretical-note').classList.toggle('hidden', isMcq);
    };
    type.addEventListener('change', updateType);
    row.querySelector('.remove-question').addEventListener('click', () => { row.remove(); [...root.children].forEach((q, i) => q.querySelector('.question-builder-head b').textContent = `Question ${i + 1}`); });
    updateType();
}

$('#assessment-form')?.addEventListener('submit', async e => {
    e.preventDefault();
    const form = e.currentTarget;
    const fd = Object.fromEntries(new FormData(form));
    const questions = [...$$('.teacher-question-row')].map(row => {
        const answer_type = row.querySelector('.tq-type').value;
        const choices = answer_type === 'multiple_choice' ? [...row.querySelectorAll('.tq-option')].map(input => input.value.trim()) : [];
        const correctLetter = row.querySelector('.tq-correct')?.value;
        return { question_text: row.querySelector('.tq-prompt').value.trim(), answer_type, choices,
            correct_answer: answer_type === 'multiple_choice' ? choices['ABCD'.indexOf(correctLetter)] : null,
            points: Number(row.querySelector('.tq-points').value) };
    });
    if (!questions.length) { $('#assessment-message').textContent = 'Add at least one question.'; return; }
    const payload = { course_id: Number(fd.course_id), title: fd.title, kind: fd.kind,
        due_at: fd.due_at ? new Date(fd.due_at).toISOString() : null,
        total_points: Number(fd.total_points), description: fd.description, rubric: fd.rubric, questions };
    try {
        await api('/api/teacher/assessments', { method: 'POST', body: JSON.stringify(payload) });
        $('#assessment-dialog').close(); await loadAssessments(); toast('Assessment saved as a draft');
    } catch (err) { $('#assessment-message').textContent = err.message; }
});

async function viewSubmissions(id) {
    $('#submission-title').textContent = 'Assessment submissions';
    $('#submission-list').innerHTML = '<div class="loading-line">Loading submissions…</div>';
    $('#submission-dialog').showModal();
    try {
        const d = await api(`/api/teacher/assessments/${id}/submissions`);
        $('#submission-list').innerHTML = d.submissions.length ? d.submissions.map(s => {
            const responses = s.responses.map(q => {
                const isMcq = q.answer_type === 'multiple_choice';
                const isCorrect = isMcq && String(q.answer).trim().toLocaleLowerCase() === String(q.correct_answer).trim().toLocaleLowerCase();
                return `<div class="submission-question"><b>${esc(q.question_text)}</b><small>${isMcq ? 'MCQ' : 'Theoretical'} · ${Number(q.points)} points</small><p><b>Student answer:</b> ${esc(q.answer)}</p>${isMcq ? `<p class="${isCorrect ? 'grade-correct' : 'grade-incorrect'}">${isCorrect ? 'Correct' : `Incorrect · Correct option: ${esc(q.correct_answer)}`}</p>` : ''}${!isMcq && s.status === 'submitted' ? `<label>Points earned (out of ${Number(q.points)})<input class="theory-score" data-qid="${q.question_id}" type="number" min="0" max="${Number(q.points)}" step="0.01" required></label>` : ''}</div>`;
            }).join('');
            return `<article class="submission-card"><div class="submission-head"><div><b>${esc(s.name)}</b><small>${esc(s.class)} · submitted ${dateLabel(s.submitted_at)}</small></div><span class="class-status ${s.status === 'graded' ? 'published' : 'draft'}">${esc(s.status)}</span></div>
              ${responses}${s.status === 'submitted' ? `<form class="grade-submission-form" data-id="${s.submission_id}"><label>Feedback<textarea name="feedback" rows="2" placeholder="Feedback for student"></textarea></label><button class="button primary">Save theoretical grades</button></form>` : `<p class="submission-score">Final score: ${s.points_earned}/${s.total_points}</p><p>${esc(s.feedback || '')}</p>`}</article>`;
        }).join('') : '<div class="empty-note">No submissions yet.</div>';
        $$('.grade-submission-form').forEach(form => form.addEventListener('submit', async e => {
            e.preventDefault();
            const question_scores = Object.fromEntries([...form.closest('.submission-card').querySelectorAll('.theory-score')].map(input => [input.dataset.qid, Number(input.value)]));
            const feedback = new FormData(form).get('feedback');
            try { await api(`/api/teacher/submissions/${form.dataset.id}/grade`, { method: 'PATCH', body: JSON.stringify({ question_scores, feedback }) }); await viewSubmissions(id); await loadAssessments(); toast('Submission graded'); }
            catch (err) { toast(err.message); }
        }));
    } catch (err) { $('#submission-list').innerHTML = `<div class="empty-note">${esc(err.message)}</div>`; }
}

async function loadStudentAssessmentList() {
    const root = $('#student-assessment-list');
    try {
        await profile();
        const courseId = new URLSearchParams(location.search).get('course_id');
        const d = await api('/api/student/assessments' + (courseId ? `?course_id=${encodeURIComponent(courseId)}` : ''));
        root.innerHTML = d.assessments.length ? d.assessments.map(a => `<article class="teacher-class-card"><div class="teacher-class-art"><span>${a.kind === 'quiz' ? '▤' : '✎'}</span><span class="class-status ${a.status === 'graded' ? 'published' : a.status ? 'draft' : 'published'}">${esc(a.status || 'available')}</span></div><div class="teacher-class-card-body"><span class="course-dept">${esc(a.class_title)} · ${esc(a.kind)}</span><h3>${esc(a.title)}</h3><p>${esc(a.description || 'Complete and submit this assessment by its due date.')}</p><div class="class-card-meta"><span>Due ${dateLabel(a.due_at)}</span><span>${Number(a.total_points)} points</span>${a.points_earned !== null ? `<span>Score ${a.points_earned}</span>` : ''}</div>${a.status ? '' : `<button class="button primary open-student-assessment" data-id="${a.assessment_id}">Open assessment →</button>`}</div></article>`).join('') : '<div class="empty-course"><span>▣</span><h3>No assessments available</h3><p>Assessments appear here after your teacher publishes them for a course you are enrolled in.</p><a class="button outline" href="/student/courses">View My Courses</a></div>';
        root.querySelectorAll('.open-student-assessment').forEach(b => b.addEventListener('click', () => openStudentAssessment(Number(b.dataset.id))));
    } catch (err) {
        root.innerHTML = `<div class="empty-course"><h3>Could not load assessments</h3><p>${esc(err.message)}</p></div>`;
        throw err;
    }
}

async function openStudentAssessment(id) {
    try {
        const d = await api(`/api/student/assessments/${id}`);
        activeStudentAssessment = id;
        $('#student-assessment-title').textContent = d.assessment.title;
        $('#student-assessment-description').textContent = d.assessment.description || `${d.assessment.kind} · ${d.assessment.total_points} points · Due ${dateLabel(d.assessment.due_at)}`;
        $('#student-assessment-questions').innerHTML = d.questions.map((q, i) => `<div class="quiz-question"><div class="question-number">QUESTION ${i + 1} <span>${Number(q.points)} points</span></div><h3>${esc(q.question_text)}</h3>${q.answer_type === 'multiple_choice' ? q.choices.map((choice, j) => `<label class="answer-choice"><input type="radio" name="question-${q.question_id}" value="${esc(choice)}"><span>${'ABCD'[j]}. ${esc(choice)}</span></label>`).join('') : `<label>Your answer<textarea name="question-${q.question_id}" required rows="3"></textarea></label>`}</div>`).join('');
        $('#student-assessment-message').textContent = '';
        $('#student-assessment-dialog').showModal();
    } catch (err) { toast(err.message); }
}

$('#student-assessment-form')?.addEventListener('submit', async e => {
    e.preventDefault();
    const answers = [];
    for (const block of $$('#student-assessment-questions .quiz-question')) {
        const choice = block.querySelector('input[type="radio"]:checked');
        const theory = block.querySelector('textarea[name^="question-"]');
        const field = choice || theory;
        if (!field || !field.value.trim()) { toast('Answer every question before submitting'); return; }
        answers.push({ question_id: Number(field.name.replace('question-', '')), answer: field.value.trim() });
    }
    try {
        const d = await api(`/api/student/assessments/${activeStudentAssessment}/submit`, { method: 'POST', body: JSON.stringify({ answers }) });
        $('#student-assessment-dialog').close();
        toast(d.status === 'graded' ? `Auto-graded: ${d.points_earned}/${d.total_points}` : 'Submitted for teacher grading');
        await loadStudentAssessmentList();
    } catch (err) { $('#student-assessment-message').textContent = err.message; }
});

(async () => {
    try {
        const page = document.body.dataset.page;
        if (page === 'dashboard') await loadTeacherDashboard();
        else if (page === 'classes') await loadClasses();
        else if (page === 'gradebook') await loadGradebook();
        else if (page === 'assessments') await loadAssessments();
        else if (location.pathname.endsWith('/student/assessments')) await loadStudentAssessmentList();
    } catch (err) { toast(err.message); }
})();
