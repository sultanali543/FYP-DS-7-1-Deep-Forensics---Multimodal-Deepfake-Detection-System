import { useEffect, useId, useRef, useState } from 'react';
import { TONES, channelsOf, verdictOf } from '../lib/channels.js';
import { scorePercent } from '../lib/utils.js';

const quiet = () => document.hidden || matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Moves smoothly from the last shown number to the new one. */
export function useSmooth(value) {
  const [shown, setShown] = useState(() => quiet() ? value : 0);
  const now = useRef(shown);
  useEffect(() => {
    if (quiet()) { now.current = value; setShown(value); return undefined; }
    const from = now.current;
    const start = performance.now();
    let frame = requestAnimationFrame(function move(time) {
      const part = Math.min(1, Math.max(0, (time - start) / 800));
      now.current = from + (value - from) * (1 - (1 - part) ** 3);
      setShown(now.current);
      if (part < 1) frame = requestAnimationFrame(move);
    });
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return shown;
}

export function Count({ value }) { return <>{Math.round(useSmooth(value))}</>; }

/** A score ring. A missing score is written out and never drawn as zero. */
export function Ring({ value, tone, label, size = 150, empty = 'No score' }) {
  const has = Number.isFinite(value);
  const shown = useSmooth(has ? value : 0);
  return <div className={`ring tone-${tone}`} style={{ '--size': `${size}px` }}>
    <svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="52" />{has && <circle className="ring-arc" cx="60" cy="60" r="52" pathLength="100" style={{ strokeDashoffset: 100 - shown * 100 }} />}</svg>
    <div><b className={has ? '' : 'ring-empty'}>{has ? `${Math.round(shown * 100)}%` : empty}</b>{label && <small>{label}</small>}</div>
  </div>;
}

export function Bars({ scores, total, tone }) {
  return <div className={`score-bars tone-${tone}`} aria-hidden="true">{Array.from({ length: Math.max(total, scores.length) }, (_, index) => <i key={index} className={index < scores.length ? 'filled' : ''} style={{ height: index < scores.length ? `${8 + scores[index] * 92}%` : undefined }} />)}</div>;
}

export function Duo({ record }) {
  const { picture, voice } = channelsOf(record);
  return <div className="duo">{[['Picture', picture.score, 'picture'], ['Voice', voice.score, 'voice']].map(([name, score, tone]) => <div key={name} className={`tone-${tone}`} title={`${name}: ${name === 'Voice' && voice.skipped ? 'not checked' : score == null ? 'no score' : scorePercent(score)}`}><i><span style={{ width: `${(score || 0) * 100}%` }} /></i><b><span className="visually-hidden">{name} </span>{score == null ? '-' : scorePercent(score)}</b></div>)}</div>;
}

function smoothPath(points) {
  return points.map(([x, y], index) => {
    if (!index) return `M${x} ${y}`;
    const [a, b] = points[index - 1];
    const middle = (a + x) / 2;
    return `C${middle} ${b} ${middle} ${y} ${x} ${y}`;
  }).join('');
}

function Area({ values, tone, top, height }) {
  const id = useId();
  const line = smoothPath(values.map((value, index) => [index / (values.length - 1) * 300, height - 4 - value / top * (height - 16)]));
  return <g className={`tone-${tone}`}>
    <linearGradient id={id} x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="currentColor" stopOpacity=".5" /><stop offset="1" stopColor="currentColor" stopOpacity="0" /></linearGradient>
    <path d={`${line}L300 ${height}L0 ${height}Z`} fill={`url(#${id})`} /><path className="chart-line" d={line} />
  </g>;
}

export function Sparkline({ values, tone }) {
  return <svg className="chart sparkline" viewBox="0 0 300 60" preserveAspectRatio="none" aria-hidden="true"><Area values={values} tone={tone} top={Math.max(1, ...values)} height={60} /></svg>;
}

const dayName = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });

export function ActivityChart({ days }) {
  const top = Math.max(1, ...days.map((day) => day.total));
  return <><div className="activity" role="img" aria-label={`Videos checked each day: ${days.map((day) => `${dayName.format(day.date)} ${day.total}, fake ${day.fake}`).join('; ')}`}>
    <span className="activity-top">{top}</span>
    <svg className="chart" viewBox="0 0 300 100" preserveAspectRatio="none" aria-hidden="true">{[12, 54, 96].map((y) => <path key={y} className="chart-grid" d={`M0 ${y}H300`} />)}
      <Area values={days.map((day) => day.total)} tone="picture" top={top} height={100} /><Area values={days.map((day) => day.fake)} tone="fake" top={top} height={100} /></svg>
    <div className="activity-days">{days.map((day) => <span key={day.date.toISOString()} title={`${dayName.format(day.date)}: ${day.total} checked, ${day.fake} fake`} />)}</div>
  </div><div className="chart-axis">{days.filter((_, index) => index % 3 === 1).map((day) => <span key={day.date.toISOString()}>{dayName.format(day.date)}</span>)}</div></>;
}

export function Donut({ parts, total }) {
  let start = 0;
  return <div className="donut"><div className="ring" style={{ '--size': '150px' }}><svg viewBox="0 0 120 120" aria-hidden="true">{total === 0 && <circle cx="60" cy="60" r="50" />}{parts.filter((part) => part.value).map((part) => {
    const share = part.value / total * 100;
    const offset = -start;
    start += share;
    return <circle key={part.label} className={`donut-part tone-${part.tone}`} cx="60" cy="60" r="50" pathLength="100" style={{ strokeDasharray: `${share > 99 ? 100 : Math.max(0.6, share - 1.4)} 100`, strokeDashoffset: offset }} />;
  })}</svg><div><b><Count value={total} /></b><small>checks</small></div></div>
    <ul>{parts.map((part) => <li key={part.label} className={`tone-${part.tone}`}>{part.label}<b>{part.value}</b></li>)}</ul></div>;
}

export function Funnel({ steps }) {
  const id = useId();
  const top = Math.max(1, steps[0].value);
  const heights = steps.map((step) => step.value / top * 44);
  const points = [0, 1, 2, 3, 4].map((index) => [index * 75, heights[Math.min(3, index)]]);
  const upper = smoothPath(points.map(([x, height]) => [x, 50 - height]));
  const lower = smoothPath(points.map(([x, height]) => [x, 50 + height]).reverse());
  return <><div className="funnel">{steps.map((step) => <div key={step.label}><b><Count value={step.value} /></b>{step.label}</div>)}</div>
    <svg className="chart funnel-chart" viewBox="0 0 300 100" preserveAspectRatio="none" aria-hidden="true"><linearGradient id={id}><stop stopColor="#7a5cff" /><stop offset=".5" stopColor="#3d7dff" /><stop offset="1" stopColor="#3ce2a0" /></linearGradient><path d={`${upper}L${lower.slice(1)}Z`} fill={`url(#${id})`} />{[75, 150, 225].map((x) => <path key={x} className="funnel-cut" d={`M${x} 0V100`} />)}</svg></>;
}

/** Every saved check placed by its two scores, on top of the decision areas used by the backend. */
export function ScoreMap({ records, onOpen }) {
  const points = records.map((record) => ({ record, ...channelsOf(record) })).filter(({ picture, voice }) => picture.score != null && voice.score != null).slice(0, 60);
  if (!points.length) return <p className="empty-line">Checks with a picture score and a voice score will appear here.</p>;
  const { picture, voice } = points[0];
  const [realX, fakeX, realY, fakeY] = [picture.realBelow, picture.fakeFrom, voice.realBelow, voice.fakeFrom].map((value) => value * 100);
  return <><div className="score-map">
    <i className="map-mid">Suspicious</i><i className="map-real" style={{ width: `${realX}%`, height: `${realY}%` }}>Real</i><i className="map-fake" style={{ width: `${100 - fakeX}%` }}>Fake</i>
    {[0, realX, fakeX, 100].map((x) => <em key={x} className="map-x" style={{ left: `${x}%` }}>{Math.round(x)}%</em>)}{[0, realY, fakeY, 100].map((y) => <em key={y} className="map-y" style={{ bottom: `${y}%` }}>{Math.round(y)}%</em>)}
    {points.map(({ record, picture: x, voice: y }) => <button type="button" key={record.id} className={`tone-${TONES[record.final?.verdict] || 'none'}`} style={{ left: `${x.score * 100}%`, bottom: `${y.score * 100}%` }} onClick={() => onOpen(record)} title={`${record.source.name}: picture ${scorePercent(x.score)}, voice ${scorePercent(y.score)}`} aria-label={`${record.source.name}, ${verdictOf(record).name}`} />)}
  </div><p className="hint">Across: picture score. Up: voice score. Select a point to open it.</p></>;
}
