import test from 'node:test';
import assert from 'node:assert/strict';
import { boxFromPoints, callSupport, clipArea, clipMimeType, clipName, setCaptureRate, shareCall } from '../src/lib/callRecorder.js';
import { runBatch } from '../src/lib/batchQueue.js';
import { createAnalysisService } from '../src/services/analysisService.js';

test('a box can be drawn in any direction and stays inside the picture', () => {
  const box = boxFromPoints({ x: 1.4, y: 0.75 }, { x: 0.5, y: -0.2 });
  assert.deepEqual(box, { x: 0.5, y: 0, width: 0.5, height: 0.75 });
  assert.equal(boxFromPoints({ x: 0.5, y: 0.5 }, { x: 0.52, y: 0.9 }), null);
});

test('the clip copies only the marked area at an even size', () => {
  assert.deepEqual(clipArea({ x: 0.5, y: 0, width: 0.5, height: 0.75 }, 1921, 1081),
    { x: 960.5, y: 0, width: 960.5, height: 810.75, outputWidth: 960, outputHeight: 810 });
  const whole = clipArea(null, 1920, 1080);
  assert.equal(whole.outputWidth, 1280);
  assert.equal(whole.outputHeight, 720);
});

test('clip names use the local date and time', () => {
  assert.equal(clipName(new Date(2027, 0, 2, 9, 5, 7)), 'call-2027-01-02-090507.mp4');
});

test('unsupported browsers get a reason instead of a broken button', () => {
  const Recorder = { isTypeSupported: (type) => type === 'video/mp4' };
  const navigator = { mediaDevices: { getDisplayMedia() {} } };
  assert.equal(clipMimeType(Recorder), 'video/mp4');
  assert.equal(clipMimeType(undefined), null);
  assert.equal(callSupport({ navigator, MediaRecorder: Recorder }), null);
  assert.match(callSupport({ navigator: {}, MediaRecorder: Recorder }), /cannot record the screen/);
  assert.match(callSupport({ navigator, MediaRecorder: { isTypeSupported: () => false } }), /cannot record MP4/);
});

test('capture runs at full rate only while recording', async () => {
  const rates = [];
  const stream = { getVideoTracks: () => [{ applyConstraints: async ({ frameRate }) => { rates.push(frameRate.max); } }] };
  await setCaptureRate(stream, true);
  await setCaptureRate(stream, false);
  assert.deepEqual(rates, [25, 5]);
  await setCaptureRate({ getVideoTracks: () => [{ applyConstraints: async () => { throw new Error('no'); } }] }, true);
});

test('polling uses the timer it is given', async () => {
  const waits = [];
  const answers = [{ id: 'a', status: 'running' }, { id: 'a', status: 'complete' }];
  const service = { createAnalysis: async () => ({ id: 'a', status: 'queued' }), getAnalysis: async () => answers.shift(), releaseAnalysis() {} };
  let record;
  await runBatch([{ id: 'x', file: {} }], { service, concurrency: 1, pollDelay: 700, sleep: async (ms) => { waits.push(ms); }, onUpdate() {}, onResult: (value) => { record = value; } });
  assert.equal(record.status, 'complete');
  assert.ok(waits.length > 0 && waits.every((ms) => ms === 700));
});

test('warming up never fails an analysis and never runs in demo mode', async () => {
  const calls = [];
  const fetcher = async (url, options) => { calls.push([url, options.method]); return new Response('{"status":"warming"}', { status: 202, headers: { 'content-type': 'application/json' } }); };
  assert.equal(await createAnalysisService({ useMocks: false, baseUrl: 'http://x', fetcher }).warmUp(), true);
  assert.deepEqual(calls, [['http://x/api/warmup', 'POST']]);
  assert.equal(await createAnalysisService({ useMocks: false, baseUrl: 'http://x', fetcher: async () => { throw new Error('down'); } }).warmUp(), false);
  assert.equal(await createAnalysisService({ useMocks: true, fetcher: async () => assert.fail('demo must not call the backend') }).warmUp(), false);
});

test('a call clip is sent as a call, without sound', async () => {
  let options;
  await shareCall({ navigator: { mediaDevices: { getDisplayMedia: (value) => { options = value; } } } });
  assert.equal(options.audio, false);
  const kinds = [];
  const fetcher = async (_, { body }) => { kinds.push(body.get('kind')); return new Response('{"id":"a","status":"queued"}', { status: 202 }); };
  const service = createAnalysisService({ useMocks: false, baseUrl: 'http://x', fetcher });
  await service.createAnalysis(new Blob(['x']), { kind: 'call' });
  await service.createAnalysis(new Blob(['x']), { kind: 'upload' });
  assert.deepEqual(kinds, ['call', null]);
});
