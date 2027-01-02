// Turns one analysis record into what the picture and voice panels show.
import { finalLabel } from './dashboard.js';

export const TONES = { REAL: 'real', SUSPICIOUS: 'mid', FAKE: 'fake' };
const NAMES = { REAL: 'Real', SUSPICIOUS: 'Suspicious', FAKE: 'Fake', Failed: 'Failed', Insufficient: 'Not enough evidence' };

export function verdictOf(record) {
  const label = finalLabel(record);
  return { name: NAMES[label] || 'No final result', tone: TONES[label] || 'none' };
}

/** Name of the installed voice model, from its version. Unknown versions get a plain name. */
export function voiceModelName(version) {
  if (String(version || '').startsWith('antideepfake-w2v')) return 'Wav2Vec2';
  return String(version || '').startsWith('rawnet2') ? 'RawNet2' : 'Voice model';
}

const usable = (value) => Number.isFinite(value) ? value : null;
export const average = (scores) => scores.length ? scores.reduce((sum, value) => sum + value, 0) / scores.length : null;

/** Main-model scores only. Demo records have a fixed sample picture score and no voice score. */
export function channelsOf(record) {
  const final = record.final || {};
  const ffpp = record.visual_models?.ffpp || {};
  const demo = record.mode === 'demo';
  return {
    picture: {
      score: demo ? usable(record.visual?.score) : usable(final.visual?.score),
      band: final.visual?.band, realBelow: final.visual?.real_below, fakeFrom: final.visual?.fake_from,
      frames: Array.isArray(ffpp.frame_scores) ? ffpp.frame_scores : [],
    },
    voice: {
      score: usable(final.audio?.score),
      skipped: final.audio?.band === 'not_checked',
      band: final.audio?.band, realBelow: final.audio?.real_below, fakeFrom: final.audio?.fake_from,
      sections: Array.isArray(record.audio?.segment_scores) ? record.audio.segment_scores : [],
    },
  };
}

/** Only inline images or paths on this server may be shown as evidence. */
export function localImage(value) {
  if (typeof value !== 'string') return null;
  if (/^data:image\/(png|jpeg|webp);base64,[a-z0-9+/=]+$/i.test(value)) return value;
  return value.startsWith('/') && !value.startsWith('//') ? value : null;
}

/** Join the frame scores with the heatmaps, which exist only for the strongest frames. */
export function framesOf(record) {
  const evidence = (Array.isArray(record.evidence) ? record.evidence : [])
    .map((item) => ({ ...item, image: localImage(item?.image_url), base: localImage(item?.base_image_url) })).filter((item) => item.image);
  const { frames } = channelsOf(record).picture;
  if (!frames.length) return evidence.map((item) => ({ timestamp: item.timestamp, score: item.score, heat: item }));
  return frames.map((frame) => ({ ...frame, heat: evidence.find((item) => item.frame_index === frame.frame_index) || null }));
}

/** How many videos get past each step, from saved results only. */
export function funnelOf(records) {
  const live = records.filter((record) => record.status === 'complete');
  return [
    { label: 'Checked', value: records.length },
    { label: 'Face found', value: live.length },
    { label: 'Picture clear', value: live.filter((record) => record.mode === 'demo' ? record.visual?.verdict === 'REAL' : record.final?.visual?.band === 'real').length },
    { label: 'Marked Real', value: live.filter((record) => finalLabel(record) === 'REAL').length },
  ];
}

export function sourceKind(record) {
  if (record.source?.kind === 'call' || /^call-\d{4}-\d\d-\d\d-\d{6}\.mp4$/.test(record.source?.name || '')) return 'Call';
  return record.batch_id ? 'Batch' : 'Single';
}
