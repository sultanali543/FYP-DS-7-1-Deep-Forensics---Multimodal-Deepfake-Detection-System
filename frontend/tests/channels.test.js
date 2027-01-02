import test from 'node:test';
import assert from 'node:assert/strict';
import { average, channelsOf, framesOf, funnelOf, sourceKind, verdictOf, voiceModelName } from '../src/lib/channels.js';
import { peaks } from '../src/lib/media.js';
import { filterSessionRecords } from '../src/lib/dashboard.js';
import { runBatch } from '../src/lib/batchQueue.js';

const image = 'data:image/jpeg;base64,AAAA';
const live = {
  id: 'a', mode: 'live', status: 'complete', source: { name: 'a.mp4' }, visual: { score: .99, verdict: 'FAKE' },
  final: { verdict: 'SUSPICIOUS', visual: { score: .2, band: 'real' }, audio: { score: null, band: 'unavailable' } },
  visual_models: { ffpp: { frame_scores: [{ frame_index: 3, timestamp: 1, score: .1 }, { frame_index: 9, timestamp: 2, score: .3 }] } },
  evidence: [{ frame_index: 9, timestamp: 2, score: .3, image_url: image, base_image_url: image }],
};

test('panels show main-model scores and never replace a missing score with the baseline', () => {
  const { picture, voice } = channelsOf(live);
  assert.equal(picture.score, .2);
  assert.equal(voice.score, null);
  assert.equal(channelsOf({ ...live, final: undefined }).picture.score, null);
  assert.deepEqual(verdictOf(live), { name: 'Suspicious', tone: 'mid' });
  assert.equal(verdictOf({ ...live, final: undefined }).name, 'No final result');
  assert.equal(average([]), null);
});

test('heatmaps join their own frame and remote images are ignored', () => {
  assert.deepEqual(framesOf(live).map((frame) => Boolean(frame.heat)), [false, true]);
  const remote = { ...live, evidence: [{ ...live.evidence[0], image_url: 'https://example.com/a.jpg' }] };
  assert.equal(framesOf(remote)[1].heat, null);
  assert.deepEqual(framesOf({ ...live, visual_models: undefined, evidence: [] }), []);
});

test('the funnel counts saved results and never grows from step to step', () => {
  const values = funnelOf([live, { ...live, id: 'b', final: { verdict: 'REAL', visual: { band: 'real' } } }, { id: 'c', mode: 'live', status: 'failed' }]).map((step) => step.value);
  assert.deepEqual(values, [3, 2, 2, 1]);
});

test('call clips can be told apart and filtered', () => {
  const call = { ...live, id: 'c', created_at: '2026-12-31T10:00:00Z', source: { name: 'call-2026-12-31-100000.mp4' } };
  assert.equal(sourceKind(call), 'Call');
  assert.equal(sourceKind({ ...live, batch_id: 'BATCH-1' }), 'Batch');
  assert.deepEqual(filterSessionRecords([live, call], { finding: 'call' }).map((record) => record.id), ['c']);
});

test('sound bars follow the loudest sample and silence gives none', () => {
  assert.deepEqual(peaks(new Float32Array([0, .5, -1, 0]), 2), [.5, 1]);
  assert.equal(peaks(new Float32Array(8), 2), null);
});

test('a batch passes on live scores and the file of each result', async () => {
  const answers = [{ id: 'j', status: 'running', progress: { step: 'picture', picture: { total: 8, scores: [.4] } } }, { id: 'j', status: 'complete' }];
  const service = { createAnalysis: async () => ({ id: 'j' }), getAnalysis: async () => answers.shift(), releaseAnalysis() {} };
  const seen = [];
  const file = { name: 'x.mp4' };
  let returned;
  await runBatch([{ id: 'x', file }], { service, sleep: async () => {}, onUpdate: (_, change) => seen.push(change.progress), onResult: (_, item) => { returned = item.file; } });
  assert.deepEqual(seen.filter(Boolean).map((progress) => progress.picture.scores), [[.4]]);
  assert.equal(returned, file);
});

test('a voice that was left out is not shown as a missing score', () => {
  const call = { ...live, source: { name: 'x.mp4', kind: 'call' }, final: { ...live.final, audio: { score: null, band: 'not_checked' } } };
  assert.equal(channelsOf(call).voice.skipped, true);
  assert.equal(channelsOf(live).voice.skipped, false);
  assert.equal(sourceKind(call), 'Call');
});

test('the voice model is named from its installed version', () => {
  assert.equal(voiceModelName('antideepfake-w2v-large-82dc2194e966'), 'Wav2Vec2');
  assert.equal(voiceModelName('rawnet2-asv19la-epoch96-11410d1cf934'), 'RawNet2');
  assert.equal(voiceModelName(undefined), 'Voice model');
});
