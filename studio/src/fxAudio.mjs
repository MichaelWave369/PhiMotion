import {audioLevels} from './fx.mjs';
export const MAX_AUDIO_BYTES=64*1024*1024;
export const SILENCE=Object.freeze({rms:0,bass:0,mid:0,treble:0});
export function validAudio(file){
  return file&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=MAX_AUDIO_BYTES&&/\.(wav|mp3|ogg|m4a|flac|aac|webm)$/i.test(file.name);
}
// One explicitly chosen local audio object. No getUserMedia, display capture
// or audio fetch; selecting does not create AudioContext or start playback.
export class LocalAudio{
  constructor(file){
    if(!validAudio(file))throw Error('Choose a local audio file of at most 64 MiB');
    this.url=URL.createObjectURL(file);this.media=new Audio();
    this.media.preload='metadata';this.media.src=this.url;this.closed=false;this.epoch=0;
  }
  async play(){
    if(this.closed)throw Error('Audio already released');
    const epoch=++this.epoch;
    if(!this.context){
      const C=globalThis.AudioContext??globalThis.webkitAudioContext;
      if(!C)throw Error('Web Audio unavailable');
      this.context=new C();this.source=this.context.createMediaElementSource(this.media);
      this.analyser=this.context.createAnalyser();this.analyser.fftSize=1024;
      this.analyser.smoothingTimeConstant=.7;
      this.gain=this.context.createGain();this.gain.gain.value=.35;
      this.source.connect(this.analyser);this.analyser.connect(this.gain);this.gain.connect(this.context.destination);
      this.time=new Uint8Array(this.analyser.fftSize);this.freq=new Uint8Array(this.analyser.frequencyBinCount);
    }
    await this.context.resume();
    if(this.closed||epoch!==this.epoch)return false;
    await this.media.play();
    if(this.closed||epoch!==this.epoch){this.media.pause();return false;}
    return true;
  }
  pause(){this.epoch++;this.media.pause();}
  sample(){
    if(this.closed||!this.analyser||this.media.paused||this.media.ended||this.context.state!=='running')return SILENCE;
    this.analyser.getByteTimeDomainData(this.time);this.analyser.getByteFrequencyData(this.freq);
    return audioLevels(this.time,this.freq,this.context.sampleRate);
  }
  dispose(){
    if(this.closed)return;this.closed=true;this.pause();
    this.media.removeAttribute('src');this.media.load();URL.revokeObjectURL(this.url);
    this.source?.disconnect();this.analyser?.disconnect();this.gain?.disconnect();
    this.context?.close().catch(()=>{});
  }
}
