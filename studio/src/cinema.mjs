// Explicit local blob queue, no playback or inference authority.
export const MEDIA_CAPACITY=3;
export const MAX_CLIP_BYTES=64*1024*1024;
export function validMp4Prefix(prefix){
  return prefix instanceof Uint8Array && prefix.length>=12 &&
      String.fromCharCode(...prefix.slice(4,8))==='ftyp';
}
export class LocalClipQueue {
  #items=[];
  #next=1;
  add(name,url,bytes){
    if(typeof name!=='string'||!name.toLowerCase().endsWith('.mp4')||
        typeof url!=='string'||!url.startsWith('blob:')||
        !Number.isSafeInteger(bytes)||bytes<12||bytes>MAX_CLIP_BYTES)
      throw new RangeError('Choose a local MP4 of at most 64 MiB.');
    if(this.#items.length>=MEDIA_CAPACITY)throw new RangeError('Cinema queue is full');
    if(this.#items.some(x=>x.url===url))throw new RangeError('Duplicate blob URL');
    const item=Object.freeze({id:this.#next++,name,url,bytes});
    this.#items.push(item);
    return item;
  }
  current(){return this.#items[0]??null;}
  retire(id){
    if(this.current()?.id!==id)return null;
    return this.#items.shift();
  }
  clear(){const old=this.#items;this.#items=[];return old;}
  snapshot(){return {current:this.current(),items:this.#items.slice(),capacity:MEDIA_CAPACITY,
    bytes:this.#items.reduce((sum,item)=>sum+item.bytes,0)};}
}
