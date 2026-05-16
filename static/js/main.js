/* TrailMate — frontend chat logic */

const chatWindow = document.getElementById('chatWindow');
const userInput = document.getElementById('userInput');
const sendBtn = document.getElementById('sendBtn');
const resetBtn = document.getElementById('resetBtn');
const planOverlay = document.getElementById('planOverlay');
const planClose = document.getElementById('planClose');
const planNewTrip = document.getElementById('planNewTrip');

let isLoading = false;

// ── Auto-resize textarea ──
userInput.addEventListener('input', () => {
  userInput.style.height = 'auto';
  userInput.style.height = Math.min(userInput.scrollHeight, 140) + 'px';
});

// ── Send on Enter (Shift+Enter for newline) ──
userInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});

sendBtn.addEventListener('click', sendMessage);
resetBtn.addEventListener('click', resetChat);
planClose.addEventListener('click', () => { planOverlay.hidden = true; });
planNewTrip.addEventListener('click', () => { planOverlay.hidden = true; resetChat(); });

// Close modal on backdrop click
planOverlay.addEventListener('click', (e) => {
  if (e.target === planOverlay) planOverlay.hidden = true;
});

// ── Append a bot message bubble ──
function appendBot(text) {
  const wrapper = document.createElement('div');
  wrapper.className = 'bot-bubble';
  wrapper.innerHTML = `
    <div class="bubble-avatar">TM</div>
    <div class="bubble-content">${formatText(text)}</div>
  `;
  chatWindow.appendChild(wrapper);
  scrollToBottom();
}

// ── Append a user message bubble ──
function appendUser(text) {
  const wrapper = document.createElement('div');
  wrapper.className = 'user-bubble';
  wrapper.innerHTML = `
    <div class="bubble-avatar">YOU</div>
    <div class="bubble-content">${escapeHtml(text)}</div>
  `;
  chatWindow.appendChild(wrapper);
  scrollToBottom();
}

// ── Typing indicator ──
function showTyping() {
  const wrapper = document.createElement('div');
  wrapper.className = 'bot-bubble typing-bubble';
  wrapper.id = 'typingIndicator';
  wrapper.innerHTML = `
    <div class="bubble-avatar">TM</div>
    <div class="bubble-content">
      <span class="dot"></span>
      <span class="dot"></span>
      <span class="dot"></span>
    </div>
  `;
  chatWindow.appendChild(wrapper);
  scrollToBottom();
}

function hideTyping() {
  const el = document.getElementById('typingIndicator');
  if (el) el.remove();
}

// ── Format bot text (basic markdown-ish) ──
function formatText(text) {
  return text
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.*?)\*/g, '<em>$1</em>')
    .replace(/\n\n/g, '</p><p>')
    .replace(/\n/g, '<br>')
    .replace(/^/, '<p>').replace(/$/, '</p>');
}

function escapeHtml(text) {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
             .replace(/\n/g, '<br>');
}

function scrollToBottom() {
  chatWindow.scrollTop = chatWindow.scrollHeight;
}

// ── Main send function ──
async function sendMessage() {
  const text = userInput.value.trim();
  if (!text || isLoading) return;

  isLoading = true;
  sendBtn.disabled = true;
  userInput.value = '';
  userInput.style.height = 'auto';

  appendUser(text);
  showTyping();

  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text }),
    });

    const data = await res.json();
    hideTyping();

    if (!res.ok) {
      appendBot(`⚠ ${data.error || 'Something went wrong. Please try again.'}`);
      return;
    }

    if (data.reply) appendBot(data.reply);
    if (data.plan) showPlan(data.plan);

  } catch (err) {
    hideTyping();
    appendBot('⚠ Network error. Check your connection and try again.');
  } finally {
    isLoading = false;
    sendBtn.disabled = false;
    userInput.focus();
  }
}

// ── Reset conversation ──
async function resetChat() {
  try {
    await fetch('/api/reset', { method: 'POST' });
  } catch (_) {}

  chatWindow.innerHTML = `
    <div class="welcome-message">
      <div class="bot-bubble intro-bubble">
        <div class="bubble-avatar">TM</div>
        <div class="bubble-content">
          <p>Hey, welcome to <strong>TrailMate</strong>! I'm here to help you plan a safe and epic off-road trip matched to your rig and skill level.</p>
          <p>Let's start simple — <strong>what are you driving, and how long have you been wheeling?</strong> Include any mods if you have them (lift kit, lockers, skid plates, tire size, etc.).</p>
        </div>
      </div>
    </div>
  `;

  // Reset checklist
  document.querySelectorAll('.checklist li').forEach(li => li.classList.remove('collected'));
}

// ── Render the trip plan modal ──
function showPlan(plan) {
  document.getElementById('planRoute').textContent = plan.route_name || 'Your Trip Plan';

  const meta = [];
  if (plan.days) meta.push(`${plan.days} day${plan.days > 1 ? 's' : ''}`);
  if (plan.group_size) meta.push(`${plan.group_size} person${plan.group_size > 1 ? 's' : ''}`);
  document.getElementById('planMeta').textContent = meta.join(' · ');

  // Difficulty badge
  const diffEl = document.getElementById('planDifficulty');
  const diff = (plan.difficulty_rating || 'Easy').toLowerCase();
  diffEl.textContent = plan.difficulty_rating || 'Easy';
  diffEl.className = 'difficulty-badge ' + (
    diff.includes('most') ? 'double-black' :
    diff.includes('difficult') ? 'black' :
    diff.includes('moderate') ? 'blue' : 'green'
  );

  document.getElementById('planRigNotes').textContent = plan.rig_notes || '—';
  document.getElementById('planClearance').textContent =
    plan.required_clearance_inches ? `${plan.required_clearance_inches} inches minimum ground clearance` : '—';

  // Gear checklist
  const gearEl = document.getElementById('planGear');
  gearEl.innerHTML = '';
  (plan.gear_checklist || []).forEach(item => {
    const li = document.createElement('li');
    li.textContent = item;
    gearEl.appendChild(li);
  });

  // Warnings
  const warnEl = document.getElementById('planWarnings');
  warnEl.innerHTML = '';
  (plan.safety_warnings || []).forEach(w => {
    const li = document.createElement('li');
    li.textContent = w;
    warnEl.appendChild(li);
  });

  planOverlay.hidden = false;

  // Mark all checklist items as collected
  document.querySelectorAll('.checklist li').forEach(li => li.classList.add('collected'));
}
