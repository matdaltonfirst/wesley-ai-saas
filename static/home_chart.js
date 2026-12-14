/* Views by week: stacked columns, one colour per platform. A week with no numbers is left empty. */
(function () {
  var box = document.getElementById('chart'), src = document.getElementById('chartData');
  if (!box || !src) return;
  var data = JSON.parse(src.textContent), weeks = data.weeks, series = data.series;
  var NS = 'http://www.w3.org/2000/svg', COLOR = { youtube: 'var(--yt)', facebook: 'var(--fb)', resi: 'var(--resi)', subsplash: 'var(--sub)', other: 'var(--oth)' };
  function el(tag, attrs, parent) {
    var n = document.createElementNS(NS, tag);
    Object.keys(attrs).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(n);
    return n;
  }
  function fmt(v, est) { return v === null ? '–' : (est ? '~' : '') + v.toLocaleString(); }
  function niceMax(v) {
    var step = Math.pow(10, Math.floor(Math.log10(v || 1)));
    return [1, 2, 2.5, 4, 5, 8, 10].map(function (m) { return m * step; }).filter(function (m) { return m >= v; })[0];
  }
  function draw() {
    var W = box.clientWidth, H = 250, left = 44, bottom = 24, top = 8;
    if (!W) return;
    box.textContent = '';
    var totals = weeks.map(function (w) { return w.total || 0; });
    if (!weeks.some(function (w) { return w.total !== null; })) {
      var p = document.createElement('p'); p.className = 'empty-note'; p.textContent = 'No numbers in these twelve weeks yet.'; box.appendChild(p); return;
    }
    var max = niceMax(Math.max.apply(null, totals)) || 1;
    var svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H, height: H, role: 'img', 'aria-label': 'Views by week and platform. The table below has the same numbers.' }, box);
    function Y(v) { return top + (H - top - bottom) * (1 - v / max); }
    [0, .25, .5, .75, 1].forEach(function (f) {
      var y = Y(max * f);
      el('line', { class: 'grid', x1: left, x2: W, y1: y, y2: y }, svg);
      el('text', { x: left - 8, y: y + 4, 'text-anchor': 'end' }, svg).textContent = Math.round(max * f).toLocaleString();
    });
    var slot = (W - left) / weeks.length, bar = Math.min(30, slot * .6), tip = document.createElement('div');
    tip.className = 'tip'; tip.hidden = true; box.appendChild(tip);
    weeks.forEach(function (w, i) {
      var x = left + slot * i + (slot - bar) / 2, sum = 0;
      var parts = series.filter(function (s) { return w.values[s.key]; });
      parts.forEach(function (s, k) {
        var y0 = Y(sum), y1 = Y(sum + w.values[s.key]), h = Math.max(1, y0 - y1 - (k ? 2 : 0)), r = Math.min(4, h);
        sum += w.values[s.key];
        var d = k === parts.length - 1
          ? 'M' + x + ' ' + (y1 + h) + 'V' + (y1 + r) + 'Q' + x + ' ' + y1 + ' ' + (x + r) + ' ' + y1 + 'H' + (x + bar - r) + 'Q' + (x + bar) + ' ' + y1 + ' ' + (x + bar) + ' ' + (y1 + r) + 'V' + (y1 + h) + 'Z'
          : 'M' + x + ' ' + y1 + 'h' + bar + 'v' + h + 'h' + -bar + 'Z';
        el('path', { d: d, style: 'fill:' + COLOR[s.key] }, svg);
      });
      if (slot > 46 || (weeks.length - 1 - i) % 2 === 0) el('text', { x: x + bar / 2, y: H - 6, 'text-anchor': 'middle' }, svg).textContent = w.label;
      var hit = el('rect', { class: 'hit', x: left + slot * i, y: top, width: slot, height: H - top - bottom, tabindex: 0, 'aria-label': 'Week of ' + w.label + ': ' + (w.total === null ? 'no numbers' : w.total + ' total views') }, svg);
      function show() {
        tip.textContent = '';
        var head = document.createElement('strong'); head.textContent = 'Week of ' + w.label; tip.appendChild(head);
        function row(label, value, key) {
          var r = document.createElement('div'), a = document.createElement('span'), b = document.createElement('b');
          if (key) { var dot = document.createElement('i'); dot.className = 'dot ' + key; a.appendChild(dot); }
          a.appendChild(document.createTextNode(label)); b.textContent = value; r.appendChild(a); r.appendChild(b); tip.appendChild(r);
        }
        series.forEach(function (s) { row(s.label, fmt(w.values[s.key], s.estimate), s.key); });
        row('Total', fmt(w.total, w.values.facebook !== null));
        tip.hidden = false;
        var px = left + slot * i + slot;
        tip.style.left = (px + 180 > W ? left + slot * i - tip.offsetWidth - 4 : px + 4) + 'px';
        tip.style.top = '8px';
      }
      hit.addEventListener('mouseenter', show); hit.addEventListener('focus', show);
      hit.addEventListener('mouseleave', function () { tip.hidden = true; }); hit.addEventListener('blur', function () { tip.hidden = true; });
    });
  }
  var last = 0;
  new ResizeObserver(function () { if (box.clientWidth !== last) { last = box.clientWidth; draw(); } }).observe(box);
})();
