/* ==========================================================================
   AI StudyMate – front-end behaviour
   Plain JavaScript on top of Bootstrap 5.

   Sections:
     1.  Small helpers
     2.  Sidebar + password visibility
     3.  AI Notes generator
     4.  AI Quiz generator
     5.  Ask AI chat
     6.  Exam mode
     7.  Study planner modal + confirmations
     8.  Progress charts
   ========================================================================== */

(function () {
  'use strict';

  /* ----------------------------------------------------------------------
     1. Small helpers
     ---------------------------------------------------------------------- */
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  /** Escape user/AI text before inserting it into HTML (prevents XSS). */
  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  /** Very small "markdown-lite" renderer for AI answers. */
  function formatAiText(text) {
    const lines = escapeHtml(text).split(/\r?\n/);
    let html = '';
    let listType = null;

    const closeList = () => {
      if (listType) { html += '</' + listType + '>'; listType = null; }
    };
    const inline = (line) => line
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/`([^`]+)`/g, '<code>$1</code>');

    lines.forEach((raw) => {
      const line = raw.trim();
      if (!line) { closeList(); return; }

      const bullet = line.match(/^[-*]\s+(.*)$/);
      if (bullet) {
        if (listType !== 'ul') { closeList(); html += '<ul>'; listType = 'ul'; }
        html += '<li>' + inline(bullet[1]) + '</li>';
        return;
      }

      const numbered = line.match(/^\d+[.)]\s+(.*)$/);
      if (numbered) {
        if (listType !== 'ol') { closeList(); html += '<ol>'; listType = 'ol'; }
        html += '<li>' + inline(numbered[1]) + '</li>';
        return;
      }

      closeList();
      const heading = line.match(/^#{1,4}\s+(.*)$/);
      if (heading) {
        html += '<p><strong>' + inline(heading[1]) + '</strong></p>';
        return;
      }
      html += '<p>' + inline(line) + '</p>';
    });

    closeList();
    return html || '<p></p>';
  }

  /** POST JSON to a Flask endpoint and normalise errors. */
  async function postJson(url, payload) {
    let response;
    try {
      response = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload || {})
      });
    } catch (err) {
      throw new Error('Could not reach the server. Is the Flask app still running?');
    }

    let data = {};
    try { data = await response.json(); } catch (err) { /* non-JSON error page */ }

    if (!response.ok || data.ok === false) {
      throw new Error(data.error || 'Something went wrong. Please try again.');
    }
    return data;
  }

  function setLoading(isLoading, loadingEl, emptyEl, resultEl) {
    if (loadingEl) loadingEl.classList.toggle('d-none', !isLoading);
    if (isLoading) {
      if (emptyEl) emptyEl.classList.add('d-none');
      if (resultEl) resultEl.classList.add('d-none');
    }
  }

  function showToast(message, type = 'success') {
    const box = document.createElement('div');
    box.className = 'alert alert-' + type + ' ai-result';
    box.style.cssText = 'position:fixed;right:18px;bottom:18px;z-index:1090;max-width:340px;box-shadow:0 16px 30px -18px rgba(15,23,42,.5);';
    box.innerHTML = '<i class="bi bi-info-circle me-1"></i>' + escapeHtml(message);
    document.body.appendChild(box);
    setTimeout(() => box.remove(), 3800);
  }

  function asList(value) {
    if (Array.isArray(value)) return value.filter(Boolean);
    if (typeof value === 'string' && value.trim()) return [value];
    return [];
  }

  /* ----------------------------------------------------------------------
     2. Sidebar + password visibility
     ---------------------------------------------------------------------- */
  const sidebar = $('#appSidebar');
  const backdrop = $('#sidebarBackdrop');
  const sidebarToggle = $('#sidebarToggle');

  function closeSidebar() {
    if (sidebar) sidebar.classList.remove('open');
    if (backdrop) backdrop.classList.remove('show');
  }

  if (sidebarToggle) {
    sidebarToggle.addEventListener('click', () => {
      sidebar.classList.toggle('open');
      backdrop.classList.toggle('show');
    });
  }
  if (backdrop) backdrop.addEventListener('click', closeSidebar);
  $$('.side-link').forEach((link) => link.addEventListener('click', closeSidebar));

  $$('[data-toggle-password]').forEach((button) => {
    button.addEventListener('click', () => {
      const input = document.getElementById(button.dataset.togglePassword);
      if (!input) return;
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      button.innerHTML = '<i class="bi bi-eye' + (show ? '-slash' : '') + '"></i>';
    });
  });

  /* ----------------------------------------------------------------------
     3. AI Notes generator
     ---------------------------------------------------------------------- */
  const notesForm = $('#notesForm');
  if (notesForm) {
    const loading = $('#notesLoading');
    const empty = $('#notesEmpty');
    const result = $('#notesResult');
    const body = $('#notesBody');
    let currentNote = null;

    const sections = [
      { key: 'introduction', title: 'Topic Introduction', icon: 'bi-info-circle' },
      { key: 'easy_explanation', title: 'Easy Explanation', icon: 'bi-lightbulb' },
      { key: 'important_concepts', title: 'Important Concepts', icon: 'bi-diagram-3' },
      { key: 'examples', title: 'Examples', icon: 'bi-code-square' },
      { key: 'important_points', title: 'Important Points', icon: 'bi-pin-angle' },
      { key: 'quick_revision', title: 'Quick Revision Summary', icon: 'bi-lightning-charge' }
    ];

    function renderNote(note) {
      body.innerHTML = sections.map((section, index) => {
        const value = note[section.key];
        let inner = '';
        if (Array.isArray(value)) {
          const items = asList(value).map((item) => '<li>' + escapeHtml(item) + '</li>').join('');
          inner = items ? '<ul>' + items + '</ul>' : '<p class="text-muted">Not available.</p>';
        } else {
          inner = '<p>' + escapeHtml(value || 'Not available.') + '</p>';
        }
        return (
          '<div class="col-md-6">' +
            '<div class="note-section">' +
              '<h4><span class="num">' + (index + 1) + '</span>' +
              '<i class="bi ' + section.icon + '" style="color:var(--brand-600);"></i>' +
              escapeHtml(section.title) + '</h4>' +
              inner +
            '</div>' +
          '</div>'
        );
      }).join('');
    }

    function noteAsText(note) {
      const lines = [note.subject + ' — ' + note.topic, 'Difficulty: ' + note.difficulty, ''];
      sections.forEach((section) => {
        lines.push(section.title.toUpperCase());
        const value = note[section.key];
        if (Array.isArray(value)) {
          asList(value).forEach((item) => lines.push('- ' + item));
        } else {
          lines.push(String(value || ''));
        }
        lines.push('');
      });
      lines.push('Generated with AI StudyMate');
      return lines.join('\n');
    }

    notesForm.addEventListener('submit', async (event) => {
      event.preventDefault();

      const subject = $('#noteSubject').value.trim();
      const topic = $('#noteTopic').value.trim();
      const difficulty = $('#noteDifficulty').value;

      if (!subject || !topic) {
        showToast('Please enter both a subject and a topic.', 'warning');
        return;
      }

      const button = $('#notesSubmit');
      button.disabled = true;
      setLoading(true, loading, empty, result);

      try {
        const data = await postJson('/api/notes/generate', { subject, topic, difficulty });
        currentNote = data.note;

        $('#noteMetaSubject').textContent = data.note.subject;
        $('#noteMetaTopic').textContent = data.note.topic;
        $('#noteMetaDifficulty').textContent = data.note.difficulty;
        $('#noteMetaSource').innerHTML = data.source === 'ai'
          ? '<i class="bi bi-stars"></i> AI generated'
          : '<i class="bi bi-wifi-off"></i> Demo mode';

        renderNote(data.note);
        result.classList.remove('d-none');
        result.scrollIntoView({ behavior: 'smooth', block: 'start' });

        if (data.warning) showToast(data.warning, 'warning');
      } catch (error) {
        empty.classList.remove('d-none');
        showToast(error.message, 'danger');
      } finally {
        button.disabled = false;
        setLoading(false, loading, empty, result);
      }
    });

    $('#notesReset').addEventListener('click', () => {
      notesForm.reset();
      $('#noteDifficulty').value = 'Medium';
      $('#noteSubject').focus();
    });

    $('#copyNotes').addEventListener('click', async () => {
      if (!currentNote) return;
      const text = noteAsText(currentNote);
      try {
        await navigator.clipboard.writeText(text);
        showToast('Notes copied to your clipboard.');
      } catch (error) {
        // Fallback for browsers that block the clipboard API
        const area = document.createElement('textarea');
        area.value = text;
        document.body.appendChild(area);
        area.select();
        document.execCommand('copy');
        area.remove();
        showToast('Notes copied to your clipboard.');
      }
    });

    $('#saveNotes').addEventListener('click', async () => {
      if (!currentNote) return;
      const button = $('#saveNotes');
      button.disabled = true;
      try {
        await postJson('/api/notes/save', {
          subject: currentNote.subject,
          topic: currentNote.topic,
          difficulty: currentNote.difficulty,
          content: noteAsText(currentNote)
        });
        button.innerHTML = '<i class="bi bi-check2 me-1"></i> Saved';
        showToast('Notes saved. Reload the page to see them in “Saved notes”.');
      } catch (error) {
        button.disabled = false;
        showToast(error.message, 'danger');
      }
    });

    $('#clearNotes').addEventListener('click', () => {
      currentNote = null;
      body.innerHTML = '';
      result.classList.add('d-none');
      empty.classList.remove('d-none');
      notesForm.reset();
      $('#noteDifficulty').value = 'Medium';
      $('#noteSubject').focus();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
  }

  /* ----------------------------------------------------------------------
     4. AI Quiz generator
     ---------------------------------------------------------------------- */
  const quizForm = $('#quizForm');
  if (quizForm) {
    const loading = $('#quizLoading');
    const empty = $('#quizEmpty');
    const stage = $('#quizStage');
    const result = $('#quizResult');
    const questionsBox = $('#quizQuestions');
    const letters = ['A', 'B', 'C', 'D'];

    let quiz = null;          // { id, subject, topic, questions }
    let answers = {};         // { questionIndex: 'A' }

    function updateProgress() {
      if (!quiz) return;
      const answered = Object.keys(answers).length;
      const total = quiz.questions.length;
      $('#quizProgressText').textContent = answered + ' of ' + total + ' answered';
      $('#quizProgressBar').style.width = Math.round((answered / total) * 100) + '%';
    }

    function renderQuiz(data) {
      quiz = {
        id: data.quiz.id,
        subject: data.quiz.subject,
        topic: data.quiz.topic,
        questions: data.quiz.questions
      };
      answers = {};

      $('#quizMetaSubject').textContent = quiz.subject;
      $('#quizMetaTopic').textContent = quiz.topic;
      $('#quizMetaDifficulty').textContent = data.quiz.difficulty;
      $('#quizMetaSource').innerHTML = data.source === 'ai'
        ? '<i class="bi bi-stars"></i> AI generated'
        : '<i class="bi bi-wifi-off"></i> Demo mode';

      questionsBox.innerHTML = quiz.questions.map((question, qIndex) => {
        const options = question.options.map((option) => (
          '<label class="option" data-q="' + qIndex + '" data-key="' + option.key + '">' +
            '<input type="radio" name="q' + qIndex + '" value="' + option.key + '">' +
            '<span><span class="key">' + option.key + '.</span> ' + escapeHtml(option.text) + '</span>' +
          '</label>'
        )).join('');

        return (
          '<div class="quiz-q">' +
            '<div class="q-head">' +
              '<span class="q-num">' + (qIndex + 1) + '</span>' +
              '<div class="q-text">' + escapeHtml(question.question) + '</div>' +
            '</div>' +
            options +
          '</div>'
        );
      }).join('');

      updateProgress();
      stage.classList.remove('d-none');
      result.classList.add('d-none');
      stage.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    // Remember the selected option and highlight it.
    questionsBox.addEventListener('change', (event) => {
      const input = event.target;
      if (input.type !== 'radio') return;
      const wrapper = input.closest('.option');
      const qIndex = wrapper.dataset.q;
      answers[qIndex] = input.value;

      $$('.option[data-q="' + qIndex + '"]', questionsBox).forEach((el) => el.classList.remove('selected'));
      wrapper.classList.add('selected');
      updateProgress();
    });

    quizForm.addEventListener('submit', async (event) => {
      event.preventDefault();

      const subject = $('#quizSubject').value.trim();
      const topic = $('#quizTopic').value.trim();
      if (!subject || !topic) {
        showToast('Please enter both a subject and a topic.', 'warning');
        return;
      }

      const button = $('#quizGenerate');
      button.disabled = true;
      setLoading(true, loading, empty, stage);
      result.classList.add('d-none');

      try {
        const data = await postJson('/api/quiz/generate', {
          subject,
          topic,
          num_questions: Number($('#quizCount').value),
          difficulty: $('#quizDifficulty').value
        });
        renderQuiz(data);
        if (data.warning) showToast(data.warning, 'warning');
      } catch (error) {
        empty.classList.remove('d-none');
        showToast(error.message, 'danger');
      } finally {
        button.disabled = false;
        setLoading(false, loading, empty, stage);
      }
    });

    $('#quizCancel').addEventListener('click', () => {
      if (!confirm('Cancel this quiz? Your answers will be lost.')) return;
      quiz = null;
      answers = {};
      questionsBox.innerHTML = '';
      stage.classList.add('d-none');
      empty.classList.remove('d-none');
    });

    $('#quizSubmit').addEventListener('click', async () => {
      if (!quiz) return;
      const unanswered = quiz.questions.length - Object.keys(answers).length;
      if (unanswered > 0 && !confirm(unanswered + ' question(s) are unanswered and will be marked wrong. Submit anyway?')) {
        return;
      }

      const button = $('#quizSubmit');
      button.disabled = true;
      button.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Checking…';

      try {
        const data = await postJson('/api/quiz/submit', { quiz_id: quiz.id, answers });
        renderResult(data.result, quiz);
        stage.classList.add('d-none');
      } catch (error) {
        showToast(error.message, 'danger');
      } finally {
        button.disabled = false;
        button.innerHTML = '<i class="bi bi-check2-square me-1"></i> Submit Quiz';
      }
    });

    function renderResult(res, currentQuiz) {
      const review = res.review.map((item, index) => {
        const options = item.options.map((option) => {
          let cls = 'option review';
          if (option.key === item.correct_answer) cls += ' correct';
          else if (option.key === item.chosen) cls += ' wrong';

          return (
            '<div class="' + cls + '">' +
              '<span class="key">' + option.key + '.</span>' +
              '<span>' + escapeHtml(option.text) + '</span>' +
              (option.key === item.correct_answer ? '<i class="bi bi-check-circle-fill ms-auto" style="color:#16a34a;"></i>' : '') +
            '</div>'
          );
        }).join('');

        return (
          '<div class="quiz-q">' +
            '<div class="q-head">' +
              '<span class="q-num">' + (index + 1) + '</span>' +
              '<div class="q-text">' + escapeHtml(item.question) + '</div>' +
            '</div>' +
            options +
            '<div class="mt-2 d-flex flex-wrap gap-2">' +
              '<span class="pill ' + (item.is_correct ? 'green' : 'rose') + '">' +
                '<i class="bi ' + (item.is_correct ? 'bi-check2' : 'bi-x') + '"></i>' +
                (item.is_correct ? 'Correct' : 'Your answer: ' + (item.chosen || 'Not answered')) +
              '</span>' +
              '<span class="pill outline">Answer: ' + item.correct_answer + '</span>' +
            '</div>' +
            '<div class="explain"><b>Why:</b> ' + escapeHtml(item.explanation || 'No explanation provided.') + '</div>' +
          '</div>'
        );
      }).join('');

      const scoreColor = res.percentage >= 60 ? 'green' : 'amber';

      result.innerHTML =
        '<div class="result-toolbar">' +
          '<div>' +
            '<div class="meta mb-1"><span class="pill indigo">' + escapeHtml(currentQuiz.subject) + '</span>' +
            '<span class="pill outline">' + escapeHtml(currentQuiz.topic) + '</span></div>' +
            '<h3>Quiz result</h3>' +
            '<div class="sub">Saved to your progress history.</div>' +
          '</div>' +
          '<div class="d-flex gap-2">' +
            '<button class="btn btn-soft btn-sm" id="quizAgain"><i class="bi bi-arrow-repeat me-1"></i> New quiz</button>' +
            '<a class="btn btn-outline-secondary btn-sm" href="/progress"><i class="bi bi-graph-up me-1"></i> Progress</a>' +
          '</div>' +
        '</div>' +
        '<div class="row g-3 mb-3">' +
          '<div class="col-md-4"><div class="score-hero">' +
            '<div class="big">' + Math.round(res.percentage) + '%</div>' +
            '<small>Final score</small>' +
            '<div class="progress mt-3" style="background:rgba(255,255,255,.25);"><div class="progress-bar" style="width:' + res.percentage + '%;background:#fff;"></div></div>' +
          '</div></div>' +
          '<div class="col-md-8"><div class="row g-3 h-100">' +
            '<div class="col-6"><div class="result-tile h-100"><div class="n">' + res.total + '</div><div class="l">Total questions</div></div></div>' +
            '<div class="col-6"><div class="result-tile h-100"><div class="n" style="color:#16a34a;">' + res.correct + '</div><div class="l">Correct answers</div></div></div>' +
            '<div class="col-6"><div class="result-tile h-100"><div class="n" style="color:#be123c;">' + res.wrong + '</div><div class="l">Wrong answers</div></div></div>' +
            '<div class="col-6"><div class="result-tile h-100"><div class="n" style="color:var(--brand-700);">' + Math.round(res.percentage) + '%</div><div class="l">Percentage</div></div></div>' +
          '</div></div>' +
        '</div>' +
        '<div class="section-title"><i class="bi bi-list-check"></i> Review your answers</div>' +
        review;

      result.classList.remove('d-none');
      result.scrollIntoView({ behavior: 'smooth', block: 'start' });
      showToast('Quiz submitted — ' + Math.round(res.percentage) + '% score.');

      const again = $('#quizAgain');
      if (again) again.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
    }
  }

  /* ----------------------------------------------------------------------
     5. Ask AI chat
     ---------------------------------------------------------------------- */
  const chatWindow = $('#chatWindow');
  if (chatWindow) {
    const userId = chatWindow.dataset.user || 'guest';
    const storageKey = 'studymate_chat_' + userId;
    const input = $('#chatInput');
    const sendButton = $('#chatSend');
    const GREETING = "Hi! I'm your AI study assistant. Ask me any academic doubt — a definition, a numerical problem, or a topic you find confusing. I'll explain it simply and step by step.";

    let messages = [];

    try {
      messages = JSON.parse(localStorage.getItem(storageKey) || '[]');
    } catch (error) {
      messages = [];
    }

    function save() {
      try { localStorage.setItem(storageKey, JSON.stringify(messages)); } catch (error) { /* storage full/blocked */ }
    }

    function bubble(role, html) {
      const wrapper = document.createElement('div');
      wrapper.className = 'msg ' + role;
      wrapper.innerHTML =
        '<div class="msg-avatar"><i class="bi ' + (role === 'ai' ? 'bi-stars' : 'bi-person') + '"></i></div>' +
        '<div class="bubble">' + html + '</div>';
      chatWindow.appendChild(wrapper);
      chatWindow.scrollTop = chatWindow.scrollHeight;
      return wrapper;
    }

    function renderAll() {
      chatWindow.innerHTML = '';
      if (!messages.length) {
        bubble('ai', '<p>' + escapeHtml(GREETING) + '</p>');
        return;
      }
      messages.forEach((message) => {
        bubble(message.role, message.role === 'ai' ? formatAiText(message.text) : '<p>' + escapeHtml(message.text) + '</p>');
      });
    }

    function typingBubble() {
      const wrapper = bubble('ai', '<div class="typing"><span></span><span></span><span></span></div>');
      return wrapper;
    }

    async function ask(question) {
      const text = String(question || '').trim();
      if (!text) {
        showToast('Type a question first.', 'warning');
        return;
      }

      messages.push({ role: 'user', text });
      save();
      bubble('user', '<p>' + escapeHtml(text) + '</p>');
      input.value = '';
      input.style.height = 'auto';

      const typing = typingBubble();
      sendButton.disabled = true;

      try {
        const data = await postJson('/api/ask', { question: text });
        typing.remove();
        messages.push({ role: 'ai', text: data.answer });
        save();
        bubble('ai', formatAiText(data.answer));
      } catch (error) {
        typing.remove();
        const message = error.message;
        messages.push({ role: 'ai', text: message });
        save();
        bubble('ai', '<p>' + escapeHtml(message) + '</p>');
        showToast('The AI could not answer that. Please try again.', 'danger');
      } finally {
        sendButton.disabled = false;
        input.focus();
      }
    }

    renderAll();

    sendButton.addEventListener('click', () => ask(input.value));
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        ask(input.value);
      }
    });
    input.addEventListener('input', () => {
      input.style.height = 'auto';
      input.style.height = Math.min(input.scrollHeight, 130) + 'px';
    });

    $$('.suggest-chip').forEach((chip) => {
      chip.addEventListener('click', () => ask(chip.textContent));
    });

    $('#chatClear').addEventListener('click', () => {
      if (!confirm('Clear this chat? The conversation will be removed from this browser.')) return;
      messages = [];
      save();
      renderAll();
      input.focus();
    });
  }

  /* ----------------------------------------------------------------------
     6. Exam mode
     ---------------------------------------------------------------------- */
  const examForm = $('#examForm');
  if (examForm) {
    const loading = $('#examLoading');
    const empty = $('#examEmpty');
    const result = $('#examResult');

    function priorityPill(priority) {
      const value = String(priority || '').toLowerCase();
      if (value.indexOf('high') === 0) return '<span class="pill rose">High priority</span>';
      if (value.indexOf('low') === 0) return '<span class="pill sky">Low priority</span>';
      return '<span class="pill amber">Medium priority</span>';
    }

    function renderPlan(plan, request) {
      const summary = plan.exam_summary || {};
      const daysLeft = Number(summary.days_left);
      const daysText = Number.isFinite(daysLeft) ? daysLeft + (daysLeft === 1 ? ' day' : ' days') + ' left' : 'Plan ready';

      const importantTopics = asList(plan.important_topics)
        .map((topic) => '<span class="pill indigo"><i class="bi bi-bookmark-star"></i>' + escapeHtml(topic) + '</span>')
        .join(' ');

      const priorities = asList(plan.priority_topics).map((item, index) => {
        const isObject = item && typeof item === 'object';
        const topic = isObject ? item.topic : item;
        const priority = isObject ? item.priority : 'Medium';
        const reason = isObject ? item.reason : '';
        return (
          '<div class="priority-item">' +
            '<span class="p-rank" style="background:#eef2ff;color:#4338ca;">' + (index + 1) + '</span>' +
            '<div class="flex-grow-1">' +
              '<div class="d-flex flex-wrap align-items-center gap-2 mb-1">' +
                '<h6 class="mb-0">' + escapeHtml(topic || '') + '</h6>' + priorityPill(priority) +
              '</div>' +
              (reason ? '<p>' + escapeHtml(reason) + '</p>' : '') +
            '</div>' +
          '</div>'
        );
      }).join('');

      const schedule = asList(plan.revision_schedule).map((item) => {
        if (!item || typeof item !== 'object') return '';
        const focus = item.focus || item.topic || '';
        const tasks = asList(item.tasks);
        return (
          '<tr>' +
            '<td style="white-space:nowrap;"><b>' + escapeHtml(item.day || 'Day') + '</b>' +
              (item.date ? '<div class="task-sub">' + escapeHtml(item.date) + '</div>' : '') + '</td>' +
            '<td><div class="task-title">' + escapeHtml(focus) + '</div>' +
              (tasks.length ? '<div class="task-sub">' + tasks.map(escapeHtml).join(' · ') + '</div>' : '') + '</td>' +
            '<td class="text-nowrap"><span class="pill outline">' + escapeHtml(item.hours || '—') + ' h</span></td>' +
          '</tr>'
        );
      }).join('');

      const revisionPoints = asList(plan.quick_revision_points)
        .map((point) => '<li><i class="bi bi-lightning-charge-fill"></i><span>' + escapeHtml(point) + '</span></li>')
        .join('');

      const practice = asList(plan.practice_questions).map((item, index) => {
        const isObject = item && typeof item === 'object';
        const question = isObject ? item.question : item;
        const answer = isObject ? item.answer : '';
        return (
          '<div class="quiz-q">' +
            '<div class="q-head"><span class="q-num">' + (index + 1) + '</span>' +
            '<div class="q-text">' + escapeHtml(question || '') + '</div></div>' +
            (answer
              ? '<details class="mt-2"><summary style="font-size:12px;color:var(--brand-700);cursor:pointer;">Show answer</summary>' +
                '<div class="explain">' + escapeHtml(answer) + '</div></details>'
              : '') +
          '</div>'
        );
      }).join('');

      result.innerHTML =
        '<div class="hero-card mb-3">' +
          '<div>' +
            '<span class="hero-eyebrow">Exam preparation plan</span>' +
            '<h2>' + escapeHtml(request.subject) + '</h2>' +
            '<p>' + escapeHtml(summary.exam_date || request.exam_date) + ' · ' +
              escapeHtml(request.hours_per_day) + ' hours/day · ' + escapeHtml(request.preparation_level) + ' level</p>' +
            '<div class="hero-actions">' +
              '<a class="btn btn-white" href="/planner"><i class="bi bi-calendar2-plus me-1"></i> Add to planner</a>' +
              '<button class="btn btn-ghost" onclick="window.scrollTo({top:0,behavior:\'smooth\'})">New plan</button>' +
            '</div>' +
          '</div>' +
          '<div class="hero-progress" style="min-width:220px;">' +
            '<small>Exam countdown</small>' +
            '<div class="value">' + escapeHtml(daysText) + '</div>' +
            '<small>' + escapeHtml(asList(request.topics).length ? asList(request.topics).length + ' topics to cover' : '') + '</small>' +
          '</div>' +
        '</div>' +
        '<div class="row g-3 mb-3">' +
          '<div class="col-md-4"><div class="plan-summary"><div class="k">Exam date</div><div class="v">' + escapeHtml(summary.exam_date || request.exam_date) + '</div></div></div>' +
          '<div class="col-md-4"><div class="plan-summary"><div class="k">Daily study time</div><div class="v">' + escapeHtml(request.hours_per_day) + ' hours</div></div></div>' +
          '<div class="col-md-4"><div class="plan-summary"><div class="k">Preparation level</div><div class="v">' + escapeHtml(request.preparation_level) + '</div></div></div>' +
        '</div>' +
        (plan.overview ? '<section class="panel mb-3"><h3 class="section-title"><i class="bi bi-clipboard-check"></i> Strategy</h3><p style="font-size:13.5px;line-height:1.75;color:#475569;margin:0;white-space:pre-line;">' + escapeHtml(plan.overview) + '</p></section>' : '') +
        '<div class="row g-3">' +
          '<div class="col-lg-6">' +
            '<section class="panel h-100 mb-3">' +
              '<h3 class="section-title"><i class="bi bi-bookmarks"></i> Important topics</h3>' +
              '<div class="d-flex flex-wrap gap-2">' + (importantTopics || '<span class="text-muted" style="font-size:13px;">Not available.</span>') + '</div>' +
            '</section>' +
            '<section class="panel">' +
              '<h3 class="section-title"><i class="bi bi-sort-down"></i> Priority topics</h3>' +
              (priorities || '<span class="text-muted" style="font-size:13px;">Not available.</span>') +
            '</section>' +
          '</div>' +
          '<div class="col-lg-6">' +
            '<section class="panel mb-3">' +
              '<h3 class="section-title"><i class="bi bi-calendar3"></i> Revision schedule</h3>' +
              (schedule
                ? '<div class="table-responsive"><table class="table table-soft"><thead><tr><th>Day</th><th>Focus</th><th>Time</th></tr></thead><tbody>' + schedule + '</tbody></table></div>'
                : '<span class="text-muted" style="font-size:13px;">Not available.</span>') +
            '</section>' +
            '<section class="panel">' +
              '<h3 class="section-title"><i class="bi bi-lightning-charge"></i> Quick revision points</h3>' +
              (revisionPoints ? '<ul class="list-clean">' + revisionPoints + '</ul>' : '<span class="text-muted" style="font-size:13px;">Not available.</span>') +
            '</section>' +
          '</div>' +
        '</div>' +
        '<section class="panel mt-3">' +
          '<h3 class="section-title"><i class="bi bi-pencil-square"></i> Practice questions</h3>' +
          (practice || '<span class="text-muted" style="font-size:13px;">Not available.</span>') +
        '</section>';

      result.classList.remove('d-none');
      result.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    examForm.addEventListener('submit', async (event) => {
      event.preventDefault();

      const subject = $('#examSubject').value.trim();
      const topics = $('#examTopics').value.trim();
      const examDate = $('#examDate').value;
      const hours = $('#examHours').value;
      const level = $('#examLevel').value;

      if (!subject || !topics || !examDate) {
        showToast('Subject, topics and exam date are required.', 'warning');
        return;
      }
      if (new Date(examDate + 'T23:59:59') < new Date()) {
        showToast('The exam date cannot be in the past.', 'warning');
        return;
      }

      const button = $('#examGenerate');
      button.disabled = true;
      setLoading(true, loading, empty, result);

      const request = {
        subject,
        topics,
        exam_date: examDate,
        hours_per_day: hours,
        preparation_level: level
      };

      try {
        const data = await postJson('/api/exam-plan', request);
        const payload = Object.assign({}, request, { topics: topics.split(',') });
        renderPlan(data.plan, payload);
        if (data.warning) showToast(data.warning, 'warning');
      } catch (error) {
        empty.classList.remove('d-none');
        showToast(error.message, 'danger');
      } finally {
        button.disabled = false;
        setLoading(false, loading, empty, result);
      }
    });
  }

  /* ----------------------------------------------------------------------
     7. Study planner modal + confirmations
     ---------------------------------------------------------------------- */
  const editModalEl = $('#editTaskModal');
  if (editModalEl) {
    const modal = bootstrap.Modal.getOrCreateInstance(editModalEl);
    const form = $('#editTaskForm');

    $$('.js-edit-task').forEach((button) => {
      button.addEventListener('click', () => {
        form.action = '/planner/' + button.dataset.id + '/edit';
        $('#editSubject').value = button.dataset.subject;
        $('#editTopic').value = button.dataset.topic;
        $('#editDate').value = button.dataset.date;
        $('#editDuration').value = button.dataset.duration;
        $('#editPriority').value = button.dataset.priority;
        modal.show();
      });
    });
  }

  $$('.js-confirm').forEach((form) => {
    form.addEventListener('submit', (event) => {
      if (!confirm(form.dataset.confirm || 'Are you sure?')) event.preventDefault();
    });
  });

  /* ----------------------------------------------------------------------
     8. Progress charts
     ---------------------------------------------------------------------- */
  const progressData = $('#progressData');
  if (progressData && typeof Chart !== 'undefined') {
    let data;
    try { data = JSON.parse(progressData.textContent); } catch (error) { data = null; }

    if (data) {
      const scoreCanvas = $('#scoreChart');
      if (scoreCanvas && data.scores && data.scores.length) {
        new Chart(scoreCanvas, {
          type: 'bar',
          data: {
            labels: data.labels || data.scores.map((_, i) => 'Attempt ' + (i + 1)),
            datasets: [{
              label: 'Score %',
              data: data.scores,
              backgroundColor: 'rgba(99, 102, 241, .75)',
              hoverBackgroundColor: '#4f46e5',
              borderRadius: 8,
              maxBarThickness: 38
            }]
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
              y: { beginAtZero: true, max: 100, ticks: { callback: (v) => v + '%', font: { size: 10 } }, grid: { color: '#f1f3fa' } },
              x: { grid: { display: false }, ticks: { font: { size: 10 } } }
            }
          }
        });
      }

      const taskCanvas = $('#taskChart');
      if (taskCanvas && data.tasks) {
        new Chart(taskCanvas, {
          type: 'doughnut',
          data: {
            labels: ['Completed', 'Pending'],
            datasets: [{
              data: [data.tasks.done, data.tasks.pending],
              backgroundColor: ['#6366f1', '#e2e8f0'],
              borderWidth: 0,
              hoverOffset: 4
            }]
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '68%',
            plugins: { legend: { display: false } }
          }
        });
      }
    }
  }
})();
