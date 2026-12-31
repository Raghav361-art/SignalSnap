/**
 * SignalSnap Dashboard — Liquid Glass Sales Pipeline Page
 *
 * Self-contained CRM pipeline board matching the liquid glass aesthetic.
 * Stages, owners, and sample deals live at the top of this file so you can
 * easily replace `loadDeals()` with a real backend/database query later.
 */

import api from '../api.js';
import ui from '../components.js';
import utils from '../utils.js';

/* ------------------------------------------------------------------ */
/*  Configuration — backed by real SignalSnap leads via api.getLeads() */
/* ------------------------------------------------------------------ */

export const QUARTER_GOAL = 250000;

export const STAGES = [
  { id: 'lead',        label: 'Lead',        chance: 0.10 },
  { id: 'qualified',   label: 'Qualified',   chance: 0.25 },
  { id: 'proposal',    label: 'Proposal',    chance: 0.50 },
  { id: 'negotiation', label: 'Negotiation', chance: 0.75 },
  { id: 'won',         label: 'Won',         chance: 1.00 },
];

export const OWNERS = [];

function _daysSince(isoDate) {
  if (!isoDate) return 0;
  const ms = Date.now() - new Date(isoDate).getTime();
  return Math.max(0, Math.floor(ms / (1000 * 60 * 60 * 24)));
}

function _formatActivityTime(isoOrText) {
  if (!isoOrText) return '';
  const d = new Date(isoOrText);
  if (isNaN(d)) return String(isoOrText);
  return utils.timeAgo(isoOrText);
}

function _initials(str) {
  const parts = String(str || '?').trim().split(/\s+/);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return String(str || '?').slice(0, 2).toUpperCase();
}

function _mapApiDeal(d) {
  return {
    id: String(d.id),
    dbId: d.id,
    name: d.name,
    company: d.company,
    value: Number(d.value || 0),
    stage: d.stage || 'lead',
    status: d.status || 'open',
    ownerId: (d.owner_name || 'Unassigned').toLowerCase(),
    ownerName: d.owner_name || 'Unassigned',
    daysInStage: _daysSince(d.stage_entered_at || d.created_at),
    contact: d.contact || 'Primary Contact',
    nextStep: d.next_step || 'Confirm next milestone and timeline with buyer.',
    activity: (d.activity || []).map(a => ({
      text: a.text,
      time: _formatActivityTime(a.time),
    })),
  };
}

async function loadDeals() {
  if (!api.isAuthenticated()) {
    return { deals: [], lostCount: 0 };
  }

  try {
    const items = await api.getDeals();
    const list = Array.isArray(items) ? items : [];
    const lostCount = list.filter(d => d.status === 'lost').length;
    const deals = list
      .filter(d => d.status !== 'lost')
      .map(_mapApiDeal);

    return { deals, lostCount };
  } catch (err) {
    ui.toast(err.message || 'Failed to load deals', 'error');
    return { deals: [], lostCount: 0 };
  }
}

/* ------------------------------------------------------------------ */
/*  State                                                              */
/* ------------------------------------------------------------------ */

let _deals = [];
let _lostCount = 0;
let _search = '';
let _ownerFilter = 'all';
let _selectedDealId = null;
let _prevStats = { open: 0, weighted: 0, won: 0, winRate: 0 };
let _keyHandler = null;
let _dragState = null;

const _prefersReducedMotion = () =>
  typeof window !== 'undefined' &&
  window.matchMedia &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches;

const _fmtMoney = (n) =>
  '$' + Math.round(n || 0).toLocaleString('en-US');

const _ownerById = (id, deal) => {
  const found = OWNERS.find(o => o.id === id);
  if (found) return found;
  const name = (deal && deal.ownerName) || 'Unassigned';
  return {
    id: id || 'unassigned',
    name,
    initials: _initials(name),
    bg: 'rgba(100,124,166,0.14)',
    fg: '#3F557B',
  };
};

const _stageById = (id) =>
  STAGES.find(s => s.id === id) || STAGES[0];

function _dealTag(deal) {
  if (deal.stage === 'won') return null;
  if (deal.daysInStage >= 14) {
    return { cls: 'deal-tag-stalled', text: `Stalled ${deal.daysInStage}d` };
  }
  const stage = _stageById(deal.stage);
  if (stage.chance >= 0.75) {
    return { cls: 'deal-tag-hot', text: 'Hot' };
  }
  if (deal.daysInStage <= 2) {
    return { cls: 'deal-tag-new', text: 'New' };
  }
  return null;
}

function _filteredDeals() {
  const q = _search.trim().toLowerCase();
  return _deals.filter(d => {
    if (_ownerFilter !== 'all' && d.ownerId !== _ownerFilter) return false;
    if (!q) return true;
    return (
      d.name.toLowerCase().includes(q) ||
      d.company.toLowerCase().includes(q)
    );
  });
}

function _computeStats(deals) {
  const openDeals = deals.filter(d => d.stage !== 'won');
  const wonDeals = deals.filter(d => d.stage === 'won');

  const open = openDeals.reduce((sum, d) => sum + d.value, 0);
  const weighted = openDeals.reduce(
    (sum, d) => sum + d.value * _stageById(d.stage).chance,
    0,
  );
  const won = wonDeals.reduce((sum, d) => sum + d.value, 0);
  const denom = wonDeals.length + _lostCount;
  const winRate = denom > 0 ? Math.round((wonDeals.length / denom) * 100) : 0;

  return { open, weighted, won, winRate, openCount: openDeals.length, wonCount: wonDeals.length };
}

/* ------------------------------------------------------------------ */
/*  Count-up animation (respects prefers-reduced-motion)               */
/* ------------------------------------------------------------------ */

function _animateNumber(el, from, to, formatter) {
  if (!el) return;
  if (_prefersReducedMotion() || from === to) {
    el.textContent = formatter(to);
    return;
  }

  const start = performance.now();
  const duration = 380;

  function tick(now) {
    const t = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    const val = from + (to - from) * eased;
    el.textContent = formatter(val);
    if (t < 1) requestAnimationFrame(tick);
  }

  requestAnimationFrame(tick);
}

/* ------------------------------------------------------------------ */
/*  Update sidebar Quarter Goal bar                                    */
/* ------------------------------------------------------------------ */

export function updateQuarterGoal(dealsOverride) {
  const list = dealsOverride || _deals;
  const wonTotal = list
    .filter(d => d.stage === 'won')
    .reduce((sum, d) => sum + d.value, 0);
  const pct = Math.min(100, Math.round((wonTotal / QUARTER_GOAL) * 100));

  const pctEl = document.getElementById('goal-card-pct');
  const valEl = document.getElementById('goal-card-values');
  const fillEl = document.getElementById('goal-card-fill');

  if (pctEl) pctEl.textContent = `${pct}%`;
  if (valEl) valEl.textContent = `${_fmtMoney(wonTotal)} of ${_fmtMoney(QUARTER_GOAL)}`;
  if (fillEl) fillEl.style.width = `${pct}%`;
}

/* ------------------------------------------------------------------ */
/*  Render                                                             */
/* ------------------------------------------------------------------ */

export async function render() {
  const loaded = await loadDeals();
  _deals = loaded.deals;
  _lostCount = loaded.lostCount;

  const content = document.getElementById('page-content');
  content.innerHTML = `
    <div class="pipeline-shell">
      <header class="pipeline-topbar">
        <div class="pipeline-title-group">
          <h1>Sales Pipeline</h1>
          <div class="pipeline-subtitle">Track active opportunities across every stage</div>
        </div>
        <div class="pipeline-controls">
          <div class="pipeline-search">
            <span class="input-icon">${ui.icons.search}</span>
            <input
              type="search"
              class="input"
              id="pipeline-search-input"
              placeholder="Search deals or companies…"
              aria-label="Search deals or companies"
              value="${utils.escapeHtml(_search)}"
            />
          </div>
          <button type="button" class="pipeline-new-btn" id="pipeline-new-btn">
            <span>+</span> New deal
          </button>
        </div>
      </header>

      <div class="owner-chips" role="group" aria-label="Filter by owner" id="pipeline-owner-chips">
        <button type="button" class="owner-chip" data-owner="all" aria-pressed="${_ownerFilter === 'all'}">All</button>
        ${OWNERS.map(o => `
          <button type="button" class="owner-chip" data-owner="${o.id}" aria-pressed="${_ownerFilter === o.id}">
            <span class="owner-chip-dot" style="background:${o.fg}"></span>
            ${utils.escapeHtml(o.name)}
          </button>
        `).join('')}
      </div>

      <section class="pipeline-stats" aria-label="Pipeline metrics">
        <div class="glass-stat">
          <span class="glass-stat-label">Open pipeline</span>
          <span class="glass-stat-value" id="stat-open">$0</span>
          <span class="glass-stat-sub" id="stat-open-sub">0 open deals</span>
        </div>
        <div class="glass-stat">
          <span class="glass-stat-label">Weighted forecast</span>
          <span class="glass-stat-value" id="stat-weighted">$0</span>
          <span class="glass-stat-sub">Value × stage chance</span>
        </div>
        <div class="glass-stat">
          <span class="glass-stat-label">Won this month</span>
          <span class="glass-stat-value is-won" id="stat-won">$0</span>
          <span class="glass-stat-sub" id="stat-won-sub">0 won deals</span>
        </div>
        <div class="glass-stat">
          <span class="glass-stat-label">Win rate</span>
          <span class="glass-stat-value" id="stat-winrate">0%</span>
          <span class="glass-stat-sub">Won ÷ (won + lost)</span>
        </div>
      </section>

      <section class="pipeline-board" id="pipeline-board" aria-label="Sales pipeline board"></section>
    </div>

    <div class="deal-drawer-backdrop" id="deal-drawer-backdrop"></div>
    <aside class="deal-drawer" id="deal-drawer" role="dialog" aria-modal="true" aria-label="Deal details" aria-live="polite"></aside>

    <div class="modal-backdrop" id="new-deal-backdrop" role="dialog" aria-modal="true" aria-label="Create new deal">
      <div class="modal" style="background:var(--glass-bg-strong);backdrop-filter:blur(26px);-webkit-backdrop-filter:blur(26px);border-color:var(--glass-outer-line)">
        <div class="modal-header">
          <h2 class="modal-title">New deal</h2>
          <button type="button" class="btn btn-ghost btn-icon btn-sm" id="new-deal-close" aria-label="Close">${ui.icon('x')}</button>
        </div>
        <form id="new-deal-form">
          <div class="modal-body">
            <div class="form-group">
              <label for="nd-name">Deal name</label>
              <input class="input" id="nd-name" type="text" required placeholder="Annual Platform License" />
            </div>
            <div class="form-group">
              <label for="nd-company">Company</label>
              <input class="input" id="nd-company" type="text" required placeholder="Acme Corp" />
            </div>
            <div class="grid grid-2" style="margin-top:var(--space-4)">
              <div class="form-group" style="margin-top:0">
                <label for="nd-value">Value (USD)</label>
                <input class="input" id="nd-value" type="number" min="500" step="100" required placeholder="25000" />
              </div>
              <div class="form-group" style="margin-top:0">
                <label for="nd-owner">Owner</label>
                <input class="input" id="nd-owner" type="text" placeholder="Unassigned" />
              </div>
            </div>
            <div class="form-group">
              <label for="nd-stage">Stage</label>
              <select class="input select" id="nd-stage">
                ${STAGES.map(s => `<option value="${s.id}">${utils.escapeHtml(s.label)} (${Math.round(s.chance * 100)}%)</option>`).join('')}
              </select>
            </div>
            <div class="form-group">
              <label for="nd-contact">Contact</label>
              <input class="input" id="nd-contact" type="text" placeholder="Alex Rivera · Head of Ops" />
            </div>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" id="new-deal-cancel">Cancel</button>
            <button type="submit" class="btn btn-primary">Create deal</button>
          </div>
        </form>
      </div>
    </div>
  `;

  _bindEvents();
  _renderBoardAndStats();
  updateQuarterGoal();
}

export function destroy() {
  if (_keyHandler) {
    document.removeEventListener('keydown', _keyHandler);
    _keyHandler = null;
  }
  _cleanupDrag();
}

function _bindEvents() {
  const searchInput = document.getElementById('pipeline-search-input');
  searchInput?.addEventListener('input', (e) => {
    _search = e.target.value;
    _renderBoardAndStats();
  });

  document.getElementById('pipeline-owner-chips')?.addEventListener('click', (e) => {
    const chip = e.target.closest('.owner-chip');
    if (!chip) return;
    _ownerFilter = chip.dataset.owner;
    document.querySelectorAll('.owner-chip').forEach(c => {
      c.setAttribute('aria-pressed', String(c.dataset.owner === _ownerFilter));
    });
    _renderBoardAndStats();
  });

  // New deal modal
  const backdrop = document.getElementById('new-deal-backdrop');
  const openModal = () => {
    backdrop?.classList.add('open');
    setTimeout(() => document.getElementById('nd-name')?.focus(), 50);
  };
  const closeModal = () => backdrop?.classList.remove('open');

  document.getElementById('pipeline-new-btn')?.addEventListener('click', openModal);
  document.getElementById('new-deal-close')?.addEventListener('click', closeModal);
  document.getElementById('new-deal-cancel')?.addEventListener('click', closeModal);
  backdrop?.addEventListener('click', (e) => {
    if (e.target === backdrop) closeModal();
  });

  document.getElementById('new-deal-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!api.isAuthenticated()) {
      ui.toast('Please sign in to save deals to the database', 'error');
      return;
    }

    const name = document.getElementById('nd-name').value.trim();
    const company = document.getElementById('nd-company').value.trim();
    const value = Number(document.getElementById('nd-value').value) || 0;
    const ownerName = document.getElementById('nd-owner').value.trim() || 'Unassigned';
    const stage = document.getElementById('nd-stage').value;
    const contact = document.getElementById('nd-contact').value.trim() || 'Primary Contact';

    if (!name || !company || value <= 0) return;

    const submitBtn = e.target.querySelector('button[type="submit"]');
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = 'Saving…';
    }

    try {
      const created = await api.createDeal({
        name,
        company,
        value,
        stage,
        owner_name: ownerName,
        contact,
      });

      const deal = _mapApiDeal(created);
      _deals.unshift(deal);
      e.target.reset();
      closeModal();
      _renderBoardAndStats();
      updateQuarterGoal();
      ui.toast(`Created "${name}"`, 'success');
    } catch (err) {
      ui.toast(err.message || 'Failed to save deal', 'error');
    } finally {
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = 'Create deal';
      }
    }
  });

  // Drawer backdrop
  document.getElementById('deal-drawer-backdrop')?.addEventListener('click', _closeDrawer);

  // Escape closes drawer/modal
  if (_keyHandler) document.removeEventListener('keydown', _keyHandler);
  _keyHandler = (e) => {
    if (e.key === 'Escape') {
      if (_selectedDealId) _closeDrawer();
      if (backdrop?.classList.contains('open')) closeModal();
    }
  };
  document.addEventListener('keydown', _keyHandler);
}

function _renderBoardAndStats() {
  const filtered = _filteredDeals();
  const stats = _computeStats(filtered);

  _animateNumber(document.getElementById('stat-open'), _prevStats.open, stats.open, _fmtMoney);
  _animateNumber(document.getElementById('stat-weighted'), _prevStats.weighted, stats.weighted, _fmtMoney);
  _animateNumber(document.getElementById('stat-won'), _prevStats.won, stats.won, _fmtMoney);
  _animateNumber(document.getElementById('stat-winrate'), _prevStats.winRate, stats.winRate, v => `${Math.round(v)}%`);
  _prevStats = stats;

  const openSub = document.getElementById('stat-open-sub');
  if (openSub) openSub.textContent = `${stats.openCount} open deal${stats.openCount === 1 ? '' : 's'}`;
  const wonSub = document.getElementById('stat-won-sub');
  if (wonSub) wonSub.textContent = `${stats.wonCount} won · ${_lostCount} lost`;

  const board = document.getElementById('pipeline-board');
  if (!board) return;

  board.innerHTML = STAGES.map(stage => {
    const colDeals = filtered.filter(d => d.stage === stage.id);
    const total = colDeals.reduce((sum, d) => sum + d.value, 0);
    const chanceText = stage.id === 'won' ? 'Closed' : `${Math.round(stage.chance * 100)}%`;

    return `
      <div class="pipeline-col" data-stage="${stage.id}" role="region" aria-label="${utils.escapeHtml(stage.label)} stage">
        <div class="pipeline-col-header">
          <div class="pipeline-col-top">
            <span class="pipeline-col-name">
              ${utils.escapeHtml(stage.label)}
              <span class="pipeline-col-chance">${chanceText}</span>
            </span>
            <span class="pipeline-col-count">${colDeals.length}</span>
          </div>
          <div class="pipeline-col-total">${_fmtMoney(total)}</div>
        </div>
        <div class="pipeline-col-cards">
          ${colDeals.length > 0
            ? colDeals.map(_renderCard).join('')
            : `<div class="pipeline-empty">Drop a deal here</div>`}
        </div>
      </div>`;
  }).join('');

  _bindCardInteractions(board);
}

function _renderCard(deal) {
  const owner = _ownerById(deal.ownerId, deal);
  const tag = _dealTag(deal);

  return `
    <button type="button" class="deal-card" data-deal-id="${deal.id}">
      <div class="deal-card-top">
        <span class="deal-card-name">${utils.escapeHtml(deal.name)}</span>
        ${tag ? `<span class="deal-tag ${tag.cls}">${utils.escapeHtml(tag.text)}</span>` : ''}
      </div>
      <div class="deal-card-company">${utils.escapeHtml(deal.company)}</div>
      <div class="deal-card-bottom">
        <span class="deal-card-value">${_fmtMoney(deal.value)}</span>
        <span class="deal-owner-avatar" style="background:${owner.bg};color:${owner.fg}" title="${utils.escapeHtml(owner.name)}">${owner.initials}</span>
      </div>
    </button>`;
}

/* ------------------------------------------------------------------ */
/*  Pointer-event drag & drop (works with mouse + touch)               */
/* ------------------------------------------------------------------ */

function _bindCardInteractions(board) {
  board.querySelectorAll('.deal-card').forEach(card => {
    card.addEventListener('pointerdown', (e) => {
      if (e.button !== 0 && e.pointerType === 'mouse') return;

      const dealId = card.dataset.dealId;
      const rect = card.getBoundingClientRect();

      _dragState = {
        dealId,
        card,
        pointerId: e.pointerId,
        startX: e.clientX,
        startY: e.clientY,
        offsetX: e.clientX - rect.left,
        offsetY: e.clientY - rect.top,
        rect,
        dragging: false,
        ghost: null,
        targetStage: null,
      };

      window.addEventListener('pointermove', _onPointerMove);
      window.addEventListener('pointerup', _onPointerUp);
      window.addEventListener('pointercancel', _onPointerUp);
    });

    // Keyboard activation (Enter / Space on <button>)
    card.addEventListener('click', (e) => {
      if (e.detail === 0) _openDrawer(card.dataset.dealId);
    });
  });
}

function _onPointerMove(e) {
  if (!_dragState || e.pointerId !== _dragState.pointerId) return;

  const dx = e.clientX - _dragState.startX;
  const dy = e.clientY - _dragState.startY;

  if (!_dragState.dragging && Math.hypot(dx, dy) > 6) {
    _dragState.dragging = true;
    _dragState.card.classList.add('is-dragging');

    const ghost = _dragState.card.cloneNode(true);
    ghost.classList.remove('is-dragging');
    ghost.classList.add('deal-card-ghost');
    ghost.style.width = `${_dragState.rect.width}px`;
    ghost.style.left = `${_dragState.rect.left}px`;
    ghost.style.top = `${_dragState.rect.top}px`;
    document.body.appendChild(ghost);
    _dragState.ghost = ghost;
  }

  if (!_dragState.dragging || !_dragState.ghost) return;

  _dragState.ghost.style.left = `${e.clientX - _dragState.offsetX}px`;
  _dragState.ghost.style.top = `${e.clientY - _dragState.offsetY}px`;

  // Highlight column underneath cursor/finger
  const elUnder = document.elementFromPoint(e.clientX, e.clientY);
  const col = elUnder?.closest('.pipeline-col');
  const stage = col?.dataset.stage || null;

  if (stage !== _dragState.targetStage) {
    document.querySelectorAll('.pipeline-col.is-drop-target').forEach(c => {
      c.classList.remove('is-drop-target');
    });
    if (col) col.classList.add('is-drop-target');
    _dragState.targetStage = stage;
  }
}

function _onPointerUp(e) {
  if (!_dragState || e.pointerId !== _dragState.pointerId) return;

  const { dealId, dragging, targetStage } = _dragState;
  _cleanupDrag();

  if (!dragging) {
    _openDrawer(dealId);
    return;
  }

  if (targetStage) {
    _moveDeal(dealId, targetStage);
  }
}

function _cleanupDrag() {
  if (_dragState) {
    _dragState.card?.classList.remove('is-dragging');
    _dragState.ghost?.remove();
  }
  document.querySelectorAll('.pipeline-col.is-drop-target').forEach(c => {
    c.classList.remove('is-drop-target');
  });
  window.removeEventListener('pointermove', _onPointerMove);
  window.removeEventListener('pointerup', _onPointerUp);
  window.removeEventListener('pointercancel', _onPointerUp);
  _dragState = null;
}

/* ------------------------------------------------------------------ */
/*  Deal mutations                                                     */
/* ------------------------------------------------------------------ */

async function _moveDeal(dealId, newStageId) {
  const deal = _deals.find(d => d.id === dealId);
  if (!deal || deal.stage === newStageId) return;

  const prev = _stageById(deal.stage);
  const next = _stageById(newStageId);

  try {
    if (deal.dbId != null && api.isAuthenticated()) {
      const updated = await api.updateDeal(deal.dbId, { stage: newStageId });
      const mapped = _mapApiDeal(updated);
      Object.assign(deal, mapped);
    } else {
      deal.stage = newStageId;
      deal.daysInStage = 0;
      deal.activity.unshift({
        text: `Moved from ${prev.label} to ${next.label}`,
        time: 'Just now',
      });
    }

    _renderBoardAndStats();
    updateQuarterGoal();

    if (newStageId === 'won') {
      ui.toast(`Won "${deal.name}" · ${_fmtMoney(deal.value)}`, 'success');
    }

    if (_selectedDealId === dealId) {
      _renderDrawerContent(deal);
    }
  } catch (err) {
    ui.toast(err.message || 'Failed to update deal stage', 'error');
  }
}

async function _markLost(dealId) {
  const idx = _deals.findIndex(d => d.id === dealId);
  if (idx === -1) return;

  const deal = _deals[idx];

  try {
    if (deal.dbId != null && api.isAuthenticated()) {
      await api.updateDeal(deal.dbId, { status: 'lost' });
    }
    _deals.splice(idx, 1);
    _lostCount += 1;
    _closeDrawer();
    _renderBoardAndStats();
    updateQuarterGoal();
    ui.toast(`Marked "${deal.name}" as lost`, 'info');
  } catch (err) {
    ui.toast(err.message || 'Failed to mark deal as lost', 'error');
  }
}

/* ------------------------------------------------------------------ */
/*  Slide-in Deal Panel (bottom sheet under 900px)                     */
/* ------------------------------------------------------------------ */

function _openDrawer(dealId) {
  const deal = _deals.find(d => d.id === dealId);
  if (!deal) return;

  _selectedDealId = dealId;
  _renderDrawerContent(deal);

  document.getElementById('deal-drawer-backdrop')?.classList.add('open');
  document.getElementById('deal-drawer')?.classList.add('open');
}

function _closeDrawer() {
  _selectedDealId = null;
  document.getElementById('deal-drawer-backdrop')?.classList.remove('open');
  document.getElementById('deal-drawer')?.classList.remove('open');
}

function _renderDrawerContent(deal) {
  const drawer = document.getElementById('deal-drawer');
  if (!drawer) return;

  const owner = _ownerById(deal.ownerId, deal);
  const stageIdx = STAGES.findIndex(s => s.id === deal.stage);
  const stage = STAGES[stageIdx] || STAGES[0];
  const nextStage = STAGES[stageIdx + 1] || null;
  const weighted = deal.value * stage.chance;

  drawer.innerHTML = `
    <div class="deal-drawer-header">
      <div>
        <h2 style="font-size:var(--text-lg);font-weight:var(--weight-bold);color:var(--color-text)">${utils.escapeHtml(deal.name)}</h2>
        <div style="font-size:var(--text-sm);color:var(--color-text-secondary);margin-top:2px">${utils.escapeHtml(deal.company)}</div>
      </div>
      <button type="button" class="btn btn-ghost btn-icon btn-sm" id="drawer-close" aria-label="Close deal panel">${ui.icon('x')}</button>
    </div>

    <div class="deal-drawer-body">
      <div class="deal-steps" aria-label="Stage progress">
        ${STAGES.map((s, idx) => {
          const isDone = idx <= stageIdx;
          const isCurrent = idx === stageIdx;
          const cls = [
            'deal-step',
            isDone ? 'is-done' : '',
            isDone && deal.stage === 'won' ? 'is-won' : '',
            isCurrent ? 'is-current' : '',
          ].join(' ');
          return `
            <div class="${cls}">
              <div class="deal-step-bar"></div>
              <span class="deal-step-label">${utils.escapeHtml(s.label)}</span>
            </div>`;
        }).join('')}
      </div>

      <div class="deal-metrics-grid">
        <div class="deal-metric">
          <div class="deal-metric-label">Deal value</div>
          <div class="deal-metric-value">${_fmtMoney(deal.value)}</div>
        </div>
        <div class="deal-metric">
          <div class="deal-metric-label">Weighted (${Math.round(stage.chance * 100)}%)</div>
          <div class="deal-metric-value">${_fmtMoney(weighted)}</div>
        </div>
        <div class="deal-metric">
          <div class="deal-metric-label">Owner</div>
          <div class="deal-metric-value" style="font-size:var(--text-sm);display:flex;align-items:center;gap:6px;margin-top:4px">
            <span class="deal-owner-avatar" style="background:${owner.bg};color:${owner.fg};width:20px;height:20px;font-size:9px">${owner.initials}</span>
            ${utils.escapeHtml(owner.name)}
          </div>
        </div>
        <div class="deal-metric">
          <div class="deal-metric-label">Days in stage</div>
          <div class="deal-metric-value">${deal.daysInStage}d</div>
        </div>
      </div>

      <div>
        <div style="font-size:11px;font-weight:var(--weight-semibold);color:var(--color-text-tertiary);text-transform:uppercase;letter-spacing:0.05em;margin-bottom:4px">Contact</div>
        <div style="font-size:var(--text-sm);color:var(--color-text)">${utils.escapeHtml(deal.contact)}</div>
      </div>

      <div class="deal-next-step">
        <div class="deal-next-step-label">Next step</div>
        <div style="font-size:var(--text-sm);color:var(--color-text)">${utils.escapeHtml(deal.nextStep)}</div>
      </div>

      <div>
        <div style="font-size:11px;font-weight:var(--weight-semibold);color:var(--color-text-tertiary);text-transform:uppercase;letter-spacing:0.05em;margin-bottom:var(--space-3)">Activity</div>
        <div class="deal-activity-list">
          ${deal.activity.map(a => `
            <div class="deal-activity-item">
              <span class="deal-activity-dot"></span>
              <div>
                <span>${utils.escapeHtml(a.text)}</span>
                <span class="deal-activity-time">${utils.escapeHtml(a.time)}</span>
              </div>
            </div>`).join('')}
        </div>
      </div>
    </div>

    <div class="deal-drawer-footer">
      ${nextStage ? `
        <button type="button" class="btn btn-primary" style="flex:1" id="drawer-move-next">
          Move to ${utils.escapeHtml(nextStage.label)}
        </button>` : `
        <button type="button" class="btn btn-secondary" style="flex:1;color:var(--color-success-text)" disabled>
          Deal Won
        </button>`}
      ${deal.stage !== 'won' ? `
        <button type="button" class="btn btn-danger" id="drawer-mark-lost">Mark lost</button>` : ''}
    </div>
  `;

  document.getElementById('drawer-close')?.addEventListener('click', _closeDrawer);
  document.getElementById('drawer-move-next')?.addEventListener('click', () => {
    if (nextStage) _moveDeal(deal.id, nextStage.id);
  });
  document.getElementById('drawer-mark-lost')?.addEventListener('click', () => {
    _markLost(deal.id);
  });
}
