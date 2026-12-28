// Records a short MP4 of a video call that the user has chosen to share.
export const CLIP_SECONDS = [5, 8, 10];
const FRAMES_PER_SECOND = 25;
const WAITING_FRAMES_PER_SECOND = 5;
const MAX_CLIP_WIDTH = 1280;
const MIME_TYPES = [
  'video/mp4;codecs=avc1.64002A,mp4a.40.2', 'video/mp4;codecs=avc1.64002A,opus',
  'video/mp4;codecs=avc1.42E01F,mp4a.40.2', 'video/mp4;codecs=avc1.42E01F,opus', 'video/mp4',
];

export function clipMimeType(Recorder = globalThis.MediaRecorder) {
  return MIME_TYPES.find((type) => Recorder?.isTypeSupported?.(type)) || null;
}

export function callSupport(scope = globalThis) {
  if (!scope.navigator?.mediaDevices?.getDisplayMedia) return 'This browser cannot record the screen. Open the app in Chrome or Edge on a computer.';
  if (!clipMimeType(scope.MediaRecorder)) return 'This browser cannot record MP4 video. Update Chrome or Edge, then try again.';
  return null;
}

/** Turn two corner points (fractions of the picture) into a box. Null means the box is too small to use. */
export function boxFromPoints(start, end, smallest = 0.08) {
  const clamp = (value) => Math.min(1, Math.max(0, value));
  const x = clamp(Math.min(start.x, end.x));
  const y = clamp(Math.min(start.y, end.y));
  const width = clamp(Math.max(start.x, end.x)) - x;
  const height = clamp(Math.max(start.y, end.y)) - y;
  return width < smallest || height < smallest ? null : { x, y, width, height };
}

/** Pixel area to copy, and an even output size because H.264 needs one. */
export function clipArea(box, videoWidth, videoHeight) {
  const area = box || { x: 0, y: 0, width: 1, height: 1 };
  const width = area.width * videoWidth;
  const height = area.height * videoHeight;
  const scale = Math.min(1, MAX_CLIP_WIDTH / width);
  const even = (value) => Math.max(2, Math.floor(value / 2) * 2);
  return { x: area.x * videoWidth, y: area.y * videoHeight, width, height, outputWidth: even(width * scale), outputHeight: even(height * scale) };
}

export function clipName(date = new Date()) {
  const two = (value) => String(value).padStart(2, '0');
  return `call-${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}-${two(date.getHours())}${two(date.getMinutes())}${two(date.getSeconds())}.mp4`;
}

export function shareCall(scope = globalThis) {
  const options = {
    video: { width: { max: 1920 }, height: { max: 1080 }, frameRate: { max: FRAMES_PER_SECOND } },
    // Voice filters would change the sound that the audio model scores.
    audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    systemAudio: 'include', windowAudio: 'window', selfBrowserSurface: 'exclude', surfaceSwitching: 'include',
  };
  if (scope.CaptureController?.prototype.setFocusBehavior) {
    // Stay on this page, because the next step is to mark the person.
    options.controller = new scope.CaptureController();
    options.controller.setFocusBehavior('no-focus-change');
  }
  return scope.navigator.mediaDevices.getDisplayMedia(options);
}

/** Capture at full rate only while recording, so the computer has more time for the call and the models. */
export async function setCaptureRate(stream, recording) {
  const max = recording ? FRAMES_PER_SECOND : WAITING_FRAMES_PER_SECOND;
  try { await stream.getVideoTracks()[0].applyConstraints({ width: { max: 1920 }, height: { max: 1080 }, frameRate: { max } }); }
  catch { /* The browser keeps its current rate. Recording still works. */ }
}

/**
 * Timers that keep their pace while the call is in front of this tab.
 * Browsers slow normal timers in hidden tabs, but not timers inside a worker.
 */
export function createTicker() {
  const code = 'const t={};onmessage=({data:[id,ms]})=>{clearInterval(t[id]);delete t[id];if(ms)t[id]=setInterval(()=>postMessage(id),ms)}';
  const url = URL.createObjectURL(new Blob([code], { type: 'text/javascript' }));
  const worker = new Worker(url);
  const calls = new Map();
  let next = 0;
  worker.onmessage = ({ data }) => calls.get(data)?.();
  function every(ms, call) {
    const id = ++next;
    calls.set(id, call);
    worker.postMessage([id, ms]);
    return () => { calls.delete(id); worker.postMessage([id, 0]); };
  }
  function sleep(ms, signal) {
    return new Promise((resolve, reject) => {
      if (signal?.aborted) { reject(new DOMException('Cancelled', 'AbortError')); return; }
      const cancel = () => { stop(); reject(new DOMException('Cancelled', 'AbortError')); };
      const stop = every(ms, () => { stop(); signal?.removeEventListener('abort', cancel); resolve(); });
      signal?.addEventListener('abort', cancel, { once: true });
    });
  }
  return { every, sleep, close() { worker.terminate(); URL.revokeObjectURL(url); calls.clear(); } };
}

/** Record the marked part of the shared call for a few seconds and return it as an MP4 file. */
export function recordClip({ video, box, audioTracks = [], seconds, ticker, onSecond, signal }) {
  return new Promise((resolve, reject) => {
    if (!video.videoWidth) { reject(new Error('The shared call has no picture yet. Wait a moment and try again.')); return; }
    const area = clipArea(box, video.videoWidth, video.videoHeight);
    const canvas = document.createElement('canvas');
    canvas.width = area.outputWidth;
    canvas.height = area.outputHeight;
    const context = canvas.getContext('2d', { alpha: false });
    const draw = () => context.drawImage(video, area.x, area.y, area.width, area.height, 0, 0, canvas.width, canvas.height);
    draw();
    const picture = canvas.captureStream(FRAMES_PER_SECOND);
    const stream = new MediaStream([...picture.getVideoTracks(), ...audioTracks.filter((track) => track.readyState === 'live')]);
    const recorder = new MediaRecorder(stream, { mimeType: clipMimeType(), videoBitsPerSecond: 6_000_000, audioBitsPerSecond: 160_000 });
    const parts = [];
    const started = performance.now();
    let shown = -1;
    let failure = null;
    const stopDrawing = ticker.every(1000 / FRAMES_PER_SECOND, () => {
      draw();
      const elapsed = (performance.now() - started) / 1000;
      const left = Math.max(0, Math.ceil(seconds - elapsed));
      if (left !== shown) { shown = left; onSecond?.(left); }
      if (elapsed >= seconds) end();
    });
    function end(error = null) {
      failure ||= error;
      stopDrawing();
      if (recorder.state !== 'inactive') recorder.stop();
    }
    const cancel = () => end(new DOMException('Cancelled', 'AbortError'));
    signal?.addEventListener('abort', cancel, { once: true });
    recorder.ondataavailable = ({ data }) => { if (data.size) parts.push(data); };
    recorder.onerror = () => end(new Error('The browser could not record this call. Share it again and retry.'));
    recorder.onstop = () => {
      signal?.removeEventListener('abort', cancel);
      picture.getTracks().forEach((track) => track.stop());
      if (failure) reject(failure);
      else if (!parts.length) reject(new Error('Nothing was recorded. Share the call again and retry.'));
      else resolve(new File(parts, clipName(), { type: 'video/mp4' }));
    };
    recorder.start();
  });
}
