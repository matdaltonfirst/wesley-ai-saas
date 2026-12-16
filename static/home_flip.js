// Views cards flip on hover (CSS). Touch screens have no hover, so there a tap turns them.
document.addEventListener('click', function (e) {
  if (window.matchMedia('(hover: hover)').matches) return;
  var card = e.target.closest('.flip');
  document.querySelectorAll('.flip.flipped').forEach(function (c) { if (c !== card) c.classList.remove('flipped'); });
  if (card) card.classList.toggle('flipped');
});
