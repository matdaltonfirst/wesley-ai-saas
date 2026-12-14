/* The frame around every staff page: the Ask Wesley bar and the small-screen menu. */
(function () {
  var form = document.getElementById('askForm'), input = document.getElementById('askInput');
  function ask(text) {
    if (text) sessionStorage.setItem('wesley.ask', text);
    window.location.href = '/';
  }
  if (form) form.addEventListener('submit', function (e) { e.preventDefault(); ask(input.value.trim()); });
  document.querySelectorAll('[data-ask]').forEach(function (b) {
    b.addEventListener('click', function () { ask(b.getAttribute('data-ask')); });
  });
  var side = document.getElementById('side'), shade = document.getElementById('shade'), menu = document.getElementById('menuBtn');
  function open(yes) {
    side.classList.toggle('open', yes); shade.classList.toggle('open', yes);
    menu.setAttribute('aria-expanded', String(yes));
  }
  menu.addEventListener('click', function () { open(!side.classList.contains('open')); });
  shade.addEventListener('click', function () { open(false); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { open(false); return; }
    var t = e.target, typing = t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName);
    if (e.key === '/' && input && !typing && !e.metaKey && !e.ctrlKey) { e.preventDefault(); input.focus(); }
  });
})();
