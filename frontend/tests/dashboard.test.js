import test from 'node:test';
import assert from 'node:assert/strict';
import { audioLabel, batchSummaries, filterSessionRecords, finalLabel, recentActivity, sessionMetrics, visualLabel } from '../src/lib/dashboard.js';

const record = (id, verdict, audioVerdict, created_at, status = 'complete') => ({
  id, status, created_at, source: { name: `${id}.mp4` },
  visual: verdict ? { verdict, score: verdict === 'FAKE' ? .88 : .12 } : null,
  audio: audioVerdict ? { status: 'complete', verdict: audioVerdict, score: .7 } : { status: 'unavailable' },
});

test('dashboard counts only measured labels and flags cross-modal disagreement separately', () => {
  const records = [
    record('real', 'REAL', 'REAL', '2026-12-02T10:00:00Z'),
    record('fake', 'FAKE', 'REAL', '2026-12-02T09:00:00Z'),
    record('borderline', 'SUSPICIOUS', null, '2026-12-02T08:00:00Z'),
    record('error', null, null, '2026-12-02T07:00:00Z', 'failed'),
  ];
  assert.deepEqual(sessionMetrics(records), { total: 4, real: 1, fake: 1, review: 2, audio: 2, disagreements: 1 });
  assert.equal(visualLabel(records[3]), 'Failed');
  assert.equal(audioLabel(records[2]), 'Unavailable');
});

test('session register filters full records and sorts by selected column', () => {
  const records = [record('alpha', 'REAL', null, '2026-12-01T10:00:00Z'), record('beta', 'FAKE', 'FAKE', '2026-12-02T10:00:00Z')];
  assert.deepEqual(filterSessionRecords(records, { finding: 'fake' }).map((item) => item.id), ['beta']);
  assert.deepEqual(filterSessionRecords(records, { query: 'ALPHA' }).map((item) => item.id), ['alpha']);
  assert.deepEqual(filterSessionRecords(records, { sort: 'score' }).map((item) => item.id), ['beta', 'alpha']);
  assert.deepEqual(filterSessionRecords(records, { sort: 'name' }).map((item) => item.id), ['alpha', 'beta']);
});

test('activity buckets actual results by local calendar day', () => {
  const records = [record('old', 'REAL', null, '2026-11-30T10:00:00Z'), record('today', 'FAKE', null, '2026-12-02T10:00:00Z')];
  const days = recentActivity(records, 3, new Date(2026, 11, 2, 16));
  assert.deepEqual(days.map((day) => day.total), [1, 0, 1]);
  assert.deepEqual(days.map((day) => day.fake), [0, 0, 1]);
});

test('batch summaries keep each batch separate from single analyses', () => {
  const first = record('one', 'REAL', null, '2026-12-01T10:00:00Z');
  const second = record('two', 'FAKE', null, '2026-12-01T11:00:00Z');
  const single = record('single', 'REAL', null, '2026-12-02T10:00:00Z');
  first.batch_id = second.batch_id = 'BATCH-abcdef012345';
  const batches = batchSummaries([single, first, second]);
  assert.equal(batches.length, 1);
  assert.equal(batches[0].metrics.total, 2);
  assert.equal(batches[0].metrics.real, 1);
  assert.equal(batches[0].metrics.fake, 1);
});

test('final result comes from the main-model decision, not the baseline', () => {
  const live = { ...record('live', 'FAKE', 'REAL', '2026-12-25T10:00:00Z'), mode: 'live' };
  assert.equal(finalLabel(live), 'No final');
  const decided = { ...live, final: { verdict: 'REAL', visual: { score: .1 }, audio: { score: .1 } } };
  assert.equal(finalLabel(decided), 'REAL');
  assert.deepEqual(filterSessionRecords([decided], { finding: 'fake' }), []);
  assert.deepEqual(sessionMetrics([decided]), { total: 1, real: 1, fake: 0, review: 0, audio: 1, disagreements: 0 });
});
