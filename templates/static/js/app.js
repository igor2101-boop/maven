/* MAVEN v0.2 — Tech Dashboard Frontend */

const API = '/api';
let token = localStorage.getItem('maven_token');
let currentUser = localStorage.getItem('maven_user');

/* --- Auth --- */
function authHeaders() {
    return { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' };
}

async function apiFetch(path, opts = {}) {
    opts.headers = { ...authHeaders(), ...opts.headers };
    const res = await fetch(`${API}${path}`, opts);
    if (res.status === 401) { logout(); return null; }
    if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'API error');
    }
    return res.json();
}

function logout() {
    localStorage.removeItem('maven_token');
    localStorage.removeItem('maven_user');
    window.location.href = '/login';
}

/* --- Login --- */
const loginForm = document.getElementById('loginForm');
if (loginForm) {
    loginForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const errEl = document.getElementById('loginError');
        errEl.style.display = 'none';
        try {
            const res = await fetch(`${API}/auth/login`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    username: document.getElementById('username').value,
                    password: document.getElementById('password').value,
                }),
            });
            if (!res.ok) throw new Error((await res.json()).detail || 'Login failed');
            const data = await res.json();
            localStorage.setItem('maven_token', data.access_token);
            localStorage.setItem('maven_user', data.username);
            window.location.href = '/';
        } catch (err) {
            errEl.textContent = err.message;
            errEl.style.display = 'block';
        }
    });
}

/* --- Dashboard Init --- */
if (document.getElementById('ticketList')) {
    if (!token) { window.location.href = '/login'; }
    else { initDashboard(); }
}

async function initDashboard() {
    document.getElementById('userName').textContent = currentUser;
    document.getElementById('logoutBtn').addEventListener('click', logout);

    // Navigation
    document.querySelectorAll('.nav-item').forEach(item => {
        item.addEventListener('click', (e) => {
            e.preventDefault();
            switchView(item.dataset.view);
        });
    });

    // HR form tabs
    document.querySelectorAll('.form-tab').forEach(tab => {
        tab.addEventListener('click', () => {
            document.querySelectorAll('.form-tab').forEach(t => t.classList.remove('active'));
            tab.classList.add('active');
            document.querySelectorAll('.hr-form').forEach(f => f.style.display = 'none');
            const formName = tab.dataset.form;
            document.getElementById(formName === 'newhire' ? 'newHireForm' : 'termForm').style.display = 'block';
        });
    });

    document.getElementById('refreshBtn').addEventListener('click', loadTickets);
    document.getElementById('filterStatus').addEventListener('change', loadTickets);
    document.getElementById('newTicketForm').addEventListener('submit', createTicket);
    document.getElementById('newHireForm').addEventListener('submit', submitNewHire);
    document.getElementById('termForm').addEventListener('submit', submitTermination);
    document.getElementById('kbSearch').addEventListener('input', debounce(searchKB, 300));

    loadTickets();
    loadStats();

    // Auto-refresh every 30s
    setInterval(() => { loadTickets(); loadStats(); }, 30000);
}

function switchView(view) {
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
    document.querySelector(`[data-view="${view}"]`).classList.add('active');
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
    document.getElementById(`view-${view}`).classList.add('active');
    if (view === 'queue') loadTickets();
    if (view === 'approvals') loadApprovals();
    if (view === 'stats') loadStats();
    if (view === 'kb') loadKB();
    if (view === 'rules') loadRules();
}

/* --- Tickets --- */
async function loadTickets() {
    const status = document.getElementById('filterStatus')?.value || '';
    const params = status ? `?status=${status}` : '';
    try {
        const tickets = await apiFetch(`/tickets/${params}`);
        if (!tickets) return;
        const tbody = document.getElementById('ticketList');
        tbody.innerHTML = tickets.map(t => `
            <tr onclick="viewTicket(${t.id})">
                <td>#${t.id}</td>
                <td>${esc(t.title).substring(0, 60)}${t.title.length > 60 ? '...' : ''}</td>
                <td>${t.category || '-'}</td>
                <td><span class="badge status-${t.status}">${t.status}</span></td>
                <td><span class="risk-${t.risk_level}">${t.risk_level || '-'}</span></td>
                <td>${t.source || '-'}</td>
                <td>${fmtDate(t.created_at)}</td>
            </tr>
        `).join('');
        document.getElementById('queueCount').textContent = tickets.length;
    } catch (err) { console.error('loadTickets:', err); }
}

async function viewTicket(id) {
    try {
        const [ticket, actions, planData] = await Promise.all([
            apiFetch(`/tickets/${id}`),
            apiFetch(`/tickets/${id}/actions`),
            apiFetch(`/execute/${id}/plan`).catch(() => null),
        ]);
        if (!ticket) return;

        let planHtml = '';
        if (planData) {
            planHtml = `
                <div style="margin-bottom:16px">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                        <strong>Resolution Plan</strong>
                        <div style="display:flex;gap:8px;align-items:center">
                            <span class="badge status-${planData.status}">${planData.status}</span>
                            <span class="badge badge-${planData.approval_tier === 'none' ? 'success' : planData.approval_tier === 'tech' ? 'warning' : 'danger'}">${planData.approval_tier} approval</span>
                        </div>
                    </div>
                    ${planData.reasoning ? `<p style="color:var(--text-muted);font-size:12px;margin-bottom:8px">${esc(planData.reasoning)}</p>` : ''}
                    <div class="plan-steps">
                        ${planData.steps.map(s => `
                            <div class="plan-step">
                                <span class="step-num">${s.step}</span>
                                <div class="step-body">
                                    <div class="step-action">${esc(s.description)}</div>
                                    <div class="step-meta">
                                        <span class="badge">${s.connector}</span>
                                        ${s.rollback ? `<span style="color:var(--text-muted);font-size:11px">rollback: ${s.rollback}</span>` : ''}
                                    </div>
                                </div>
                            </div>
                        `).join('')}
                    </div>
                    ${['planned', 'classified', 'paused'].includes(ticket.status) ? `
                        <div style="margin-top:12px;display:flex;gap:8px">
                            <button class="btn btn-primary btn-sm" onclick="executePlan(${id})">Execute Plan (Dry Run)</button>
                        </div>
                    ` : ''}
                </div>
            `;
        }

        document.getElementById('modalTitle').textContent = `#${ticket.id} — ${ticket.title}`;
        document.getElementById('modalBody').innerHTML = `
            <div class="ticket-detail-grid">
                <div><strong>Status:</strong> <span class="badge status-${ticket.status}">${ticket.status}</span></div>
                <div><strong>Category:</strong> ${ticket.category || '-'} / ${ticket.subcategory || '-'}</div>
                <div><strong>Risk:</strong> <span class="risk-${ticket.risk_level}">${ticket.risk_level}</span></div>
                <div><strong>Method:</strong> ${ticket.classification_method || '-'}</div>
                <div><strong>User:</strong> ${esc(ticket.request_user || '-')}</div>
                <div><strong>Email:</strong> ${esc(ticket.request_email || '-')}</div>
                <div><strong>Domain:</strong> ${ticket.domain || '-'}</div>
                <div><strong>Department:</strong> ${esc(ticket.department || '-')}</div>
                <div><strong>Created:</strong> ${fmtDate(ticket.created_at)}</div>
                <div><strong>Assigned:</strong> ${ticket.assigned_to || '-'}</div>
            </div>
            <div style="margin:16px 0">
                <strong>Description:</strong>
                <p style="color:var(--text-secondary);margin-top:4px;white-space:pre-wrap">${esc(ticket.description || 'No description')}</p>
            </div>
            ${planHtml}
            <div>
                <strong>Action Log (${actions.length})</strong>
                ${actions.length ? actions.map(a => `
                    <div class="card" style="margin-top:8px">
                        <div class="card-header">
                            <span class="card-title">${a.action_type} — ${a.actor}</span>
                            <span class="badge ${a.dry_run ? 'badge-info' : a.status === 'executed' ? 'badge-success' : a.status === 'failed' ? 'badge-danger' : 'badge-warning'}">${a.dry_run ? 'DRY RUN' : a.status}</span>
                        </div>
                        <div class="card-body">${esc(a.description)}</div>
                        ${a.result ? `<div style="margin-top:4px;font-family:var(--font-mono);font-size:12px;color:var(--text-muted)">${esc(a.result)}</div>` : ''}
                    </div>
                `).join('') : '<p style="color:var(--text-muted);margin-top:8px">No actions yet</p>'}
            </div>
            ${ticket.status === 'resolved' && ticket.resolution ? `
                <div style="margin-top:16px;padding:12px;background:rgba(34,197,94,0.08);border-radius:var(--radius);border:1px solid rgba(34,197,94,0.2)">
                    <strong style="color:var(--success)">Resolution:</strong>
                    <p style="margin-top:4px">${esc(ticket.resolution)}</p>
                </div>
            ` : ''}
        `;
        document.getElementById('ticketModal').style.display = 'flex';
    } catch (err) { console.error('viewTicket:', err); }
}

async function executePlan(ticketId) {
    if (!confirm('Execute plan in DRY RUN mode? No real changes will be made.')) return;
    try {
        const result = await apiFetch(`/execute/${ticketId}`, {
            method: 'POST',
            body: JSON.stringify({ actor: currentUser }),
        });
        alert(`Execution ${result.status}: ${result.steps_executed} steps executed${result.error ? '\n' + result.error : ''}`);
        viewTicket(ticketId);
        loadTickets();
    } catch (err) { alert('Execution error: ' + err.message); }
}

function closeModal() { document.getElementById('ticketModal').style.display = 'none'; }

async function createTicket(e) {
    e.preventDefault();
    try {
        await apiFetch('/tickets/', {
            method: 'POST',
            body: JSON.stringify({
                title: document.getElementById('ticketTitle').value,
                description: document.getElementById('ticketDesc').value,
                request_user: document.getElementById('ticketUser').value,
                request_email: document.getElementById('ticketEmail').value,
                department: document.getElementById('ticketDept').value,
                domain: document.getElementById('ticketDomain').value,
                source: 'portal',
            }),
        });
        document.getElementById('newTicketForm').reset();
        switchView('queue');
    } catch (err) { alert('Error: ' + err.message); }
}

/* --- HR Portal --- */
async function submitNewHire(e) {
    e.preventDefault();
    const apps = [...document.querySelectorAll('#newHireForm .checkbox-group input:checked')].map(c => c.value);
    const first = document.getElementById('nhFirst').value;
    const last = document.getElementById('nhLast').value;
    const date = document.getElementById('nhDate').value;
    try {
        await apiFetch('/tickets/', {
            method: 'POST',
            body: JSON.stringify({
                title: `${date} ${first} ${last} - New Hire Form`,
                description: `New Hire Request\nName: ${first} ${last}\nStart Date: ${date}\nDepartment: ${document.getElementById('nhDept').value}\nTitle: ${document.getElementById('nhTitle').value}\nManager: ${document.getElementById('nhManager').value}\nApplications: ${apps.join(', ')}\nNotes: ${document.getElementById('nhNotes').value}`,
                request_user: currentUser,
                request_email: '',
                department: 'HR',
                domain: 'MDLAB',
                source: 'hr_portal',
            }),
        });
        document.getElementById('newHireForm').reset();
        alert('New hire request submitted!');
        switchView('queue');
    } catch (err) { alert('Error: ' + err.message); }
}

async function submitTermination(e) {
    e.preventDefault();
    const name = document.getElementById('termName').value;
    const date = document.getElementById('termDate').value;
    try {
        await apiFetch('/tickets/', {
            method: 'POST',
            body: JSON.stringify({
                title: `${date} ${name}- Term Form`,
                description: `Termination Request\nEmployee: ${name}\nLast Day: ${date}\nDepartment: ${document.getElementById('termDept').value}\nManager: ${document.getElementById('termManager').value}\nForward Email To: ${document.getElementById('termForward').value}\nNotes: ${document.getElementById('termNotes').value}`,
                request_user: currentUser,
                request_email: '',
                department: 'HR',
                domain: 'MDLAB',
                source: 'hr_portal',
            }),
        });
        document.getElementById('termForm').reset();
        alert('Termination request submitted!');
        switchView('queue');
    } catch (err) { alert('Error: ' + err.message); }
}

/* --- Approvals --- */
async function loadApprovals() {
    try {
        const approvals = await apiFetch('/approvals/');
        if (!approvals) return;
        const el = document.getElementById('approvalList');
        el.innerHTML = approvals.length ? approvals.map(a => `
            <div class="card">
                <div class="card-header">
                    <span class="card-title">Ticket #${a.ticket_id}</span>
                    <span class="badge badge-warning">${a.tier} approval</span>
                </div>
                <div class="card-body">${esc(a.description || 'No description')}</div>
                <div class="card-actions">
                    <button class="btn btn-success btn-sm" onclick="respondApproval(${a.id}, 'approved')">Approve</button>
                    <button class="btn btn-danger btn-sm" onclick="respondApproval(${a.id}, 'denied')">Deny</button>
                </div>
            </div>
        `).join('') : '<p style="color:var(--text-muted)">No pending approvals</p>';
        document.getElementById('approvalCount').textContent = approvals.length;
    } catch (err) { console.error('loadApprovals:', err); }
}

async function respondApproval(id, response) {
    if (!confirm(`Are you sure you want to ${response} this action?`)) return;
    try {
        await apiFetch(`/approvals/${id}/respond`, {
            method: 'POST',
            body: JSON.stringify({ response }),
        });
        loadApprovals();
    } catch (err) { alert('Error: ' + err.message); }
}

/* --- Stats --- */
async function loadStats() {
    try {
        const stats = await apiFetch('/tickets/stats');
        if (!stats) return;
        document.getElementById('statTotal').textContent = stats.total || 0;
        document.getElementById('statResolved').textContent = stats.by_status?.resolved || 0;
        document.getElementById('statPending').textContent =
            (stats.by_status?.new || 0) + (stats.by_status?.classified || 0) + (stats.by_status?.planned || 0);
        document.getElementById('statApprovals').textContent = stats.pending_approvals || 0;

        const cats = Object.entries(stats.by_category || {}).sort((a, b) => b[1] - a[1]);
        document.getElementById('categoryBreakdown').innerHTML = cats.length ? `
            <h3 style="margin-bottom:12px">Categories</h3>
            ${cats.map(([cat, count]) => `
                <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px">
                    <span style="width:180px;color:var(--text-secondary)">${cat}</span>
                    <div style="flex:1;height:20px;background:var(--bg-input);border-radius:3px;overflow:hidden">
                        <div style="height:100%;width:${Math.max(2, count/stats.total*100).toFixed(1)}%;background:var(--accent);border-radius:3px"></div>
                    </div>
                    <span style="width:40px;text-align:right">${count}</span>
                </div>
            `).join('')}
        ` : '';
    } catch (err) { console.error('loadStats:', err); }
}

/* --- KB --- */
async function loadKB() {
    try { renderKB(await apiFetch('/kb/')); } catch (err) { console.error('loadKB:', err); }
}

async function searchKB() {
    const q = document.getElementById('kbSearch').value.trim();
    if (q.length < 2) { loadKB(); return; }
    try { renderKB(await apiFetch(`/kb/search?q=${encodeURIComponent(q)}`)); } catch (err) { console.error(err); }
}

function renderKB(articles) {
    if (!articles) return;
    document.getElementById('kbList').innerHTML = articles.length ? articles.map(a => `
        <div class="card">
            <div class="card-header">
                <span class="card-title">${esc(a.title || 'Untitled')}</span>
                ${a.category ? `<span class="badge badge-info">${a.category}</span>` : ''}
            </div>
            <div class="card-body">${esc(a.content.substring(0, 300))}${a.content.length > 300 ? '...' : ''}</div>
        </div>
    `).join('') : '<p style="color:var(--text-muted)">No articles found</p>';
}

/* --- System Rules --- */
async function loadRules() {
    try {
        const rules = await apiFetch('/kb/rules');
        if (!rules) return;
        document.getElementById('rulesList').innerHTML = rules.length ? rules.map(r => `
            <div class="card">
                <div class="card-header">
                    <span class="card-title">${esc(r.scope || 'General')}</span>
                    <span class="badge badge-info">${r.rule_type}</span>
                </div>
                <div class="card-body">${esc(r.rule)}</div>
                ${r.reason ? `<div style="margin-top:4px;color:var(--text-muted);font-size:12px">Reason: ${esc(r.reason)}</div>` : ''}
            </div>
        `).join('') : '<p style="color:var(--text-muted)">No rules configured</p>';
    } catch (err) { console.error('loadRules:', err); }
}

/* --- Helpers --- */
function esc(s) { if (!s) return ''; const d = document.createElement('div'); d.textContent = s; return d.innerHTML; }

function fmtDate(iso) {
    if (!iso) return '-';
    const d = new Date(iso);
    return d.toLocaleDateString('en-US', { month: '2-digit', day: '2-digit', year: 'numeric' }) +
        ' ' + d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hour12: true });
}

function debounce(fn, ms) { let t; return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); }; }

document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeModal(); });
document.addEventListener('click', (e) => { if (e.target.classList.contains('modal')) closeModal(); });
