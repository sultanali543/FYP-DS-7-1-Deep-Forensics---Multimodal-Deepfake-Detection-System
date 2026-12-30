import { useEffect, useRef, useState } from 'react';
import Icon from './Icon.jsx';
import { Button } from './UI.jsx';
import { channelsOf, framesOf, localImage } from '../lib/channels.js';
import { soundPeaks, videoThumbs } from '../lib/media.js';
import { formatDuration, scorePercent } from '../lib/utils.js';

const bandTone = (score, { realBelow = 0.3, fakeFrom = 0.65 }) => score >= fakeFrom ? 'fake' : score < realBelow ? 'real' : 'mid';

export default function ReviewPlayer({ result, file }) {
  const { voice } = channelsOf(result);
  const frames = framesOf(result);
  const strongest = frames.reduce((best, frame, index) => frame.heat?.base && (best < 0 || frame.score > frames[best].score) ? index : best, -1);
  const hasHeat = strongest >= 0;
  const [url, setUrl] = useState(null);
  const [mode, setMode] = useState(file || !hasHeat ? 'video' : 'heat');
  const [selected, setSelected] = useState(hasHeat ? strongest : 0);
  const [strength, setStrength] = useState(75);
  const [split, setSplit] = useState(50);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [length, setLength] = useState(result.source.duration || 0);
  const [thumbs, setThumbs] = useState([]);
  const [sound, setSound] = useState(null);
  const [broken, setBroken] = useState(false);
  const video = useRef(null);
  const stage = useRef(null);
  const times = frames.map((frame) => frame.timestamp).join();

  useEffect(() => {
    if (!file) return undefined;
    const next = URL.createObjectURL(file);
    const abort = new AbortController();
    setUrl(next);
    if (times) videoThumbs(next, times.split(',').map(Number), { signal: abort.signal }).then(setThumbs).catch(() => {});
    soundPeaks(file).then((levels) => { if (!abort.signal.aborted) setSound(levels); });
    return () => { abort.abort(); URL.revokeObjectURL(next); };
  }, [file, times]);

  const spectrogram = localImage(result.audio?.spectrogram_url);
  const heat = frames[selected]?.heat;
  const showImages = mode !== 'video' && heat?.base;
  const head = length ? Math.min(100, time / length * 100) : 0;

  function pick(index) {
    setSelected(index);
    if (!frames[index].heat?.base) setMode('video');
    if (video.current) { video.current.pause(); video.current.currentTime = Math.min(frames[index].timestamp, length || Infinity); }
    setTime(frames[index].timestamp);
  }
  function choose(next) {
    if (next !== 'video') { video.current?.pause(); if (!heat?.base) pick(strongest); }
    setMode(next);
  }
  function play() {
    setMode('video');
    if (video.current.paused) video.current.play().catch(() => {}); else video.current.pause();
  }

  const nothing = !file && !hasHeat;
  return <section className="glass card">
    {nothing ? <div className="drop drop-tall"><Icon name="video" size={30} /><h2>{result.status === 'failed' ? 'This video could not be checked' : result.mode === 'demo' ? 'No video is attached' : 'The video is no longer here'}</h2><p>{result.status === 'failed' ? 'Make sure the file plays, then start a new check.' : result.mode === 'demo' ? 'The demo keeps only a sample score, so there are no frames to show.' : 'Videos, heatmaps and spectrograms are not saved. Check the file again to see them.'}</p></div> : <>
      <div className="stage" ref={stage}>
        {url && <video ref={video} src={url} playsInline controls={mode === 'video'} hidden={Boolean(showImages)} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onTimeUpdate={(event) => setTime(event.currentTarget.currentTime)} onLoadedMetadata={(event) => { if (Number.isFinite(event.currentTarget.duration)) setLength(event.currentTarget.duration); }} onError={() => setBroken(true)} />}
        {broken && !showImages && <p className="stage-empty">This browser cannot play the video. The result is not affected.</p>}
        {showImages && <div className="stage-images"><img src={heat.base} alt={`Checked frame at ${heat.timestamp.toFixed(1)} seconds`} /><img src={heat.image} alt="Areas that pushed the score toward fake" style={mode === 'heat' ? { opacity: strength / 100 } : { clipPath: `inset(0 0 0 ${split}%)` }} />{mode === 'compare' && <span className="split-line" style={{ left: `${split}%` }} />}</div>}
        <p className="stage-label">{showImages ? `Frame ${selected + 1}, ${heat.timestamp.toFixed(1)} s, ${scorePercent(heat.score)}` : 'Original video'}</p>
      </div>
      <div className="player-controls">
        {url && <Button onClick={play}>{playing ? 'Pause' : 'Play'}</Button>}
        {frames.length > 1 && <><Button variant="secondary" aria-label="Previous checked frame" disabled={selected <= 0} onClick={() => pick(selected - 1)}><Icon name="previous" size={18} /></Button><Button variant="secondary" aria-label="Next checked frame" disabled={selected >= frames.length - 1} onClick={() => pick(selected + 1)}><Icon name="next" size={18} /></Button></>}
        {url && <span className="time">{formatDuration(time)} / {formatDuration(length)}</span>}
        {hasHeat && <span className="segments" role="group" aria-label="View">{[['video', 'Original'], ['heat', 'Heatmap'], ['compare', 'Compare']].filter(([id]) => id !== 'video' || url).map(([id, name]) => <button type="button" key={id} aria-pressed={mode === id} onClick={() => choose(id)}>{name}</button>)}</span>}
        {showImages && (mode === 'heat' ? <label className="slider">Strength<input type="range" min="0" max="100" value={strength} onChange={(event) => setStrength(Number(event.target.value))} /></label> : <label className="slider">Divider<input type="range" min="0" max="100" value={split} onChange={(event) => setSplit(Number(event.target.value))} /></label>)}
        <Button variant="secondary" onClick={() => stage.current.requestFullscreen?.()}>Full screen</Button>
      </div></>}
    <div className="timeline">
      {frames.length > 0 && <><span className="tone-picture">Picture</span><div className="track">{frames.map((frame, index) => <button type="button" key={index} className={frame.heat?.base ? 'hot' : ''} aria-pressed={index === selected} disabled={nothing} onClick={() => pick(index)} aria-label={`Frame ${index + 1} at ${frame.timestamp.toFixed(1)} seconds, score ${scorePercent(frame.score)}${frame.heat?.base ? ', has a heatmap' : ''}`}>{thumbs[index] && <img src={thumbs[index]} alt="" />}<span>{scorePercent(frame.score)}</span></button>)}{url && <i className="playhead" style={{ left: `${head}%` }} />}</div></>}
      {voice.sections.length > 0 && <><span className="tone-voice">Voice</span><div className="track">{voice.sections.map((score, index) => <span key={index} className={`section-score tone-${bandTone(score, voice)}`} title={`Voice section ${index + 1}`}>{scorePercent(score)}</span>)}</div></>}
      {sound && <><span className="tone-voice">Sound</span><div className="track sound" aria-label="Loudness of the video" role="img">{sound.map((level, index) => <i key={index} style={{ height: `${Math.max(3, level * 100)}%` }} />)}<i className="playhead" style={{ left: `${head}%` }} /></div></>}
      {spectrogram && <><span className="tone-voice">Pitch</span><img className="spectrogram" src={spectrogram} alt="Spectrogram of the checked voice: time from left to right, pitch from 0 to 8 kHz" /></>}
    </div>
    {hasHeat && <p className="hint">Frames with a red edge have a heatmap. Red areas pushed that frame toward fake the most. Colours are scaled inside each frame, so red can appear even when the score is low. They do not prove where a video was edited.</p>}
    {spectrogram && <p className="hint">In the pitch picture, brighter means louder. It shows the sound that was scored, not why it got that score.</p>}
  </section>;
}
