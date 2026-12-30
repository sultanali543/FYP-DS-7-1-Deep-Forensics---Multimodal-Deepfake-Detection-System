import { useEffect, useRef, useState } from 'react';
import Icon from '../components/Icon.jsx';
import { Duo, Ring } from '../components/Charts.jsx';
import { Button, Card, Notice, PageHeading, Tag } from '../components/UI.jsx';
import { ScenarioSelect } from './UploadPage.jsx';
import { formatSize, validateVideo } from '../lib/utils.js';
import { average, verdictOf } from '../lib/channels.js';
import { runBatch } from '../lib/batchQueue.js';
import { analysisService } from '../services/analysisService.js';

const MAX_BATCH = 10;
const labels = { ready: 'Ready', waiting: 'Waiting for a slot', uploading: 'Uploading', queued: 'In the queue', running: 'Checking', failed: 'Failed' };

export default function BatchPage({ isDemo, health, incomingFiles, onIncomingHandled, onRecord, onOpen, onExport, onProgress }) {
  const input = useRef(null);
  const controller = useRef(null);
  const [rows, setRows] = useState([]);
  const [running, setRunning] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [scenario, setScenario] = useState('fake');
  const [message, setMessage] = useState('');

  useEffect(() => () => controller.current?.abort(), []);
  useEffect(() => { onProgress(running ? `${rows.filter((row) => row.result || row.status === 'failed').length}/${rows.filter((row) => row.status !== 'rejected').length}` : ''); }, [running, rows, onProgress]);
  useEffect(() => { if (incomingFiles?.length) { addFiles(incomingFiles); onIncomingHandled(); } }, [incomingFiles]);

  function addFiles(files) {
    const selected = Array.from(files || []);
    if (!selected.length) return;
    if (running) { setMessage('Wait for the current batch to finish before adding more videos.'); return; }
    setRows((current) => {
      const keys = new Set(current.map((row) => `${row.file.name}:${row.file.size}:${row.file.lastModified}`));
      const added = [];
      for (const file of selected) {
        if (current.length + added.length >= MAX_BATCH) break;
        const key = `${file.name}:${file.size}:${file.lastModified}`;
        if (keys.has(key)) continue;
        keys.add(key);
        const error = validateVideo(file);
        added.push({ id: crypto.randomUUID(), file, status: error ? 'rejected' : 'ready', error, result: null });
      }
      return [...current, ...added];
    });
    setMessage(selected.length + rows.length > MAX_BATCH ? `A batch can contain up to ${MAX_BATCH} videos.` : '');
  }

  async function start() {
    if (running || (!isDemo && !health?.ready)) return;
    const items = rows.filter((row) => row.status === 'ready');
    if (!items.length) return;
    const abort = new AbortController();
    const batchId = `BATCH-${crypto.randomUUID().replace(/-/g, '').slice(0, 12)}`;
    controller.current = abort;
    setRunning(true);
    setMessage('');
    try {
      await runBatch(items, {
        service: analysisService, scenario, batchId, signal: abort.signal,
        onUpdate: (id, patch) => setRows((current) => current.map((row) => row.id === id ? { ...row, ...patch } : row)),
        onResult: (record, item) => onRecord(record, item.file),
      });
    } finally {
      controller.current = null;
      setRunning(false);
    }
  }

  const readyCount = rows.filter((row) => row.status === 'ready').length;
  const doneCount = rows.filter((row) => row.result || row.status === 'failed').length;
  const usable = rows.filter((row) => row.status !== 'rejected').length;
  const results = rows.filter((row) => row.result).map((row) => row.result);
  return <div className="page">
    <PageHeading title="Batch analysis" action={<>{isDemo && <ScenarioSelect {...{ scenario, setScenario }} disabled={running} />}<Button variant="secondary" onClick={() => onExport(results)} disabled={!results.length}>Export JSON</Button><Button variant="secondary" onClick={() => setRows([])} disabled={running || !rows.length}>Clear list</Button><Button onClick={start} disabled={!readyCount || running || (!isDemo && !health?.ready)}>{running ? 'Batch running' : 'Start batch'}</Button></>}>Up to {MAX_BATCH} videos, checked one at a time.</PageHeading>
    {isDemo && <Notice tone="amber">Demo mode. Every video gets the same sample result, and no model runs.</Notice>}
    {!isDemo && !health?.ready && <Notice tone="amber">{health?.reason || 'Connecting to the local models'}</Notice>}
    <div className="grid two batch-grid">
      <Card title="Queue">{rows.length === 0 ? <p className="empty-line">No videos yet. Add MP4 files to prepare the batch.</p> : <div className="queue">{rows.map((row) => { const verdict = row.result && verdictOf(row.result); return <div className="queue-row" key={row.id}>
        <span className="queue-name">{row.result ? <button type="button" className="row-link" onClick={() => onOpen(row.result)}>{row.file.name}</button> : <strong>{row.file.name}</strong>}<small>{formatSize(row.file.size)}{Number.isFinite(row.result?.elapsed_seconds) && `, checked in ${row.result.elapsed_seconds} s`}</small>{row.error && <em>{row.error}</em>}</span>
        {verdict ? <Tag tone={verdict.tone}>{verdict.name}</Tag> : row.status === 'rejected' ? <Tag tone="fake">Not accepted</Tag> : <Tag tone={row.status === 'running' ? 'picture' : 'none'}>{labels[row.status] || row.status}</Tag>}
        {row.result ? <Duo record={row.result} /> : row.progress ? <Duo record={{ final: { visual: { score: average(row.progress.picture?.scores || []) }, audio: { score: average(row.progress.voice?.scores || []) } } }} /> : <span />}
        {!running && ['ready', 'rejected'].includes(row.status) ? <button type="button" className="icon-button" aria-label={`Remove ${row.file.name}`} onClick={() => setRows((current) => current.filter((item) => item.id !== row.id))}><Icon name="close" size={17} /></button> : <span />}
      </div>; })}</div>}</Card>
      <div className="stack">
        <Card title="Progress" className="final"><Ring value={usable ? doneCount / usable : 0} tone="picture" label={`${doneCount} of ${usable} finished`} size={170} /></Card>
        <Card className={rows.length ? '' : 'batch-drop'}><input ref={input} className="visually-hidden" type="file" accept="video/mp4,.mp4" multiple aria-label="Choose several MP4 videos" onChange={(event) => { addFiles(event.target.files); event.target.value = ''; }} />
          <div className={`drop ${dragging ? 'dragging' : ''}`} onDragOver={(event) => event.preventDefault()} onDragEnter={(event) => { event.preventDefault(); setDragging(true); }} onDragLeave={(event) => { event.preventDefault(); setDragging(false); }} onDrop={(event) => { event.preventDefault(); setDragging(false); addFiles(event.dataTransfer.files); }}><Icon name="upload" size={28} /><h2>Drop videos here</h2><p>MP4, up to 50 MB each</p><Button variant="secondary" onClick={() => input.current?.click()} disabled={running}>Choose videos</Button></div>
          {message && <p className="field-error" role="alert">{message}</p>}</Card>
      </div>
    </div>
    <p className="hint">{isDemo ? 'Videos stay in this browser in demo mode.' : 'Uploaded copies are deleted after each check, and your own files are not changed. Reloading the page clears this queue, but finished results stay in Video sessions.'}</p>
  </div>;
}
