const $ = s => document.querySelector(s);

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
}[c]));

let bank = [];
let topics = [];
let activeQuestions = [];
let activeAiQuiz = null;

function topicOptionGroups(items, showAccuracy = false) {
    const grouped = new Map();
    items.forEach(topic => {
        const subject = topic.subject_name || 'Other topics';
        if (!grouped.has(subject)) grouped.set(subject, []);
        grouped.get(subject).push(topic);
    });
    return [...grouped].map(([subject, chapters]) =>
        `<optgroup label="${esc(subject)}">${chapters.map(topic => `<option value="${topic.topic_id}">${esc(topic.topic_name)}${showAccuracy && topic.accuracy !== null ? ` · ${topic.accuracy}%` : ''}</option>`).join('')}</optgroup>`
    ).join('');
}

function toast(msg) {
    const x = $('#toast');
    x.textContent = msg;
    x.classList.add('show');
    setTimeout(() => x.classList.remove('show'), 2600);
}

async function load() {
    const auth = await fetch('/api/auth/me', { credentials: 'same-origin' });
    if (auth.status === 401) {
        location.replace('/');
        return;
    }

    const profile = await auth.json();
    $('#side-name').textContent = profile.account.name;
    $('#avatar').textContent = profile.account.name[0].toUpperCase();
    $('#top-avatar').textContent = profile.account.name[0].toUpperCase();

    try {
        const r = await fetch('/api/student/quizzes/questions', { credentials: 'same-origin' });
        const d = await r.json();
        if (!r.ok) throw Error(d.detail || 'Could not load practice questions');

        bank = d.questions;
        topics = d.topics;

        const practiceTopics = topics.filter(t => t.has_practice_questions);
        $('#quiz-topic').innerHTML = '<option value="">All available chapters</option>' + topicOptionGroups(practiceTopics, true);

        $('#ai-quiz-topic').innerHTML = '<option value="">Choose a chapter</option>' + topicOptionGroups(topics);

        await loadSavedAiQuizzes();

        if (!bank.length) {
            $('#quiz-start').innerHTML = '<h2>No practice questions are available yet</h2><p>Questions will appear when assessment material is added.</p>';
        }
    } catch (e) {
        toast(e.message);
    }
}

async function loadSavedAiQuizzes() {
    const root = $('#saved-ai-quizzes');
    try {
        const response = await fetch('/api/student/quizzes/generated', { credentials: 'same-origin' });
        const data = await response.json();
        if (!response.ok) throw Error(data.detail || 'Could not load your saved quizzes');

        if (!data.quizzes.length) {
            root.innerHTML = '<div class="ai-quiz-empty"><span>✦</span><h3>Your saved quizzes will appear here</h3><p>Generate a quiz above, then come back whenever you are ready to practice.</p></div>';
            return;
        }

        root.innerHTML = data.quizzes.map(quiz => `
          <article class="saved-ai-quiz-card">
            <div class="saved-ai-quiz-mark">✎</div>
            <div class="saved-ai-quiz-copy">
              <span class="saved-ai-quiz-topic">${esc(quiz.topic_name)} · ${esc(quiz.difficulty)}</span>
              <h3>${esc(quiz.title)}</h3>
              <p>${quiz.question_count} questions · ${Number(quiz.attempts) ? `${quiz.attempts} attempt${Number(quiz.attempts) === 1 ? '' : 's'}` : 'Not attempted yet'}</p>
            </div>
            <button class="button outline saved-ai-start" type="button" data-quiz-id="${quiz.quiz_id}">${Number(quiz.attempts) ? 'Practice again' : 'Start quiz'} <span>→</span></button>
          </article>
        `).join('');

        root.querySelectorAll('[data-quiz-id]').forEach(button => button.addEventListener('click', () => startAiQuiz(Number(button.dataset.quizId))));
    } catch (error) {
        root.innerHTML = '<p class="ai-quiz-error">Your saved quizzes could not be loaded right now. Use Refresh to try again.</p>';
        toast(error.message);
    }
}

function setAiQuizView(view) {
    const quizIsActive = view === 'active';
    const resultIsActive = view === 'results';
    $('#ai-quiz-active').classList.toggle('hidden', !quizIsActive);
    $('#ai-quiz-results').classList.toggle('hidden', !resultIsActive);
    $('#ai-quiz-panel').classList.toggle('hidden', quizIsActive || resultIsActive);
    $('.saved-ai-quizzes').classList.toggle('hidden', quizIsActive || resultIsActive);
    $('#quiz-start').classList.toggle('hidden', quizIsActive || resultIsActive);
    $('#quiz-active').classList.add('hidden');
    $('#quiz-results').classList.add('hidden');
    if (view === 'home') {
        $('#quiz-start').classList.remove('hidden');
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

async function startAiQuiz(quizId) {
    try {
        const response = await fetch(`/api/student/quizzes/generated/${quizId}`, { credentials: 'same-origin' });
        const data = await response.json();
        if (!response.ok) throw Error(data.detail || 'Could not open this quiz');
        activeAiQuiz = data;
        $('#ai-quiz-heading').textContent = data.quiz.title;
        $('#ai-quiz-count-label').textContent = `${data.questions.length} questions`;
        $('#ai-quiz-question-list').innerHTML = data.questions.map((question, index) => `
          <article class="quiz-question">
            <div class="question-number">QUESTION ${String(index + 1).padStart(2, '0')} <span>${esc(data.quiz.topic_name)}</span></div>
            <h3>${esc(question.question)}</h3>
            <div class="answer-choice-list">
              ${question.options.map(option => `
                <label class="answer-choice" for="ai-choice-${question.question_id}-${option.id}">
                  <input id="ai-choice-${question.question_id}-${option.id}" type="radio" name="ai-question-${question.question_id}" value="${option.id}">
                  <span><b>${option.id}.</b> ${esc(option.text)}</span>
                </label>
              `).join('')}
            </div>
          </article>
        `).join('');
        $('#submit-ai-quiz').disabled = false;
        setAiQuizView('active');
    } catch (error) {
        toast(error.message);
    }
}

async function generateAiQuiz() {
    const topicId = Number($('#ai-quiz-topic').value);
    if (!topicId) {
        toast('Choose a topic before generating a quiz.');
        $('#ai-quiz-topic').focus();
        return;
    }
    const button = $('#generate-ai-quiz');
    button.disabled = true;
    button.textContent = 'Generating…';
    try {
        const response = await fetch('/api/student/quizzes/generate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({
                topic_id: topicId,
                difficulty: $('#ai-quiz-difficulty').value,
                question_count: Number($('#ai-quiz-count').value)
            })
        });
        const data = await response.json();
        if (!response.ok) throw Error(data.detail || 'Could not generate a quiz');
        await loadSavedAiQuizzes();
        toast('Your quiz has been saved.');
        await startAiQuiz(data.quiz_id);
    } catch (error) {
        toast(error.message);
    } finally {
        button.disabled = false;
        button.innerHTML = 'Generate quiz <span>✦</span>';
    }
}

async function submitAiQuiz() {
    if (!activeAiQuiz) return;
    const answers = activeAiQuiz.questions.map(question => ({
        question_id: question.question_id,
        option_id: document.querySelector(`[name="ai-question-${question.question_id}"]:checked`)?.value || ''
    }));
    if (answers.some(answer => !answer.option_id)) {
        toast('Choose an answer for every question.');
        return;
    }

    const button = $('#submit-ai-quiz');
    button.disabled = true;
    try {
        const response = await fetch(`/api/student/quizzes/generated/${activeAiQuiz.quiz.assessment_id}/submit`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({ answers })
        });
        const submitted = await response.json();
        if (!response.ok) throw Error(submitted.detail || 'Could not submit this quiz');

        const resultResponse = await fetch(`/api/student/quizzes/generated/attempts/${submitted.attempt_id}`, { credentials: 'same-origin' });
        const result = await resultResponse.json();
        if (!resultResponse.ok) throw Error(result.detail || 'Your score was saved but the review could not be loaded');
        showAiResults(result);
        await loadSavedAiQuizzes();
    } catch (error) {
        toast(error.message);
        button.disabled = false;
    }
}

function showAiResults(result) {
    const attempt = result.attempt;
    $('#ai-result-score').textContent = `${Math.round(Number(attempt.score))}%`;
    $('#ai-result-heading').textContent = Number(attempt.score) >= 80 ? 'Great progress!' : Number(attempt.score) >= 50 ? 'Good effort—keep practicing.' : 'A useful first step.';
    $('#ai-result-summary').textContent = `You answered ${attempt.correct_count} of ${attempt.question_count} correctly. Your result has been added to Learning Gaps.`;
    $('#ai-result-answers').innerHTML = result.answers.map(answer => `
      <article class="result-answer ${answer.is_correct ? 'answer-correct' : 'answer-incorrect'}">
        <div class="result-answer-head"><span>${answer.is_correct ? '✓ Correct' : '↺ Review this answer'}</span><small>${esc(attempt.topic_name)}</small></div>
        <h3>${esc(answer.question)}</h3>
        <p><b>Your answer:</b> ${esc(answer.selected_option.id)}. ${esc(answer.selected_option.text)}</p>
        <p><b>Correct answer:</b> ${esc(answer.correct_option.id)}. ${esc(answer.correct_option.text)}</p>
        <div class="answer-explanation">${esc(answer.explanation)}</div>
      </article>
    `).join('');
    $('#submit-ai-quiz').disabled = false;
    setAiQuizView('results');
}

function beginQuiz() {
    const topicValue = $('#quiz-topic').value;
    let available = topicValue ? bank.filter(q => q.topic_id === Number(topicValue)) : bank.slice();

    available = available.sort(() => Math.random() - .5).slice(0, Math.min(5, available.length));

    if (!available.length) {
        toast('There are no questions for that topic yet.');
        return;
    }

    activeQuestions = available;
    $('#quiz-start').classList.add('hidden');
    $('#quiz-results').classList.add('hidden');
    $('#quiz-active').classList.remove('hidden');
    $('#quiz-count').textContent = `${activeQuestions.length} questions`;
    $('#quiz-heading').textContent = topicValue
        ? topics.find(t => t.topic_id === Number(topicValue))?.topic_name + ' practice'
        : 'Mixed-topic practice';

    $('#quiz-question-list').innerHTML = activeQuestions.map((q, i) => `
    <article class="quiz-question">
      <div class="question-number">QUESTION ${String(i + 1).padStart(2, '0')} <span>${esc(q.topic_name)}</span></div>
      <h3>${esc(q.question_text)}</h3>
      ${q.options.length ? `
        <div class="answer-choice-list">
          ${q.options.slice().sort(() => Math.random() - .5).map((option, j) => `
            <label class="answer-choice" for="choice-${q.question_id}-${j}">
              <input id="choice-${q.question_id}-${j}" type="radio" name="question-${q.question_id}" value="${esc(option)}">
              <span>${esc(option)}</span>
            </label>
          `).join('')}
        </div>
      ` : `
        <label for="answer-${q.question_id}">Your answer</label>
        <input id="answer-${q.question_id}" class="quiz-answer-input" autocomplete="off" placeholder="Write your answer">
      `}
    </article>
  `).join('');

    window.scrollTo({ top: 0, behavior: 'smooth' });
}

async function submitQuiz() {
    const answers = activeQuestions.map(q => {
        const selected = document.querySelector(`[name="question-${q.question_id}"]:checked`);
        const typed = $(`#answer-${q.question_id}`);
        return {
            question_id: q.question_id,
            answer: selected?.value || typed?.value.trim() || ''
        };
    });

    const missing = answers.find(a => !a.answer);
    if (missing) {
        toast('Answer each question before checking your quiz.');
        return;
    }

    const topicValue = $('#quiz-topic').value;
    const payload = {
        topic_id: topicValue ? Number(topicValue) : null,
        answers
    };

    const btn = $('#submit-quiz');
    btn.disabled = true;

    try {
        const r = await fetch('/api/student/quizzes/submit', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify(payload)
        });
        const d = await r.json();
        if (!r.ok) throw Error(d.detail || 'Could not submit quiz');

        showResults(d);
    } catch (e) {
        toast(e.message);
    } finally {
        btn.disabled = false;
    }
}

function showResults(d) {
    $('#quiz-active').classList.add('hidden');
    $('#quiz-results').classList.remove('hidden');
    $('#result-score').textContent = `${Math.round(d.score)}%`;
    $('#result-heading').textContent = d.score >= 80 ? 'Great progress!' : d.score >= 50 ? 'Good effort—keep practicing.' : 'A useful first step.';
    $('#result-summary').textContent = `You answered ${d.correct_count} of ${d.question_count} correctly. Your saved results update your Learning Gaps and Learning Plan.`;

    $('#result-answers').innerHTML = d.answers.map(a => `
    <article class="result-answer ${a.is_correct ? 'answer-correct' : 'answer-incorrect'}">
      <div class="result-answer-head">
        <span>${a.is_correct ? '✓' : '↺'} &nbsp; ${a.is_correct ? 'Correct' : 'Review this answer'}</span>
        <small>${esc(a.topic_name)}</small>
      </div>
      <h3>${esc(a.question_text)}</h3>
      <p><b>Your answer:</b> ${esc(a.your_answer)}</p>
      ${a.is_correct ? '' : `<p><b>Correct answer:</b> ${esc(a.correct_answer)}</p><div class="answer-explanation">${esc(a.explanation)}</div>`}
    </article>
  `).join('');

    window.scrollTo({ top: 0, behavior: 'smooth' });
}

$('#start-quiz').addEventListener('click', beginQuiz);
$('#submit-quiz').addEventListener('click', submitQuiz);

$('#cancel-quiz').addEventListener('click', () => {
    $('#quiz-active').classList.add('hidden');
    $('#quiz-start').classList.remove('hidden');
});

$('#try-again').addEventListener('click', () => {
    $('#quiz-results').classList.add('hidden');
    $('#quiz-start').classList.remove('hidden');
    window.scrollTo({ top: 0, behavior: 'smooth' });
});

$('#generate-ai-quiz').addEventListener('click', generateAiQuiz);
$('#refresh-ai-quizzes').addEventListener('click', loadSavedAiQuizzes);
$('#submit-ai-quiz').addEventListener('click', submitAiQuiz);
$('#cancel-ai-quiz').addEventListener('click', () => setAiQuizView('home'));
$('#back-to-ai-quizzes').addEventListener('click', () => setAiQuizView('home'));

document.querySelectorAll('[data-logout]').forEach(b =>
    b.addEventListener('click', async () => {
        await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' });
        location.href = '/';
    })
);

load();
