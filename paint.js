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

  const strokes = Array.from(svg.querySelectorAll('[data-start]'), element => ({
    element,
    order: Number(element.dataset.start),
    duration: Number(element.dataset.duration),
    tips: element.localName === 'path' ? [element] : Array.from(element.children),
  })).sort((first, second) => first.order - second.order);

  if (strokes.length === 0) return;
  const playbackDuration = 5 * 60 * 1000;
  const reloadWeight = 850;
  const reloadFraction = .28;
  const centimetersPerUnit = 73.7 / svg.viewBox.baseVal.width;
  const toCanvas = svg.getCTM().inverse();
  const maskTargets = new Map(Array.from(svg.querySelectorAll('[mask]'), target => [
    target.getAttribute('mask').slice(5, -1), target,
  ]));

  function canvasScale(tip) {
    const target = maskTargets.get(tip.closest('mask')?.id);
    let matrix = toCanvas.multiply(tip.getCTM());
    if (target) matrix = toCanvas.multiply(target.getCTM()).multiply(matrix);
    const {a, b, c, d} = matrix;
    // The largest stretch keeps a load within its limit through scaled masks.
    return (Math.hypot(a + d, b - c) + Math.hypot(a - d, b + c)) / 2;
  }

  let recordedDuration = 0;
  for (const stroke of strokes) {
    let distance = 0;
    let brushWidth = 0;
    for (const tip of stroke.tips) {
      const scale = canvasScale(tip) * centimetersPerUnit;
      distance = Math.max(distance, tip.getTotalLength() * scale);
      brushWidth += Number(tip.getAttribute('stroke-width')) * scale;
    }
    const paintLoad = Math.min(6, 1.2 + brushWidth * 1.65);
    const minimumLengthLimit = Math.max(1, Math.floor(distance / 1.2));
    stroke.loads = Math.max(1, Math.min(minimumLengthLimit, Math.ceil(distance / paintLoad)));
    stroke.start = recordedDuration;
    recordedDuration += stroke.duration + (stroke.loads - 1) * reloadWeight;
    stroke.end = recordedDuration;
  }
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
      const position = (elapsed - stroke.start) / (stroke.end - stroke.start) * stroke.loads;
      const load = Math.floor(position);
      const phase = position - load;
      const drawFraction = load + 1 < stroke.loads ? 1 - reloadFraction : 1;
      const drawProgress = Math.min(1, phase / drawFraction);
      const ink = drawProgress * (1.35 - .35 * drawProgress);
      const progress = (load + ink) / stroke.loads;
      if (active !== stroke) {
        active = stroke;
        for (const tip of stroke.tips) tip.setAttribute('stroke-dasharray', '1.001 2');
      }

      if (progress >= .015) stroke.element.setAttribute('data-drawn', '');
      for (const tip of stroke.tips) {
        const lag = Number(tip.style.getPropertyValue('--lag') || 0);
        const offset = 1 - progress + lag * Math.sin(Math.PI * ink) / stroke.loads;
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
