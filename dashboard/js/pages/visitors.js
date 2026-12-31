/**
 * SignalSnap Dashboard — Visitors List Page
 */

import api from '../api.js';
import ui from '../components.js';
import utils from '../utils.js';

let _visitors = [];
let _total = 0;
let _pages = 1;
let _search = '';
let _sort = 'last_seen';
let _sortDir = 'desc';
let _page = 1;
const PER_PAGE = 20;

export async function render() {
  const content = document.getElementById('page-content');
  content.innerHTML = `
    <div class="page-header">
      <div>
        <h1 class="page-title">Visitors</h1>
        <div class="page-subtitle" id="visitors-count"></div>
      </div>
      <div class="page-actions">
        <div class="input-group">
          <span class="input-icon">${ui.icons.search}</span>
          <input class="input" type="search" id="visitors-search" placeholder="Search visitors…" aria-label="Search visitors" value="${utils.escapeHtml(_search)}" />
        </div>
        <button class="btn btn-secondary btn-sm" id="visitors-refresh" aria-label="Refresh">${ui.icon('refresh')}</button>
      </div>
    </div>
    <div id="visitors-body">${ui.loading('Loading visitors…')}</div>`;

  document.getElementById('visitors-search').addEventListener('input', utils.debounce(e => {
    _search = e.target.value.trim();
    _page = 1;
    _load();
  }));
  document.getElementById('visitors-refresh').addEventListener('click', _load);
  _load();
}

async function _load() {
  const body = document.getElementById('visitors-body');
  if (!body) return;

  try {
    const res = await api.getVisitors({
      page: _page,
      limit: PER_PAGE,
      search: _search,
      sort: _sort,
      sort_dir: _sortDir,
    });
    _visitors = Array.isArray(res) ? res : (res.items || []);
    _total = Array.isArray(res) ? res.length : (res.total ?? _visitors.length);
    _pages = Array.isArray(res) ? 1 : (res.pages ?? 1);
    _page = Array.isArray(res) ? 1 : (res.page ?? _page);
    _renderTable();
  } catch (err) {
    body.innerHTML = ui.errorPanel(err);
    const retryBtn = body.querySelector('.error-panel button');
    if (retryBtn) retryBtn.addEventListener('click', _load);
  }
}

function _renderTable() {
  const body = document.getElementById('visitors-body');
  if (!body) return;

  const countEl = document.getElementById('visitors-count');
  if (countEl) countEl.textContent = `${utils.formatNumber(_total)} visitors`;

  if (_visitors.length === 0) {
    body.innerHTML = `<div class="page-content">${_search ? ui.emptyState('No matches', 'Try a different search term') : ui.emptyState('No visitors yet', 'Set up the tracking pixel to start collecting data')}</div>`;
    return;
  }

  const sortIcon = (col) => {
    if (_sort !== col) return '<span class="sort-indicator">↕</span>';
    return `<span class="sort-indicator">${_sortDir === 'asc' ? '↑' : '↓'}</span>`;
  };

  body.innerHTML = `
    <div class="table-wrap">
      <table class="table" id="visitors-table">
        <thead><tr>
          <th data-sortable="anonymous_id" ${_sort === 'anonymous_id' ? `aria-sort="${_sortDir === 'asc' ? 'ascending' : 'descending'}"` : ''}>Visitor ${sortIcon('anonymous_id')}</th>
          <th data-sortable="company" ${_sort === 'company' ? `aria-sort="${_sortDir === 'asc' ? 'ascending' : 'descending'}"` : ''}>Company ${sortIcon('company')}</th>
          <th>Country</th>
          <th>IP</th>
          <th>Sessions</th>
          <th>Events</th>
          <th data-sortable="first_seen" ${_sort === 'first_seen' ? `aria-sort="${_sortDir === 'asc' ? 'ascending' : 'descending'}"` : ''}>First Seen ${sortIcon('first_seen')}</th>
          <th data-sortable="last_seen" ${_sort === 'last_seen' ? `aria-sort="${_sortDir === 'asc' ? 'ascending' : 'descending'}"` : ''}>Last Seen ${sortIcon('last_seen')}</th>
        </tr></thead>
        <tbody>
          ${_visitors.map(v => `
            <tr class="clickable" data-href="#/visitors/${encodeURIComponent(v.anonymous_id)}">
              <td class="cell-mono" style="max-width:180px"><span class="truncate" style="display:block">${utils.escapeHtml(v.anonymous_id)}</span></td>
              <td>${utils.escapeHtml(v.company || '—')}</td>
              <td>${utils.escapeHtml(v.country || '—')}</td>
              <td class="cell-mono">${utils.escapeHtml(v.ip || '—')}</td>
              <td>${(v.sessions || []).length}</td>
              <td>${(v.events || []).length}</td>
              <td>${utils.formatDate(v.first_seen)}</td>
              <td>${utils.timeAgo(v.last_seen)}</td>
            </tr>`).join('')}
        </tbody>
      </table>
    </div>
    ${ui.paginationControls(_page, _pages)}`;

  // Sort handlers
  body.querySelectorAll('th[data-sortable]').forEach(th => {
    th.addEventListener('click', () => {
      const col = th.dataset.sortable;
      if (_sort === col) { _sortDir = _sortDir === 'asc' ? 'desc' : 'asc'; }
      else { _sort = col; _sortDir = 'desc'; }
      _page = 1;
      _load();
    });
  });

  // Pagination handlers
  const prevBtn = body.querySelector('[data-pg-prev]');
  const nextBtn = body.querySelector('[data-pg-next]');
  if (prevBtn) prevBtn.addEventListener('click', () => { if (_page > 1) { _page--; _load(); } });
  if (nextBtn) nextBtn.addEventListener('click', () => { if (_page < _pages) { _page++; _load(); } });
}
