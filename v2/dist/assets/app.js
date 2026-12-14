/* Siterip v2 — site behaviour. Independent implementation. */
(function () {
  'use strict';

  /* ---------- mobile menu ---------- */
  var menuBtn = document.querySelector('.menu-button');
  var nav = document.querySelector('.main-nav');
  if (menuBtn && nav) {
    menuBtn.addEventListener('click', function () {
      var open = nav.classList.toggle('is-open');
      menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
      menuBtn.innerHTML = open ? '&times;' : '&#8801;';
    });
    nav.addEventListener('click', function (e) {
      if (e.target.closest('a')) {
        nav.classList.remove('is-open');
        menuBtn.setAttribute('aria-expanded', 'false');
        menuBtn.innerHTML = '&#8801;';
      }
    });
  }

  /* ---------- FAQ accordion ---------- */
  document.querySelectorAll('.faq-item > button').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var item = btn.parentElement;
      var open = item.classList.toggle('open');
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      var icon = btn.querySelector('i');
      if (icon) icon.innerHTML = open ? '&minus;' : '+';
    });
  });

  /* ---------- catalog: search + category filter over a table ---------- */
  var grid = document.getElementById('directory-grid');
  if (grid && window.DIRECTORY_DATA) {
    var kind = window.DIRECTORY_KIND || 'deal';
    var noun = kind === 'deal' ? 'deal' : 'offer';
    var state = { q: '', cat: new URLSearchParams(location.search).get('category') || 'all' };

    var search = document.getElementById('deal-search');
    var empty = document.getElementById('empty-state');
    var count = document.getElementById('result-count');

    function esc(s) {
      return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
      });
    }

    function mark(e) {
      return e.logo
        ? '<span class="catalog-logo"><img src="/assets/icons/' + esc(e.logo) + '.svg" alt=""></span>'
        : '<span class="catalog-logo-mono">' + esc((e.name || '?').slice(0, 1)) + '</span>';
    }

    function row(e) {
      var value = (e.value + ' ' + (e.valueLabel || '')).trim();
      return '<tr data-slug="' + esc(e.slug) + '" onclick="location.href=\'' + e.path + '\'">' +
        '<td><div class="catalog-cell-name">' + mark(e) +
        '<span class="catalog-name"><b>' + esc(e.name) + '</b>' +
        '<span class="catalog-provider">' + esc(e.provider) + '</span></span></div></td>' +
        '<td class="catalog-value">' + esc(value) + '</td>' +
        '<td>' + esc(e.duration) + '</td>' +
        '<td>' + esc(e.category) + '</td>' +
        '<td><a class="view-label" href="' + e.path + '" onclick="event.stopPropagation()">' +
        'View ' + noun + ' &#8599;</a></td></tr>';
    }

    function render() {
      var q = state.q.toLowerCase();
      var items = window.DIRECTORY_DATA.filter(function (e) {
        if (state.cat !== 'all' && e.categoryKey !== state.cat) return false;
        if (!q) return true;
        return [e.name, e.provider, e.description, e.category].join(' ').toLowerCase().indexOf(q) !== -1;
      });
      grid.innerHTML = items.map(row).join('');
      if (count) count.textContent = items.length;
      if (empty) empty.hidden = items.length > 0;
    }

    function syncFilters() {
      document.querySelectorAll('.filter-row button').forEach(function (b) {
        b.classList.toggle('selected', (b.dataset.cat || 'all') === state.cat);
      });
    }

    document.querySelectorAll('.filter-row button').forEach(function (b) {
      b.addEventListener('click', function () {
        state.cat = b.dataset.cat || 'all';
        var p = new URLSearchParams(location.search);
        if (state.cat === 'all') p.delete('category'); else p.set('category', state.cat);
        history.replaceState(null, '', location.pathname + (p.toString() ? '?' + p : ''));
        syncFilters();
        render();
      });
    });

    if (search) search.addEventListener('input', function () { state.q = search.value; render(); });

    syncFilters();
    render();
  }
  /* ---------- static server-rendered tables (playbooks) ---------- */
  var staticGrid = document.getElementById('directory-grid');
  if (staticGrid && staticGrid.getAttribute('data-static') === '1') {
    var sSearch = document.getElementById('playbook-search');
    var sCount = document.getElementById('result-count');
    var sEmpty = document.getElementById('empty-state');
    var rows = Array.prototype.slice.call(staticGrid.querySelectorAll('tr'));
    var st = { q: '', cat: new URLSearchParams(location.search).get('type') || 'all' };

    function applyStatic() {
      var q = st.q.toLowerCase(), shown = 0;
      rows.forEach(function (r) {
        var okType = st.cat === 'all' || r.getAttribute('data-type') === st.cat;
        var okQ = !q || (r.getAttribute('data-search') || '').indexOf(q) !== -1;
        var on = okType && okQ;
        r.style.display = on ? '' : 'none';
        if (on) shown++;
      });
      if (sCount) sCount.textContent = shown;
      if (sEmpty) sEmpty.hidden = shown > 0;
    }
    function syncStatic() {
      document.querySelectorAll('.filter-row button').forEach(function (b) {
        b.classList.toggle('selected', (b.dataset.cat || 'all') === st.cat);
      });
    }
    document.querySelectorAll('.filter-row button').forEach(function (b) {
      b.addEventListener('click', function () {
        st.cat = b.dataset.cat || 'all';
        var u = new URLSearchParams(location.search);
        if (st.cat === 'all') u.delete('type'); else u.set('type', st.cat);
        history.replaceState(null, '', location.pathname + (u.toString() ? '?' + u : ''));
        syncStatic(); applyStatic();
      });
    });
    if (sSearch) sSearch.addEventListener('input', function () { st.q = sSearch.value; applyStatic(); });
    syncStatic(); applyStatic();
  }
})();
