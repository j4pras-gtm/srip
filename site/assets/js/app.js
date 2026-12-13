/* Siterip — site behaviour. Independent implementation. */
(function () {
  'use strict';

  /* ---------- mobile nav ---------- */
  var toggle = document.querySelector('.nav__toggle');
  var links = document.querySelector('.nav__links');
  if (toggle && links) {
    toggle.addEventListener('click', function () {
      var open = links.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    links.addEventListener('click', function (e) {
      if (e.target.closest('a')) {
        links.classList.remove('is-open');
        toggle.setAttribute('aria-expanded', 'false');
      }
    });
  }

  /* ---------- active nav link ---------- */
  var here = location.pathname.replace(/\/index\.html$/, '/');
  document.querySelectorAll('.nav__links a[href]').forEach(function (a) {
    var href = a.getAttribute('href');
    if (href === here || (here.indexOf(href) === 0 && href !== '#')) {
      a.classList.add('is-active');
    }
  });

  /* ---------- listing: render cards + category filter ---------- */
  var grid = document.getElementById('credits-grid');
  if (grid && window.CREDITS_DATA) {
    var params = new URLSearchParams(location.search);
    var wanted = params.get('category') || '';
    var total = window.CREDITS_DATA.length;
    var shown = 0;

    function card(c) {
      var url = '/credits/' + c.slug + '.html';
      var logo = c.logo
        ? '<img src="/assets/icons/' + c.logo + '.svg" alt="" loading="lazy" width="30" height="30">'
        : '';
      var tags = (c.tags || []).slice(0, 3)
        .map(function (t) { return '<span class="chip">' + t + '</span>'; }).join('');
      return '<article class="profile-card" data-category="' + c.category + '">' +
        '<span class="profile-card__banner" style="background-color:' + c.brand + '"></span>' +
        '<div class="profile-card__body">' +
          '<div class="profile-card__top">' +
            '<span class="profile-card__avatar" style="background-color:' + c.brand + '">' + logo + '</span>' +
            '<div class="profile-card__id">' +
              '<h3 class="profile-card__name"><a href="' + url + '">' + c.name + '</a></h3>' +
              '<p class="profile-card__handle">' + (c.handle || '') + '</p>' +
            '</div>' +
          '</div>' +
          '<p class="profile-card__bio">' + c.summary + '</p>' +
          '<ul class="profile-card__meta">' +
            '<li><span class="profile-card__num">' + c.amount + '</span><span class="profile-card__lbl">Credit value</span></li>' +
            '<li><span class="profile-card__num">' + (c.expires || '—') + '</span><span class="profile-card__lbl">Validity</span></li>' +
          '</ul>' +
          '<div class="profile-card__tags">' + tags + '</div>' +
          '<a class="profile-card__follow" href="' + url + '">View credit →</a>' +
        '</div>' +
      '</article>';
    }

    function render() {
      var html = '';
      window.CREDITS_DATA.forEach(function (c) {
        if (wanted && c.category !== wanted) return;
        html += card(c);
        shown++;
      });
      if (!shown) {
        html = '<p class="section-lede">No programs in this category yet.</p>';
      }
      grid.innerHTML = html;
      var meta = document.getElementById('listing-meta');
      if (meta) {
        meta.textContent = shown + ' of ' + total + ' programs' +
          (wanted ? ' · category: ' + wanted : '');
      }
    }

    grid.addEventListener('click', function (e) {
      var clear = e.target.closest('[data-clear]');
      if (clear) {
        wanted = '';
        var p = new URLSearchParams(location.search);
        p.delete('category');
        history.replaceState(null, '', location.pathname + (p.toString() ? '?' + p : ''));
        render();
      }
    });

    if (wanted) {
      var note = document.getElementById('listing-active');
      if (note) {
        note.innerHTML = '<span class="listing-active__label">Active filters</span>' +
          '<span class="listing-active__chip">Category: ' + wanted +
          '<button type="button" data-clear="category" aria-label="Remove category filter">×</button></span>';
      }
    }

    render();
  }

  /* ---------- footer year ---------- */
  document.querySelectorAll('[data-year]').forEach(function (el) {
    el.textContent = new Date().getFullYear();
  });
})();
