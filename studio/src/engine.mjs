// R01/R05 browser playback and exact R00 synthetic pixel adapter. No networking.
export const FPS = 12;
export const FRAME_MS = 1000 / FPS;
export const CAPACITY = 3;
export const FALLBACK_FRAMES = 3 * FPS;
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
// A bounded lighting wave over the most recent original frame. No synthetic
// segment, external source, or new permanent frame buffer is allocated.
export function fallbackFrame(anchor, width, height, phase) {
  if (!(anchor instanceof Uint8Array) || !Number.isInteger(width) || !Number.isInteger(height) ||
      width < 8 || height < 8 || width > 128 || height > 128 || width*height > MAX_PIXELS ||
      anchor.length !== width*height*3 || !Number.isSafeInteger(phase) || phase < 0) {
    throw new RangeError('Invalid fallback anchor or phase');
  }
  const i = phase % FALLBACK_FRAMES;
  if (i === 0) return anchor.slice();
  const t = 2*Math.PI*i/FALLBACK_FRAMES;
  const envelope = (1-Math.cos(t))/2;
  const result = new Uint8Array(anchor.length);
  for (let y=0,n=0;y<height;y++) for (let x=0;x<width;x++) {
    const gain = 1 + .22*envelope*Math.sin(2*Math.PI*(x/width+y/height)-t);
    for(let c=0;c<3;c++,n++) result[n]=Math.min(255,Math.max(0,Math.round(anchor[n]*gain)));
  }
  return result;
}
function timestamp(now) {
  if (!Number.isFinite(now) || now < 0 || now > Number.MAX_SAFE_INTEGER) throw new RangeError('Invalid clock');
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
  #fallbackEnabled = false;
  #fallbackActive = false;
  #fallbackPhase = 0;
  #heldPixels = null;
  #state = 'empty';
  #underruns = 0;
  #completed = 0;
  #fallbackEntries = 0;
  #fallbackSamples = 0;
  #recoveries = 0;
  #skippedSamples = 0;
  enqueue(options, now) {
    // When using continuous mode, settle elapsed time before a newly
    // available segment can enter the queue. It cannot retroactively play.
    if (this.#state === 'playing' && (this.#fallbackEnabled || this.#fallbackActive) && now === undefined)
      throw new RangeError('Continuous playback requires an arrival timestamp');
    if (now !== undefined) this.tick(now);
    if (this.#queue.length + Number(this.#current !== null) >= CAPACITY && this.#state !== 'held')
      throw new RangeError('Buffer is full');
    const segment = makeSegment(options, this.#nextId);
    this.#nextId++;
    if (this.#current === null || this.#state === 'held') {
      this.#current = segment; this.#frame = 0; this.#remainder = 0;
      this.#state = 'paused'; this.#last = null; this.#heldPixels = null;
    } else this.#queue.push(segment);
    return segment.id;
  }
  setLoop(value, now) {
    if (typeof value !== 'boolean') throw new TypeError('Loop must be boolean');
    if (this.#state === 'playing' && (this.#fallbackEnabled || this.#fallbackActive) && now === undefined)
      throw new RangeError('Continuous policy change requires a timestamp');
    if (now !== undefined) this.tick(now);
    this.#loop = value;
    if (value) this.#fallbackEnabled = false;
  }
  setFallback(value, now) {
    if (typeof value !== 'boolean') throw new TypeError('Fallback must be boolean');
    if (this.#state === 'playing' && now === undefined)
      throw new RangeError('Continuous policy change requires a timestamp');
    if (now !== undefined) this.tick(now);
    this.#fallbackEnabled = value;
    if (value) this.#loop = false;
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
  #hold() {
    this.#state='held';this.#last=null;this.#remainder=0;
  }
  #next() {
    this.#current=this.#queue.shift();this.#frame=0;this.#heldPixels=null;
  }
  tick(now) {
    timestamp(now);
    if (this.#state !== 'playing') return this.snapshot();
    if (now < this.#last) throw new RangeError('Monotonic clock went backwards');
    const total = this.#remainder + (now - this.#last);
    this.#last = now;
    let steps = Math.floor((total + 1e-7) / FRAME_MS);
    const requested = steps;
    this.#remainder = Math.max(0, total - steps * FRAME_MS);
    while (steps > 0 && this.#state === 'playing') {
      if (this.#fallbackActive) {
        if (this.#queue.length) {
          // A late segment starts at the first sample after arrival.
          this.#next(); this.#fallbackActive=false; this.#recoveries++;
          steps--; continue;
        }
        if (!this.#fallbackEnabled) {
          if (this.#loop) {
            this.#frame=0; this.#fallbackActive=false; steps--; continue;
          }
          // Hold the actual latest fallback pixels, not the earlier anchor.
          this.#heldPixels=this.pixels(); this.#fallbackActive=false; this.#hold();
          break;
        }
        this.#fallbackPhase=(this.#fallbackPhase+steps)%FALLBACK_FRAMES;
        this.#fallbackSamples+=steps; steps=0; break;
      }
      const distance = this.#current.spec.count - this.#frame;
      if (steps < distance) { this.#frame += steps; steps=0; break; }
      steps -= distance;
      this.#completed++;
      if (this.#queue.length) this.#next();
      else if (this.#loop) {
        const count = this.#current.spec.count;
        this.#completed += Math.floor(steps / count);
        this.#frame = steps % count; steps=0; break;
      } else if (this.#fallbackEnabled) {
        this.#frame=this.#current.spec.count-1;
        this.#fallbackActive=true; this.#fallbackPhase=0;
        this.#underruns++; this.#fallbackEntries++; this.#fallbackSamples++;
      } else {
        this.#frame = this.#current.spec.count - 1;
        this.#hold(); this.#underruns++;
      }
    }
    // Clock samples advanced between observations, not measured physical display drops.
    this.#skippedSamples+=Math.max(0,requested-steps-1);
    return this.snapshot();
  }
  clear() {
    this.#queue = []; this.#current = null; this.#frame = 0; this.#last = null;
    this.#remainder = 0; this.#state = 'empty'; this.#underruns = 0; this.#completed = 0;
    this.#fallbackActive=false; this.#fallbackPhase=0; this.#heldPixels=null;
    this.#fallbackEntries=0;this.#fallbackSamples=0;this.#recoveries=0;this.#skippedSamples=0;
  }
  snapshot() {
    const c = this.#current;
    return {
      state: this.#state, loop: this.#loop, frame: this.#frame, current: c ? {id:c.id,...c.spec}:null,
      queued: this.#queue.map(s => ({id:s.id,...s.spec})), capacity: CAPACITY,
      queuedSeconds: this.#queue.reduce((sum,s) => sum+s.spec.seconds,0),
      playbackSeconds: c ? this.#frame/FPS : 0,
      underruns:this.#underruns, completed:this.#completed,
      fallbackEnabled:this.#fallbackEnabled, fallbackActive:this.#fallbackActive,
      source:!c?'empty':this.#fallbackActive?'procedural-fallback':this.#heldPixels?'held-fallback':'synthetic-segment',
      fallbackPhase:this.#fallbackPhase, fallbackEntries:this.#fallbackEntries,
      fallbackSamples:this.#fallbackSamples, fallbackSeconds:this.#fallbackSamples/FPS,
      recoveries:this.#recoveries, skippedSamples:this.#skippedSamples
    };
  }
  pixels() {
    if (!this.#current) return null;
    if (this.#heldPixels) return this.#heldPixels.slice();
    const anchor=this.#current.frames[this.#frame];
    return this.#fallbackActive ? fallbackFrame(anchor,this.#current.spec.width,this.#current.spec.height,this.#fallbackPhase) : anchor.slice();
  }
}
