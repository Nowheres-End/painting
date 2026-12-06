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

  const showStill = reducedMotion.matches || location.hash === '#still';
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

  function canvasScale(tip, target) {
    let matrix = toCanvas.multiply(tip.getCTM());
    if (target) matrix = toCanvas.multiply(target.getCTM()).multiply(matrix);
    const {a, b, c, d} = matrix;
    return (Math.hypot(a + d, b - c) + Math.hypot(a - d, b + c)) / 2;
  }

  function makePart(tip, length, count, index, seed, trimScale) {
    const step = length / count;
    const width = Number(tip.getAttribute('stroke-width'));
    const phase = seed * .014 + index * 2.399;
    const boundary = i => i === 0 || i === count ? i * step :
      (i + .065 * Math.sin(i * 2.11 + seed * .009)) * step;
    const trim = Math.min(step * trimScale, width + 1.7);
    const start = boundary(index) + trim * (.36 + .12 * Math.sin(phase));
    const end = boundary(index + 1) - trim * (.64 + .12 * Math.cos(phase));
    const samples = Math.max(3, Math.ceil((end - start) / 4));
    const points = [];
    let previous;
    const bend = Math.min(2.3, step * .075) * Math.sin(phase);
    for (let i = 0; i <= samples; i++) {
      const t = i / samples;
      const at = start + (end - start) * t;
      const point = tip.getPointAtLength(at);
      const before = tip.getPointAtLength(Math.max(0, at - .6));
      const after = tip.getPointAtLength(Math.min(length, at + .6));
      const dx = after.x - before.x;
      const dy = after.y - before.y;
      const norm = Math.hypot(dx, dy) || 1;
      const shift = bend * (.32 + .68 * Math.sin(Math.PI * t));
      const continues = previous && Math.hypot(point.x - previous.x, point.y - previous.y)
        <= (end - start) / samples + .6;
      points.push((continues ? 'L' : 'M') + (point.x - dy / norm * shift).toFixed(2)
        + ' ' + (point.y + dx / norm * shift).toFixed(2));
      previous = point;
    }

    const part = tip.cloneNode(false);
    part.removeAttribute('id');
    part.removeAttribute('data-start');
    part.removeAttribute('data-duration');
    part.setAttribute('d', points.join(''));
    if (trimScale >= .2 && width > 12) part.style.strokeLinecap = 'butt';
    return part;
  }

  function separatePaintLoads(stroke, lengths, trimScale) {
    const parts = Array.from({ length: stroke.loads }, (_, index) => {
      const element = document.createElementNS(svg.namespaceURI, 'g');
      element.setAttribute('data-load', '');
      const tips = stroke.tips.map((tip, i) =>
        makePart(tip, lengths[i], stroke.loads, index, stroke.order, trimScale));
      element.append(...tips);
      return {element, tips};
    });

    if (stroke.element.localName === 'path') {
      const group = document.createElementNS(svg.namespaceURI, 'g');
      group.setAttribute('data-start', stroke.order);
      group.setAttribute('data-duration', stroke.duration);
      stroke.element.replaceWith(group);
      stroke.element = group;
    }
    stroke.element.replaceChildren(...parts.map(part => part.element));
    stroke.parts = parts;
    stroke.finishedParts = 0;
  }

  let recordedDuration = 0;
  for (const stroke of strokes) {
    const mask = stroke.element.closest('mask');
    const target = maskTargets.get(mask?.id);
    const lengths = stroke.tips.map(tip => tip.getTotalLength());
    let distance = 0;
    let brushWidth = 0;
    for (const [i, tip] of stroke.tips.entries()) {
      const scale = canvasScale(tip, target) * centimetersPerUnit;
      distance = Math.max(distance, lengths[i] * scale);
      brushWidth += Number(tip.getAttribute('stroke-width')) * scale;
    }
    const paintsLabel = target?.closest('#bottle-label');
    const paintsLandscape = target?.closest('[aria-label="Painted landscape"]');
    const independent = distance > 6 && (!mask || paintsLabel || paintsLandscape);
    const paintLoad = independent ? Math.min(5.1, 2.6 + brushWidth * 1.35)
      : Math.min(6, 1.2 + brushWidth * 1.65);
    const minimumLengthLimit = Math.max(1, Math.floor(distance / 1.2));
    stroke.loads = Math.max(1, Math.min(minimumLengthLimit, Math.ceil(distance / paintLoad)));
    if (independent) {
      const broadMark = paintsLandscape || brushWidth / centimetersPerUnit >= 13;
      separatePaintLoads(stroke, lengths, broadMark ? .035 : paintsLabel ? .12 : .22);
    }
    stroke.start = recordedDuration;
    recordedDuration += stroke.duration + (stroke.loads - 1) * reloadWeight;
    stroke.end = recordedDuration;
  }

  if (showStill) {
    complete();
    return;
  }
  svg.classList.add('playing');

  let next = 0;
  let active;
  let started;
  let frame;

  function finish(mark) {
    mark.element.setAttribute('data-drawn', '');
    for (const tip of mark.tips) {
      tip.removeAttribute('stroke-dasharray');
      tip.removeAttribute('stroke-dashoffset');
    }
  }

  function finishStroke(stroke) {
    if (stroke.parts) {
      for (const part of stroke.parts) finish(part);
    }
    finish(stroke);
  }

  function draw(mark, progress, pressure, loadCount) {
    if (active !== mark) {
      active = mark;
      for (const tip of mark.tips) tip.setAttribute('stroke-dasharray', '1.001 2');
    }

    if (progress >= .015 && !mark.element.hasAttribute('data-drawn')) {
      mark.element.setAttribute('data-drawn', '');
    }
    for (const tip of mark.tips) {
      const lag = Number(tip.style.getPropertyValue('--lag') || 0);
      const offset = 1 - progress + lag * Math.sin(Math.PI * pressure) / loadCount;
      tip.setAttribute('stroke-dashoffset', offset.toFixed(4));
    }
  }

  function tick(now) {
    started ??= now;
    const elapsed = (now - started) * recordedDuration / playbackDuration;

    while (next < strokes.length && strokes[next].end <= elapsed) finishStroke(strokes[next++]);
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
      const progress = Math.min(1, phase / drawFraction);
      const ink = progress * (1.35 - .35 * progress);

      if (stroke.parts) {
        while (stroke.finishedParts < load) finish(stroke.parts[stroke.finishedParts++]);
        if (!stroke.element.hasAttribute('data-drawn')) stroke.element.setAttribute('data-drawn', '');
        draw(stroke.parts[load], ink, ink, 1);
      } else {
        draw(stroke, (load + ink) / stroke.loads, ink, stroke.loads);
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
