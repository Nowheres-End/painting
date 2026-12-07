const canvas = document.querySelector('#canvas');
const video = document.querySelector('#source');
const status = document.querySelector('#status');
const brush = canvas.getContext('2d', { alpha: false });
const sample = document.createElement('canvas');
sample.width = 108;
sample.height = 192;
const readings = sample.getContext('2d', { willReadFrequently: true });
const width = canvas.width;
const height = canvas.height;
const frameInterval = 120;
const ground = getComputedStyle(canvas).getPropertyValue('--canvas-ground').trim();
const maxBrushDiameter = width * 1.25 / 36 * .94;
const tiers = [
  { columns: 22, rows: 34, length: 58, diameter: 26, weight: 1.2 },
  { columns: 17, rows: 30, length: 45, diameter: 32, weight: 1 },
  { columns: 31, rows: 55, length: 25, diameter: 11, weight: .82 },
];

for (const tier of tiers) {
  tier.colors = new Float32Array(tier.columns * tier.rows * 3).fill(-1);
  tier.cursor = 0;
}

let stream;
let requestId = 0;
let animation;
let pixels;
let paintedStroke;
let strokeNumber = 0;
let coarseQueue = [];
let coarseIndex = 0;
let sampledAt = -Infinity;
let lastSceneReset = -Infinity;
let mirror = false;

function fillGround() {
  brush.fillStyle = ground;
  brush.fillRect(0, 0, width, height);
}

function showStatus(message = '') {
  status.textContent = message;
  status.hidden = !message;
}

function pixelIndex(x, y) {
  const sx = Math.max(0, Math.min(sample.width - 1, Math.round(x)));
  const sy = Math.max(0, Math.min(sample.height - 1, Math.round(y)));
  return 4 * (sy * sample.width + sx);
}

// The dominant gradient is normal to an edge. Accumulating gradients in a
// neighborhood also finds color boundaries and lets the brush follow them.
function edgeFlow(x, y, radius) {
  const sx = x * sample.width / width;
  const sy = y * sample.height / height;
  let xx = 0;
  let xy = 0;
  let yy = 0;
  for (let row = -2; row <= 2; row++) {
    for (let column = -2; column <= 2; column++) {
      const ox = column * radius / 2;
      const oy = row * radius / 2;
      const left = pixelIndex(sx + ox - 1, sy + oy);
      const right = pixelIndex(sx + ox + 1, sy + oy);
      const top = pixelIndex(sx + ox, sy + oy - 1);
      const bottom = pixelIndex(sx + ox, sy + oy + 1);
      const weight = 1 / (1 + (ox * ox + oy * oy) / (radius * radius));
      for (let channel = 0; channel < 3; channel++) {
        const gx = pixels[right + channel] - pixels[left + channel];
        const gy = pixels[bottom + channel] - pixels[top + channel];
        xx += weight * gx * gx;
        xy += weight * gx * gy;
        yy += weight * gy * gy;
      }
    }
  }
  const energy = xx + yy;
  const strength = Math.sqrt(energy / 45);
  const coherence = Math.hypot(xx - yy, 2 * xy) / Math.max(1, energy);
  return {
    angle: Math.atan2(2 * xy, xx - yy) / 2 + Math.PI / 2,
    strength,
    confidence: Math.min(1, Math.max(0, (strength - 5) / 18)) * coherence,
  };
}

function followEdge(flow, heading) {
  // Edge tangents have no preferred forward direction.
  const difference = flow.angle - heading;
  const turn = Math.atan2(Math.sin(2 * difference), Math.cos(2 * difference)) / 2;
  return heading + Math.max(-.52, Math.min(.52, turn)) * flow.confidence;
}

function brushRoute(x, y, angle, length, radius, rhythm) {
  const panels = 4;
  const step = length / (2 * panels);
  const point = [x, y, angle];
  const route = [point];
  for (const direction of [-1, 1]) {
    let px = x;
    let py = y;
    let heading = angle;
    for (let i = 0; i < panels; i++) {
      const mx = px + Math.cos(heading) * step * direction / 2;
      const my = py + Math.sin(heading) * step * direction / 2;
      const flow = edgeFlow(mx, my, radius);
      heading = followEdge(flow, heading) + rhythm * .045 * direction * (1 - flow.confidence);
      px += Math.cos(heading) * step * direction;
      py += Math.sin(heading) * step * direction;
      if (direction < 0) route.unshift([px, py, heading]);
      else route.push([px, py, heading]);
    }
  }
  return route;
}

function locationInTier(tier, index) {
  const row = Math.floor(index / tier.columns);
  const column = index % tier.columns;
  const stagger = tier === tiers[0] ? .27 * ((row % 2) - .5) : 0;
  return [(column + .5 + stagger) * width / tier.columns, (row + .5) * height / tier.rows];
}

function sourceIndex(x, y) {
  return pixelIndex(x * sample.width / width, y * sample.height / height);
}

function colorError(tier, cell, i) {
  const position = cell * 3;
  if (tier.colors[position] < 0) return 72;
  return (Math.abs(pixels[i] - tier.colors[position]) +
    Math.abs(pixels[i + 1] - tier.colors[position + 1]) +
    Math.abs(pixels[i + 2] - tier.colors[position + 2])) / 3;
}

function paintDistance(a, b) {
  return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2;
}

function mixCameraPalette(tier) {
  const colors = Array.from({ length: tier.columns * tier.rows }, (_, cell) => {
    const i = sourceIndex(...locationInTier(tier, cell));
    return [pixels[i], pixels[i + 1], pixels[i + 2]];
  });
  const swatches = [colors[Math.floor(colors.length / 2)]];
  while (swatches.length < 9) {
    let distinct = colors[0];
    let distance = -1;
    for (const color of colors) {
      const nearest = Math.min(...swatches.map(mix => paintDistance(color, mix)));
      if (nearest > distance) {
        distinct = color;
        distance = nearest;
      }
    }
    if (distance < 22 ** 2) break;
    swatches.push(distinct);
  }

  let groups = [];
  for (let round = 0; round < 4; round++) {
    groups = swatches.map(() => []);
    for (const [cell, color] of colors.entries()) {
      let closest = 0;
      for (let mix = 1; mix < swatches.length; mix++) {
        if (paintDistance(color, swatches[mix]) < paintDistance(color, swatches[closest])) closest = mix;
      }
      groups[closest].push(cell);
    }
    if (round === 3) break;
    for (const [mix, cells] of groups.entries()) {
      if (!cells.length) continue;
      swatches[mix] = [0, 1, 2].map(channel =>
        Math.round(cells.reduce((sum, cell) => sum + colors[cell][channel], 0) / cells.length));
    }
  }

  const queue = [];
  const priority = groups.map((cells, mix) => ({cells, mix})).sort((a, b) => b.cells.length - a.cells.length);
  let previous = Math.floor(tier.rows * .22) * tier.columns + Math.floor(tier.columns / 2);
  for (const {cells, mix} of priority) {
    const remaining = new Set(cells);
    const frontier = new Set();
    let seed = previous;
    while (remaining.size) {
      let next;
      let nearest = Infinity;
      const anchor = frontier.size ? seed : previous;
      for (const candidate of frontier.size ? frontier : remaining) {
        const distance = Math.abs(candidate % tier.columns - anchor % tier.columns) +
          Math.abs(Math.floor(candidate / tier.columns) - Math.floor(anchor / tier.columns));
        if (distance < nearest) {
          next = candidate;
          nearest = distance;
        }
      }
      if (!frontier.size) seed = next;
      remaining.delete(next);
      frontier.delete(next);
      const column = next % tier.columns;
      const adjacent = [next - tier.columns, next + tier.columns];
      if (column > 0) adjacent.push(next - 1);
      if (column < tier.columns - 1) adjacent.push(next + 1);
      for (const neighbor of adjacent) if (remaining.has(neighbor)) frontier.add(neighbor);
      queue.push({cell:next, color:swatches[mix]});
      previous = next;
    }
  }
  return queue;
}

function loadPalette(now) {
  coarseQueue = mixCameraPalette(tiers[0]);
  coarseIndex = 0;
  lastSceneReset = now;
}

function capture(now) {
  if (video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA || !video.videoWidth) return;
  const scale = Math.min(video.videoWidth / sample.width, video.videoHeight / sample.height);
  const sourceWidth = sample.width * scale;
  const sourceHeight = sample.height * scale;
  readings.setTransform(mirror ? -1 : 1, 0, 0, 1, mirror ? sample.width : 0, 0);
  readings.drawImage(video, (video.videoWidth - sourceWidth) / 2, (video.videoHeight - sourceHeight) / 2,
    sourceWidth, sourceHeight, 0, 0, sample.width, sample.height);
  const previousFrame = pixels;
  pixels = readings.getImageData(0, 0, sample.width, sample.height).data;
  sampledAt = now;

  const base = tiers[0];
  const cells = base.columns * base.rows;
  if (!previousFrame) {
    loadPalette(now);
    return;
  }
  if (now - lastSceneReset < 1600) return;

  let changed = 0;
  for (let cell = 0; cell < cells; cell++) {
    const [x, y] = locationInTier(base, cell);
    const i = sourceIndex(x, y);
    const change = coarseIndex < cells
      ? (Math.abs(pixels[i] - previousFrame[i]) + Math.abs(pixels[i + 1] - previousFrame[i + 1]) +
          Math.abs(pixels[i + 2] - previousFrame[i + 2])) / 3
      : colorError(base, cell, i);
    if (change > 29) changed++;
  }
  if (changed > cells * .46) {
    loadPalette(now);
  }
}

function chooseMark() {
  const base = tiers[0];
  if (coarseIndex < coarseQueue.length) {
    const {cell, color} = coarseQueue[coarseIndex++];
    return [base, cell, color];
  }

  const tier = tiers[strokeNumber % 13 === 0 ? 0 : strokeNumber % 3 === 0 ? 1 : 2];
  let selected = tier.cursor;
  let best = -1;
  for (let i = 0; i < 26; i++) {
    const cell = tier.cursor;
    tier.cursor = (tier.cursor + 97) % (tier.columns * tier.rows);
    const [x, y] = locationInTier(tier, cell);
    const score = colorError(tier, cell, sourceIndex(x, y)) * tier.weight;
    if (score > best) {
      selected = cell;
      best = score;
    }
    if (tier.colors[cell * 3] < 0) break;
  }
  return [tier, selected];
}

function brushColor(r, g, b, light, tint) {
  const gray = .24 * r + .61 * g + .15 * b;
  const channel = (value, bias) => Math.min(255, Math.max(0,
    Math.round(gray + (value - gray) * 1.28 + light + bias)));
  return `rgb(${channel(r, tint + 4)} ${channel(g, tint * .24)} ${channel(b, -tint * .7 - 2)})`;
}

function newStroke(now) {
  const [tier, cell, mix] = chooseMark();
  const [cx, cy] = locationInTier(tier, cell);
  const index = sourceIndex(cx, cy);
  const colorSlot = cell * 3;
  const sampled = [pixels[index], pixels[index + 1], pixels[index + 2]];
  const [r, g, b] = mix || sampled;
  tier.colors.set(sampled, colorSlot);

  const firstCoat = tier === tiers[0];
  const radius = firstCoat ? 3 : 2;
  const sequence = ++strokeNumber;
  const rhythm = Math.sin(sequence * 2.399);
  const flow = edgeFlow(cx, cy, radius);
  // In flat areas use a slow, spatially varying direction instead of parallel rows.
  const grain = Math.atan2(Math.sin(cy / 137 + cx / 198), Math.cos(cx / 121 - cy / 216));
  const angle = flow.confidence > .16 ? flow.angle + rhythm * .14 * (1 - flow.confidence) :
    grain + rhythm * .26;
  const length = Math.min(firstCoat ? (flow.confidence > .55 ? 53 : 65) :
    flow.strength > 34 ? 37 : 57, tier.length * (.89 + .27 * (rhythm + 1) / 2));
  const diameter = Math.min(maxBrushDiameter, tier.diameter * (.88 + .22 * Math.cos(sequence * 1.7) ** 2));
  const lanes = tier === tiers[0] ? 5 : 3;
  const spacing = diameter / lanes;

  return {
    at: now,
    duration: tier === tiers[0] ? 14 : 24 + 8 * Math.abs(rhythm),
    route: brushRoute(cx + rhythm * diameter * .13, cy + Math.cos(sequence * 1.13) * diameter * .13,
      angle, length, radius, rhythm),
    spacing,
    progress: 0,
    lanes: Array.from({ length: lanes }, (_, i) => ({
      across: (i - (lanes - 1) / 2) * spacing,
      lag: .075 * (.5 + .5 * Math.sin(i * 1.7 + sequence)),
      reach: .90 + .10 * (.5 + .5 * Math.cos(i * 2.3 + sequence)),
      opacity: (firstCoat ? .98 : .74) - (firstCoat ? .046 : .095) * Math.abs(i - (lanes - 1) / 2),
      grain: sequence * .67 + i * 1.73,
      color: brushColor(r, g, b, [-9, 8, 2, 13, -4][i], mix ? 0 : 6 * Math.sin(sequence * .63)),
    })),
  };
}

function paintTo(stroke, progress) {
  for (const lane of stroke.lanes) {
    const from = Math.min(lane.reach, Math.max(0, (stroke.progress - lane.lag) / (1 - lane.lag)));
    const to = Math.min(lane.reach, Math.max(0, (progress - lane.lag) / (1 - lane.lag)));
    if (to <= from) continue;

    const segments = stroke.route.length - 1;
    const coordinate = (t, side) => {
      const index = Math.min(segments - 1, Math.floor(t * segments));
      const mix = t * segments - index;
      const [x, y, a] = stroke.route[index];
      const [nextX, nextY, nextAngle] = stroke.route[index + 1];
      const heading = a + (nextAngle - a) * mix;
      const pressure = t < .65 ? 1 + .12 * Math.sin(Math.PI * t / .65) :
        1 - .79 * (t - .65) / .35;
      const across = lane.across + side * stroke.spacing * .55 * pressure;
      return [x + (nextX - x) * mix - across * Math.sin(heading),
        y + (nextY - y) * mix + across * Math.cos(heading)];
    };
    const steps = [from];
    for (let j = Math.floor(from * segments) + 1; j < to * segments; j++) {
      steps.push(j / segments);
    }
    steps.push(to);
    brush.fillStyle = lane.color;
    for (let j = 1; j < steps.length; j++) {
      const start = steps[j - 1];
      const end = steps[j];
      const band = Math.floor(((start + end) / 2) * segments);
      const dry = .85 + .15 * Math.sin(lane.grain + band * 2.17) ** 2;
      brush.globalAlpha = lane.opacity * dry;
      brush.beginPath();
      brush.moveTo(...coordinate(start, -1));
      brush.lineTo(...coordinate(end, -1));
      brush.lineTo(...coordinate(end, 1));
      brush.lineTo(...coordinate(start, 1));
      brush.closePath();
      brush.fill();
    }
  }
  brush.globalAlpha = 1;
  stroke.progress = progress;
}

function animate(now) {
  if (now - sampledAt >= frameInterval) capture(now);
  if (pixels) {
    paintedStroke ??= newStroke(now);
    const progress = Math.min(1, (now - paintedStroke.at) / paintedStroke.duration);
    paintTo(paintedStroke, progress);
    if (progress === 1) {
      paintedStroke = newStroke(now);
    }
  }
  animation = requestAnimationFrame(animate);
}

function releaseCamera() {
  cancelAnimationFrame(animation);
  stream?.getTracks().forEach(track => track.stop());
  stream = undefined;
  video.srcObject = null;
  pixels = undefined;
  paintedStroke = undefined;
}

function stopCamera(message) {
  requestId++;
  releaseCamera();
  showStatus(message);
}

function cameraMessage(error) {
  if (error.name === 'NotAllowedError' || error.name === 'SecurityError') {
    return 'Camera access was denied. Allow it in your browser settings and try again.';
  }
  if (error.name === 'NotFoundError' || error.name === 'OverconstrainedError') {
    return 'No camera was found. Connect a camera and try again.';
  }
  return 'The camera could not start. Check whether another app is using it and try again.';
}

const cameraParams = new URLSearchParams(location.search);
const facingMode = cameraParams.get('camera') === 'user' ? 'user' : 'environment';
const deviceId = cameraParams.get('device');

async function startCamera() {
  if (!navigator.mediaDevices?.getUserMedia) {
    showStatus('Camera access requires a supported browser and a secure connection.');
    return;
  }

  const id = ++requestId;
  releaseCamera();
  showStatus();

  try {
    const input = deviceId ? { deviceId: { exact: deviceId } } : { facingMode: { ideal: facingMode } };
    const access = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { ...input, width: { ideal: 960 }, height: { ideal: 1280 } },
    });

    if (id !== requestId) {
      access.getTracks().forEach(track => track.stop());
      return;
    }

    stream = access;
    const track = access.getVideoTracks()[0];
    const facing = track.getSettings().facingMode;
    mirror = facing ? facing === 'user' : /front|selfie|facetime/i.test(track.label) || (!deviceId && facingMode === 'user');
    track.addEventListener('ended', () => {
      if (stream === access) stopCamera('The camera disconnected. Reload the page to continue.');
    }, { once: true });
    video.srcObject = access;
    await video.play();
    if (id !== requestId) return;

    sampledAt = -Infinity;
    lastSceneReset = -Infinity;
    coarseQueue = [];
    coarseIndex = 0;
    strokeNumber = 0;
    for (const tier of tiers) {
      tier.colors.fill(-1);
      tier.cursor = 0;
    }
    fillGround();
    animation = requestAnimationFrame(animate);
  } catch (error) {
    if (id === requestId) stopCamera(cameraMessage(error));
  }
}

fillGround();
startCamera();
window.addEventListener('pagehide', () => stopCamera());
window.addEventListener('pageshow', event => {
  if (event.persisted) startCamera();
});
