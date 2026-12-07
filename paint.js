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
    seed: Number(element.dataset.brushSeed ?? element.dataset.start),
    duration: Number(element.dataset.duration),
    tips: element.localName === 'path' ? [element] : Array.from(element.children),
  })).sort((first, second) => first.order - second.order);

  if (strokes.length === 0) return;
  const playbackDuration = 3 * 60 * 1000;
  const playbackParams = new URLSearchParams(location.search);
  const savedTime = Number(playbackParams.get('elapsed'));
  const initialTime = Number.isFinite(savedTime) ? Math.min(playbackDuration, Math.max(0, savedTime)) : 0;
  const reloadWeight = 850;
  const reloadFraction = .28;
  const maxBrushWidthCm = 1.25;
  const centimetersPerUnit = 73.7 / svg.viewBox.baseVal.width;
  const toCanvas = svg.getCTM().inverse();
  const maskTargets = new Map(Array.from(svg.querySelectorAll('[mask]'), target => [
    target.getAttribute('mask').slice(5, -1), target,
  ]));

  function identifyPaint(stroke) {
    const mask = stroke.element.closest('mask');
    const target = maskTargets.get(mask?.id);
    const painted = target || stroke.element;
    const pigment = painted.querySelector('[data-paint-color]') || painted;
    const ink = pigment.dataset.paintColor || pigment.getAttribute('stroke') || pigment.getAttribute('fill');
    if (!/^#[0-9a-f]{6}$/i.test(ink) || painted.dataset.paintOrder === 'fixed') return null;

    const bounds = painted.getBBox();
    const margin = Math.max(1, Number(pigment.getAttribute('stroke-width')) / 2);
    const color = ink.slice(1).match(/../g).map(channel => parseInt(channel, 16));
    const value = color[0] * .2126 + color[1] * .7152 + color[2] * .0722;
    return {
      layer: painted.parentElement,
      stage: painted.dataset.paintStage,
      color,
      tone: Math.floor(value / 48),
      left: bounds.x - margin,
      right: bounds.x + bounds.width + margin,
      top: bounds.y - margin,
      bottom: bounds.y + bounds.height + margin,
    };
  }

  function overlap(a, b) {
    return a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
  }

  function colorDistance(a, b) {
    return a.reduce((sum, channel, index) => sum + (channel - b[index]) ** 2, 0);
  }

  function batchByColor(queue) {
    const result = [];
    const runLimit = 64;
    for (let offset = 0; offset < queue.length;) {
      const first = queue[offset];
      if (!first.paint) {
        result.push(first);
        offset++;
        continue;
      }
      let end = offset + 1;
      while (end < queue.length && end - offset < runLimit &&
             queue[end].paint?.layer === first.paint.layer &&
             queue[end].paint.stage === first.paint.stage) end++;

      const run = queue.slice(offset, end);
      let color = run[0].paint.color;
      while (run.length) {
        let next = 0;
        let distance = colorDistance(color, run[0].paint.color);
        let priority = distance <= 24 ** 2 ? 0 : run[0].paint.tone + 1;
        for (let i = 1; i < run.length; i++) {
          const candidate = run[i].paint;
          const score = colorDistance(color, candidate.color);
          // Keep using the current mixture before loading a new value.
          const rank = score <= 24 ** 2 ? 0 : candidate.tone + 1;
          if ((rank < priority || (rank === priority && score < distance)) &&
              !run.slice(0, i).some(earlier => overlap(earlier.paint, candidate))) {
            next = i;
            priority = rank;
            distance = score;
          }
        }
        const [stroke] = run.splice(next, 1);
        result.push(stroke);
        color = stroke.paint.color;
      }
      offset = end;
    }
    return result;
  }

  function canvasScale(tip, target) {
    let matrix = toCanvas.multiply(tip.getCTM());
    if (target) matrix = toCanvas.multiply(target.getCTM()).multiply(matrix);
    const {a, b, c, d} = matrix;
    return (Math.hypot(a + d, b - c) + Math.hypot(a - d, b + c)) / 2;
  }

  function makePart({tip, length, width, across, cmScale, lift = 0, pigmentLoad = 1, film = 1}, count, index, seed, trimScale) {
    const step = length / count;
    const phase = seed * .014 + index * 2.399 + across * .27;
    const boundary = i => i === 0 || i === count ? i * step :
      (i + .065 * Math.sin(i * 2.11 + seed * .009)) * step;
    const trim = Math.min(step * trimScale, width + 1.7);
    const start = boundary(index) + trim * (.36 + .12 * Math.sin(phase)) + lift * .22;
    const end = boundary(index + 1) - trim * (.64 + .22 * Math.cos(phase)) - lift;
    const samples = Math.max(3, Math.ceil((end - start) / 4));
    const points = [];
    let previous;
    let previousMark;
    let paintedDistance = 0;
    const limit = 5.98 / cmScale;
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
      const shift = across + bend * (.32 + .68 * Math.sin(Math.PI * t));
      const continues = previous && Math.hypot(point.x - previous.x, point.y - previous.y)
        <= (end - start) / samples + .6;
      let x = point.x - dy / norm * shift;
      let y = point.y + dx / norm * shift;
      if (continues) {
        const reach = Math.hypot(x - previousMark.x, y - previousMark.y);
        if (paintedDistance + reach > limit) {
          const remaining = (limit - paintedDistance) / reach;
          x = previousMark.x + (x - previousMark.x) * remaining;
          y = previousMark.y + (y - previousMark.y) * remaining;
          points.push('L' + x.toFixed(2) + ' ' + y.toFixed(2));
          break;
        }
        paintedDistance += reach;
      }
      points.push((continues ? 'L' : 'M') + x.toFixed(2) + ' ' + y.toFixed(2));
      previous = point;
      previousMark = { x, y };
    }

    const part = tip.cloneNode(false);
    part.removeAttribute('id');
    part.removeAttribute('data-start');
    part.removeAttribute('data-duration');
    part.setAttribute('d', points.join(''));
    part.setAttribute('stroke-width', width.toFixed(3));
    if (pigmentLoad * film < 1) {
      const opacity = Number(tip.getAttribute('opacity') ?? 1);
      part.setAttribute('opacity', (opacity * pigmentLoad * film).toFixed(3));
    }
    part.style.strokeLinecap = trimScale < .12 ? 'square' : 'butt';
    return part;
  }

  function brushGroups(tips) {
    const groups = [[]];
    let used = 0;
    for (const tip of tips) {
      const slices = Math.max(1, Math.ceil(tip.width * tip.cmScale / maxBrushWidthCm));
      const spacing = tip.width / slices;
      // Overlap neighboring lanes just enough to cover the broad undercoat.
      const width = slices === 1 ? tip.width :
        Math.min(spacing * 1.18, (maxBrushWidthCm - .001) / tip.cmScale);
      const span = width * tip.cmScale;
      for (let i = 0; i < slices; i++) {
        if (used + span > maxBrushWidthCm + 1e-8) {
          groups.push([]);
          used = 0;
        }
        groups[groups.length - 1].push({
          ...tip, width, across: (i - (slices - 1) / 2) * spacing,
        });
        used += span;
      }
    }
    return groups;
  }

  function bristleTips(tip, trimScale) {
    if (trimScale < .07 || tip.width < 3 || tip.length < 12) return [tip];
    // Vary pigment between neighboring bundles within one serial brush load.
    // The loaded ridge holds color while the thinner shoulders let prior paint show through.
    const lift = Math.min(tip.length * .075, tip.width * .76, 3.4);
    const lanes = tip.film < 1 ? [
      [-.402, .176, .85, .58],
      [-.234, .172, .39, .83],
      [-.012, .294, 0, 1],
      [.216, .182, .46, .71],
      [.399, .176, 1, .65],
    ] : [[-.334,.235,.56,.74],[0,.53,0,1],[.334,.235,1,.87]];
    return lanes.map(([offset, fraction, taper, pigmentLoad]) => ({
      ...tip,
      width: tip.width * fraction,
      across: tip.across + tip.width * offset,
      lift: lift * taper,
      pigmentLoad,
    }));
  }

  function separatePaintLoads(stroke, lanes, lengthLoads, trimScale) {
    const parts = [];
    for (let index = 0; index < lengthLoads; index++) {
      for (const lane of lanes) {
        const element = document.createElementNS(svg.namespaceURI, 'g');
        element.setAttribute('data-load', '');
        const tips = lane.flatMap(tip => bristleTips(tip, trimScale))
          .map(tip => makePart(tip, lengthLoads, index, stroke.seed, trimScale));
        element.append(...tips);
        parts.push({element, tips});
      }
    }

    if (stroke.element.localName === 'path') {
      const group = document.createElementNS(svg.namespaceURI, 'g');
      group.setAttribute('data-start', stroke.order);
      group.setAttribute('data-duration', stroke.duration);
      stroke.element.replaceWith(group);
      stroke.element = group;
    }
    stroke.element.replaceChildren(...parts.map(part => part.element));
    stroke.parts = parts;
    stroke.loads = parts.length;
    stroke.finishedParts = 0;
  }

  for (const stroke of strokes) stroke.paint = identifyPaint(stroke);
  const playback = batchByColor(strokes);
  let recordedDuration = 0;
  for (const stroke of playback) {
    const mask = stroke.element.closest('mask');
    const target = maskTargets.get(mask?.id);
    const opaqueBase = mask || stroke.element.dataset.paintOrder === 'fixed' ||
      stroke.element.dataset.paintFilm === 'solid';
    const film = opaqueBase ? 1 : .86 + .10 * Math.sin(stroke.seed * .012) ** 2;
    const tips = stroke.tips.map(tip => {
      const width = Number(tip.getAttribute('stroke-width'));
      const fineMark = !mask && width <= 7 && stroke.element.dataset.paintOrder !== 'fixed';
      if (fineMark) tip.setAttribute('stroke-width', (width * .8).toFixed(3));
      return {
        tip, length: tip.getTotalLength(), width: fineMark ? width * .8 : width,
        cmScale: canvasScale(tip, target) * centimetersPerUnit,
        across: 0,
        film,
      };
    });
    const distance = Math.max(...tips.map(tip => tip.length * tip.cmScale));
    const brushWidth = tips.reduce((sum, tip) => sum + tip.width * tip.cmScale, 0);
    const paintsLabel = target?.closest('#bottle-label');
    const paintsLandscape = target?.closest('[aria-label="Painted landscape"]');
    const independent = distance > 6 && (!mask || paintsLabel || paintsLandscape);
    const shapedHighlight = !mask && stroke.element.dataset.paintOrder !== 'fixed' &&
      tips[0].width >= 3 && tips[0].length >= 12;
    const lanes = brushWidth > maxBrushWidthCm ? brushGroups(tips) : [tips];
    const paintLoad = independent || lanes.length > 1
      ? Math.min(5.1, 2.6 + Math.min(brushWidth, maxBrushWidthCm) * 1.35)
      : Math.min(6, 1.2 + brushWidth * 1.65);
    const minimumLengthLimit = Math.max(1, Math.floor(distance / 1.2));
    const lengthLoads = Math.max(1, Math.min(minimumLengthLimit, Math.ceil(distance / paintLoad)));
    const hasSeparateLoads = independent || lanes.length > 1;
    const scheduledLoads = shapedHighlight && !hasSeparateLoads ? 1 : lengthLoads;
    stroke.loads = scheduledLoads;
    if (hasSeparateLoads) {
      const broadMark = paintsLandscape || lanes.length > 1 || brushWidth / centimetersPerUnit >= 13;
      separatePaintLoads(stroke, lanes, lengthLoads, broadMark ? .035 : paintsLabel ? .12 : .14);
    } else if (shapedHighlight) {
      separatePaintLoads(stroke, lanes, 1, .075);
    } else {
      for (const {tip} of tips) {
        tip.style.strokeLinecap = 'butt';
        if (film < 1) {
          const opacity = Number(tip.getAttribute('opacity') ?? 1);
          tip.setAttribute('opacity', (opacity * film).toFixed(3));
        }
      }
    }
    stroke.start = recordedDuration;
    recordedDuration += stroke.duration + (scheduledLoads - 1) * reloadWeight +
      (stroke.loads - scheduledLoads) * 240;
    stroke.end = recordedDuration;
  }

  let next = 0;
  let active;
  let started;
  let frame;
  let playTime = initialTime;

  window.paintingPlayback = {
    pause() {
      cancelAnimationFrame(frame);
      frame = undefined;
      started = undefined;
      return completed ? playbackDuration : playTime;
    },
    resume() {
      if (!completed && frame === undefined) frame = requestAnimationFrame(tick);
    },
  };

  if (showStill) {
    complete();
    return;
  }
  svg.classList.add('playing');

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

  function renderAt(milliseconds) {
    playTime = Math.min(milliseconds, playbackDuration);
    const elapsed = playTime * recordedDuration / playbackDuration;

    while (next < playback.length && playback[next].end <= elapsed) finishStroke(playback[next++]);
    if (next === playback.length) {
      complete();
      return;
    }

    const stroke = playback[next];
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

  }

  function tick(now) {
    started ??= now - playTime;
    renderAt(now - started);
    if (!completed) frame = requestAnimationFrame(tick);
  }

  reducedMotion.addEventListener('change', ({matches}) => {
    if (!matches) return;
    cancelAnimationFrame(frame);
    if (active) finish(active);
    complete();
  });

  if (initialTime > 0) renderAt(initialTime);
  if (!playbackParams.has('wait')) window.paintingPlayback.resume();
})();
