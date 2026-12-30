// Reads small previews from a video the user selected. Everything stays in this browser tab.
function once(target, name, signal) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => finish(new Error('The video did not respond.')), 8000);
    const done = () => finish();
    const fail = () => finish(new Error('The video could not be read.'));
    function finish(error) {
      clearTimeout(timer);
      target.removeEventListener(name, done); target.removeEventListener('error', fail); signal?.removeEventListener('abort', fail);
      if (error) reject(error); else resolve();
    }
    target.addEventListener(name, done); target.addEventListener('error', fail); signal?.addEventListener('abort', fail);
  });
}

/** Small pictures of the video at the given seconds. */
export async function videoThumbs(url, seconds, { width = 160, signal } = {}) {
  const video = document.createElement('video');
  video.muted = true; video.preload = 'auto'; video.src = url;
  try {
    await once(video, 'loadeddata', signal);
    const canvas = document.createElement('canvas');
    canvas.width = width; canvas.height = Math.round(width * 9 / 16);
    const context = canvas.getContext('2d');
    const scale = Math.max(canvas.width / video.videoWidth, canvas.height / video.videoHeight);
    const [w, h] = [video.videoWidth * scale, video.videoHeight * scale];
    const thumbs = [];
    for (const second of seconds) {
      const seeked = once(video, 'seeked', signal);
      video.currentTime = Math.min(second, Math.max(0, video.duration - 0.05));
      await seeked;
      context.drawImage(video, (canvas.width - w) / 2, (canvas.height - h) / 2, w, h);
      thumbs.push(canvas.toDataURL('image/jpeg', 0.7));
    }
    return thumbs;
  } finally { video.removeAttribute('src'); video.load(); }
}

/** Peak loudness for each bar, from 0 to 1. Returns null when the video has no readable sound. */
export function peaks(samples, bars) {
  const size = samples.length / bars;
  const levels = Array.from({ length: bars }, (_, index) => {
    let top = 0;
    for (let i = Math.floor(index * size); i < Math.floor((index + 1) * size); i += 1) top = Math.max(top, Math.abs(samples[i]));
    return top;
  });
  const highest = Math.max(...levels);
  return highest > 0 ? levels.map((level) => level / highest) : null;
}

export async function soundPeaks(file, bars = 180) {
  try {
    const context = new OfflineAudioContext(1, 1, 16000);
    const sound = await context.decodeAudioData(await file.arrayBuffer());
    return peaks(sound.getChannelData(0), bars);
  } catch { return null; }
}
