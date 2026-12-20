// R01 browser playback and exact R00 synthetic pixel adapter. No networking.
export const FPS = 12;
export const FRAME_MS = 1000 / FPS;
export const CAPACITY = 3;
export const MAX_PIXELS = 128 * 128;
export function request({seconds = 3, seed = 369, width = 64, height = 36} = {}) {
  if (![3, 6].includes(seconds) || !Number.isInteger(seed) || seed < 0 || seed > 0xffffffff ||
      !Number.isInteger(width) || !Number.isInteger(height) || width < 8 || width > 128 || height < 8 || height > 128 || width * height > MAX_PIXELS) {
    throw new RangeError('Unsupported synthetic request');
  }
  return Object.freeze({seconds, seed, width, height, fps: FPS, count: seconds * FPS});
}
export function rgbFrame(r, index) {
  const valid = request(r);
  if (!Number.isSafeInteger(index) || index < 0) throw new RangeError('Invalid frame index');
  const {width, height, seed, count} = valid;
  const phase = Math.floor((index % count) * 256 / count);
  const data = new Uint8Array(width * height * 3);
  for (let y = 0, n = 0; y < height; y++) for (let x = 0; x < width; x++) {
    data[n++] = (x * 7 + y * 3 + phase + seed) & 255;
    data[n++] = (x * 2 + y * 11 + phase * 2 + (seed >>> 8)) & 255;
    data[n++] = ((x ^ y) * 13 - phase + (seed >>> 16)) & 255;
  }
  return data;
}
export function ppmFrame(r, index) {
  const {width,height} = request(r);
  const header = new TextEncoder().encode(`P6\n${width} ${height}\n255\n`);
  const rgb = rgbFrame(r,index);
  const bytes = new Uint8Array(header.length+rgb.length);
  bytes.set(header); bytes.set(rgb,header.length);
  return bytes;
}
function makeSegment(options, id) {
  const spec = request(options);
  const frames = Array.from({length: spec.count}, (_, i) => rgbFrame(spec, i));
  return {id, spec, frames};
}
function timestamp(now) {
  if (!Number.isFinite(now) || now < 0) throw new RangeError('Invalid clock');
  return now;
}
export class Playback {
  #queue = [];
  #current = null;
  #frame = 0;
  #last = null;
  #remainder = 0;
  #nextId = 1;
  #loop = false;
  #state = 'empty';
  #underruns = 0;
  #completed = 0;
  enqueue(options) {
    // Admission before allocation; the current held frame counts against capacity.
    if (this.#queue.length + Number(this.#current !== null) >= CAPACITY && this.#state !== 'held') throw new RangeError('Buffer is full');
    const segment = makeSegment(options, this.#nextId);
    this.#nextId++;
    if (this.#current === null || this.#state === 'held') {
      this.#current = segment; this.#frame = 0; this.#remainder = 0;
      this.#state = 'paused'; this.#last = null;
    } else this.#queue.push(segment);
    return segment.id;
  }
  setLoop(value) {
    if (typeof value !== 'boolean') throw new TypeError('Loop must be boolean');
    this.#loop = value;
  }
  play(now) {
    timestamp(now);
    if (!this.#current || this.#state === 'held' || this.#state === 'playing') return false;
    this.#last = now; this.#state = 'playing'; return true;
  }
  pause(now) {
    timestamp(now);
    if (this.#state === 'playing') this.tick(now);
    if (this.#state === 'playing') this.#state = 'paused';
    this.#last = null;
  }
  tick(now) {
    timestamp(now);
    if (this.#state !== 'playing') return this.snapshot();
    if (now < this.#last) throw new RangeError('Monotonic clock went backwards');
    const total = this.#remainder + (now - this.#last);
    this.#last = now;
    // Convert time to integer frame steps. Tiny tolerance handles floating point at exact boundaries.
    let steps = Math.floor((total + 1e-7) / FRAME_MS);
    this.#remainder = Math.max(0, total - steps * FRAME_MS);
    while (steps > 0 && this.#state === 'playing') {
      const distance = this.#current.spec.count - this.#frame;
      if (steps < distance) { this.#frame += steps; break; }
      steps -= distance;
      this.#completed++;
      if (this.#queue.length) {
        this.#current = this.#queue.shift(); this.#frame = 0;
      } else if (this.#loop) {
        const count = this.#current.spec.count;
        this.#completed += Math.floor(steps / count);
        this.#frame = steps % count; break;
      } else {
        this.#frame = this.#current.spec.count - 1;
        this.#state = 'held'; this.#last = null; this.#remainder = 0;
        this.#underruns++;
      }
    }
    return this.snapshot();
  }
  clear() {
    this.#queue = []; this.#current = null; this.#frame = 0; this.#last = null;
    this.#remainder = 0; this.#state = 'empty'; this.#underruns = 0; this.#completed = 0;
  }
  snapshot() {
    const c = this.#current;
    return {
      state: this.#state, loop: this.#loop, frame: this.#frame, current: c ? {id:c.id,...c.spec}:null,
      queued: this.#queue.map(s => ({id:s.id,...s.spec})), capacity: CAPACITY,
      queuedSeconds: this.#queue.reduce((sum,s) => sum+s.spec.seconds,0),
      playbackSeconds: c ? this.#frame/FPS : 0,
      underruns:this.#underruns, completed:this.#completed
    };
  }
  pixels() {
    // Copy prevents any consumer from modifying the retained frame.
    return this.#current ? this.#current.frames[this.#frame].slice() : null;
  }
}
