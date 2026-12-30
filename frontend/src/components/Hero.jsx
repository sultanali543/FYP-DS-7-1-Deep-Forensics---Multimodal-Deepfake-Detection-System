import { useEffect, useRef } from 'react';
import { Bars, Ring } from './Charts.jsx';
import { Button } from './UI.jsx';
import { drawScene } from '../lib/scene.js';
import { channelsOf, framesOf, verdictOf } from '../lib/channels.js';
import { formatDate, scorePercent } from '../lib/utils.js';

function Illustration() {
  const canvas = useRef(null);
  useEffect(() => {
    drawScene(canvas.current, 5);
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    let last = 0;
    let frame = requestAnimationFrame(function tick(time) {
      if (time - last > 40 && canvas.current.getBoundingClientRect().bottom > 0) { last = time; drawScene(canvas.current, time / 1000); }
      frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
  }, []);
  return <canvas ref={canvas} width="1280" height="720" role="img" aria-label="Illustration of a face being scanned" />;
}

/** Shows the newest check. Its picture exists only while this tab still holds the images. */
export default function Hero({ latest, images, waiting, total, onSingle, onReview, onOpen }) {
  const hero = useRef(null);
  const strongest = images ? framesOf(images).filter((frame) => frame.heat?.base).sort((a, b) => b.score - a.score)[0] : null;
  const channels = latest && channelsOf(latest);
  const verdict = latest && verdictOf(latest);
  function tilt(event) {
    if (event.pointerType !== 'mouse' || innerWidth <= 900 || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const area = hero.current.getBoundingClientRect();
    hero.current.style.setProperty('--tilt-x', (event.clientX - area.left) / area.width - 0.5);
    hero.current.style.setProperty('--tilt-y', (event.clientY - area.top) / area.height - 0.5);
  }
  return <section className="hero glass" ref={hero} onPointerMove={tilt}>
    {strongest ? <div className="hero-picture"><img src={strongest.heat.base} alt="Frame from the newest check" /><img src={strongest.heat.image} alt="" /><span className="scan-line" /></div> : <Illustration />}
    <div className="hero-title"><h1>{!total ? 'Check your first video' : waiting ? `${waiting} video${waiting === 1 ? ' needs' : 's need'} review` : 'Nothing is waiting for review'}</h1>
      <p>{!total ? 'Add a recorded call and see the picture and voice evidence.' : waiting ? 'The models could not clear these. Open one and look at the evidence.' : 'No saved check is marked Suspicious.'}</p>
      <div className="row"><Button onClick={onSingle}>Check a video</Button>{waiting > 0 && <Button variant="secondary" onClick={onReview}>Review them</Button>}</div></div>
    {latest && <>
      <div className="hero-voice glass"><div className="card-head"><h2 className="tone-voice">Voice sections</h2><b>{channels.voice.score == null ? 'No score' : scorePercent(channels.voice.score)}</b></div>{channels.voice.sections.length ? <Bars scores={channels.voice.sections} total={channels.voice.sections.length} tone="voice" /> : <p className="hint">No voice score was saved for this check.</p>}</div>
      <div className="hero-ring glass"><Ring value={channels.picture.score} tone="picture" label="Picture score" size={138} /></div>
      <div className="hero-latest glass"><p className="hint">Newest check, {formatDate(latest.created_at)}</p><b className={`verdict tone-${verdict.tone}`}>{verdict.name}</b><p className="file-name">{latest.source.name}</p><Button variant="secondary" onClick={() => onOpen(latest)}>Open the evidence</Button></div>
    </>}
    {!strongest && <span className="hero-note">Illustration</span>}
  </section>;
}
