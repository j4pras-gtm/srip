/* Siterip — site behaviour. Independent implementation. */
(function () {
  'use strict';

  /* ---------- mobile menu ---------- */
  var menuBtn = document.querySelector('.menu-button');
  var nav = document.querySelector('.main-nav');
  if (menuBtn && nav) {
    menuBtn.addEventListener('click', function () {
      var open = nav.classList.toggle('is-open');
      menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
      menuBtn.textContent = open ? '×' : '≡';
    });
    nav.addEventListener('click', function (e) {
      if (e.target.closest('a')) {
        nav.classList.remove('is-open');
        menuBtn.setAttribute('aria-expanded', 'false');
        menuBtn.textContent = '≡';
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

  /* ---------- catalog: search + category filter ---------- */
  var grid = document.getElementById('directory-grid');
  if (grid && window.DIRECTORY_DATA) {
    var kind = window.DIRECTORY_KIND || 'deal';
    var label = kind === 'deal' ? 'deal' : 'offer';
    var state = { q: '', cat: new URLSearchParams(location.search).get('category') || 'all' };

    var search = document.getElementById('deal-search');
    var empty = document.getElementById('empty-state');
    var count = document.getElementById('result-count');

    function card(e) {
      var status = e.verified
        ? '<span><i>✓</i> Verified</span>'
        : '<span><i>●</i> Placeholder</span>';
      var featured = e.featured ? '<span class="featured-chip">' + esc(e.category) + '</span>' : '';
      var mark = e.logo
        ? '<img src="/assets/icons/' + esc(e.logo) + '.svg" alt="" width="34" height="34">'
        : '<span class="offer-logo">' + esc((e.name || '?').slice(0, 1)) + '</span>';
      return '<article class="offer-card " tabindex="0" data-slug="' + e.slug + '"' +
        " onclick=\"location.href='" + e.path + "'\">" +
        '<div class="offer-card-cover ' + (e.tone || 'dark') + '">' +
          '<span class="cover-mark">' + mark + '</span>' +
          '<span class="cover-spec">' + esc(e.value + ' · ' + e.duration) + '</span>' +
          '<span class="card-arrow">↗</span></div>' +
        '<div class="offer-card-top"><span class="provider-chip">' + esc(e.provider) + '</span>' + featured + '</div>' +
        '<div class="offer-card-main"><div><h3>' + esc(e.name) + '</h3><p>' + esc(e.description) + '</p></div>' +
          '<span class="card-arrow">↗</span></div>' +
        '<div class="offer-card-meta"><span><b>' + esc(e.value) + '</b> ' + esc(e.valueLabel) + '</span>' +
          '<span>' + esc(e.category) + '</span><span>' + esc(e.duration) + '</span></div>' +
        '<div class="offer-card-footer">' + status +
          '<a class="view-label" href="' + e.path + '">View ' + label + ' ↗</a></div>' +
        '</article>';
    }

    function esc(s) {
      return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
      });
    }

    function render() {
      var q = state.q.toLowerCase();
      var items = window.DIRECTORY_DATA.filter(function (e) {
        if (state.cat !== 'all' && e.categoryKey !== state.cat) return false;
        if (!q) return true;
        return [e.name, e.provider, e.description, e.category].join(' ').toLowerCase().indexOf(q) !== -1;
      });
      grid.innerHTML = items.map(card).join('');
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

  /* ---------- footer year ---------- */
  document.querySelectorAll('[data-year]').forEach(function (el) {
    el.textContent = new Date().getFullYear();
  });
})();
