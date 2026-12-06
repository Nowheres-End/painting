(() => {
  const svg = document.documentElement;
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  let completed = false;

  function complete() {
    if (completed) return;
    completed = true;
    svg.classList.remove('playing');
    if (window.parent !== window) {
      window.parent.postMessage({ type: 'painting-complete', source: location.href }, location.origin);
    }
  }

  if (reducedMotion.matches || location.hash === '#still') {
    complete();
    return;
  }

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
  const playbackDuration = 5 * 60 * 1000;
  const recordedDuration = strokes[strokes.length - 1].end;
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
    const elapsed = (now - started) * recordedDuration / playbackDuration;

    while (next < strokes.length && strokes[next].end <= elapsed) finish(strokes[next++]);
    if (next === strokes.length) {
      complete();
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

  reducedMotion.addEventListener('change', ({matches}) => {
    if (!matches) return;
    cancelAnimationFrame(frame);
    if (active) finish(active);
    complete();
  });

  frame = requestAnimationFrame(tick);
})();
