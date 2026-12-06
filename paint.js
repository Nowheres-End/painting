(() => {
  const svg = document.documentElement;
  const labels = {
    'chloris-verte': 'Chloris Verte',
    'boheme-bleue': 'Bohème Bleue',
    crimson: 'Crimson',
    detour: 'Detour',
  };
  const requested = new URLSearchParams(location.search).get('variety');
  const variety = Object.hasOwn(labels, requested) ? requested : 'chloris-verte';
  const label = document.getElementById('bottle-label');
  label.setAttribute('href', `labels/${variety}.webp`);
  label.setAttribute('aria-label', `${labels[variety]} bottle label`);
  document.getElementById('title').textContent = `The Green Hour · ${labels[variety]}`;
  if (matchMedia('(prefers-reduced-motion: reduce)').matches || location.hash === '#still') return;

  const strokes = Array.from(svg.querySelectorAll('[data-start]'), element => {
    const start = Number(element.dataset.start);
    return {
      element,
      start,
      end: start + Number(element.dataset.duration),
      tips: element.localName === 'path' ? [element] : Array.from(element.children),
    };
  }).sort((first, second) => first.start - second.start);

  if (strokes.length === 0) return;
  svg.classList.add('playing');

  let next = 0;
  let active;
  let started;
  let frame;

  function finish(stroke) {
    stroke.element.setAttribute('data-drawn', '');
    for (const tip of stroke.tips) {
      tip.removeAttribute('stroke-dasharray');
      tip.removeAttribute('stroke-dashoffset');
    }
  }

  function tick(now) {
    started ??= now;
    const elapsed = now - started;

    while (next < strokes.length && strokes[next].end <= elapsed) finish(strokes[next++]);
    if (next === strokes.length) {
      svg.classList.remove('playing');
      return;
    }

    const stroke = strokes[next];
    if (elapsed >= stroke.start) {
      const progress = (elapsed - stroke.start) / (stroke.end - stroke.start);
      if (active !== stroke) {
        active = stroke;
        for (const tip of stroke.tips) tip.setAttribute('stroke-dasharray', '1.001 2');
      }

      if (progress >= .015) stroke.element.setAttribute('data-drawn', '');
      for (const tip of stroke.tips) {
        const lag = Number(tip.style.getPropertyValue('--lag') || 0);
        const offset = 1 - progress + lag * Math.sin(Math.PI * progress);
        tip.setAttribute('stroke-dashoffset', offset.toFixed(4));
      }
    }

    frame = requestAnimationFrame(tick);
  }

  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  reducedMotion.addEventListener('change', ({matches}) => {
    if (!matches) return;
    cancelAnimationFrame(frame);
    if (active) finish(active);
    svg.classList.remove('playing');
  });

  frame = requestAnimationFrame(tick);
})();
