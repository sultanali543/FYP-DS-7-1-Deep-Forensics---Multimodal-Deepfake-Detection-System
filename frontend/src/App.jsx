import { useCallback, useEffect, useRef, useState } from 'react';
import AppLayout from './components/AppLayout.jsx';
import QuickSearch from './components/QuickSearch.jsx';
import { Button, Modal, Notice } from './components/UI.jsx';
import ReportView from './components/ReportView.jsx';
import UploadPage from './pages/UploadPage.jsx';
import ProcessingPage from './pages/ProcessingPage.jsx';
import ResultsPage from './pages/ResultsPage.jsx';
import HistoryPage from './pages/HistoryPage.jsx';
import OverviewPage from './pages/OverviewPage.jsx';
import BatchPage from './pages/BatchPage.jsx';
import CallPage from './pages/CallPage.jsx';
import { analysisService } from './services/analysisService.js';
import { exportRecord, readHistory, writeHistory, validateVideo, validateLiveMetadata } from './lib/utils.js';
import WorkflowGuide from './components/WorkflowGuide.jsx';
import { verdictOf } from './lib/channels.js';

const TITLES = { overview: 'Dashboard', upload: 'Single analysis', batch: 'Batch analysis', call: 'Call analysis', history: 'Video sessions', processing: 'Checking the video', results: 'Result' };
const MAX_KEPT = 30;

function saveDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url; link.download = filename;
  document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function App() {
  const [view, setView] = useState('overview');
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [source, setSource] = useState(null);
  const [ready, setReady] = useState(false);
  const [fileError, setFileError] = useState(null);
  const [fingerprint, setFingerprint] = useState({ status: 'idle', value: null });
  const [scenario, setScenario] = useState('fake');
  const [active, setActive] = useState(null);
  const [progress, setProgress] = useState(null);
  const [result, setResult] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [appError, setAppError] = useState(null);
  const [health, setHealth] = useState(null);
  const [history, setHistory] = useState(() => { try { return analysisService.isDemo ? readHistory(window.sessionStorage) : []; } catch { return []; } });
  const [historyLoading, setHistoryLoading] = useState(!analysisService.isDemo);
  const [historyError, setHistoryError] = useState(null);
  const [historyStart, setHistoryStart] = useState({ query: '', finding: 'all' });
  const [batchProgress, setBatchProgress] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);
  const [finished, setFinished] = useState(null);
  const [returnView, setReturnView] = useState(null); // the page a result was opened from
  const [incomingBatchFiles, setIncomingBatchFiles] = useState(null);
  const startController = useRef(null);
  const reportController = useRef(null);
  const fileRef = useRef(file);
  fileRef.current = file;
  const viewRef = useRef(view);
  viewRef.current = view;
  // Videos, heatmaps and spectrograms of this tab's own checks. They live in memory only.
  const kept = useRef(new Map());
  const keep = useCallback((record, media) => {
    kept.current.delete(record.id);
    kept.current.set(record.id, { record, file: media || null });
    while (kept.current.size > MAX_KEPT) kept.current.delete(kept.current.keys().next().value);
  }, []);
  const forget = useCallback((ids) => { ids.forEach((id) => kept.current.delete(id)); }, []);

  useEffect(() => {
    if (analysisService.isDemo) return;
    const controller = new AbortController();
    let timer;
    async function checkHealth() {
      try {
        const state = await analysisService.getHealth({ signal: controller.signal });
        if (!controller.signal.aborted) setHealth(state);
      } catch (error) {
        if (!controller.signal.aborted) setHealth({ ready: false, reason: error.message });
      }
      if (!controller.signal.aborted) timer = setTimeout(checkHealth, 15000);
    }
    checkHealth();
    return () => { controller.abort(); clearTimeout(timer); };
  }, []);

  const refreshHistory = useCallback(async (signal) => {
    if (analysisService.isDemo) return;
    try {
      const records = await analysisService.getHistory({ signal });
      if (!signal?.aborted) { setHistory(records); setHistoryError(null); }
    } catch (error) {
      if (!signal?.aborted) setHistoryError(error.message);
    } finally {
      if (!signal?.aborted) setHistoryLoading(false);
    }
  }, []);
  useEffect(() => {
    if (analysisService.isDemo) return;
    const controller = new AbortController();
    refreshHistory(controller.signal);
    const timer = setInterval(() => refreshHistory(controller.signal), 20000);
    return () => { controller.abort(); clearInterval(timer); };
  }, [refreshHistory]);

  useEffect(() => {
    if (!file) { setPreviewUrl(null); return; }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  useEffect(() => {
    if (!file) { setFingerprint({ status: 'idle', value: null }); return; }
    let cancelled = false;
    setFingerprint({ status: 'working', value: null });
    if (!globalThis.crypto?.subtle) { setFingerprint({ status: 'unavailable', value: null }); return; }
    file.arrayBuffer().then((bytes) => crypto.subtle.digest('SHA-256', bytes)).then((digest) => {
      if (!cancelled) setFingerprint({ status: 'complete', value: Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('') });
    }).catch(() => { if (!cancelled) setFingerprint({ status: 'unavailable', value: null }); });
    return () => { cancelled = true; };
  }, [file]);

  useEffect(() => { if (analysisService.isDemo) { try { writeHistory(window.sessionStorage, history); } catch { /* The current session still works when storage is unavailable. */ } } }, [history]);
  useEffect(() => () => { startController.current?.abort(); reportController.current?.abort(); }, []);
  useEffect(() => {
    document.title = `${TITLES[view]} · Deep Forensics`;
    window.scrollTo(0, 0);
    document.getElementById('main-content')?.focus({ preventScroll: true });
  }, [view]);

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    let timer;
    let stopped = false;
    function finish(data) {
      const record = { ...data, source: data.source || active.source, created_at: data.created_at || active.created_at };
      addRecord(record, active.file);
      setActive(null);
      if (viewRef.current === 'processing') { setResult(record); setReturnView(null); setView('results'); }
      else setFinished(record);
    }
    async function poll() {
      try {
        const data = await analysisService.getAnalysis(active.id, { signal: controller.signal });
        if (stopped) return;
        setProgress(data);
        if (['complete', 'failed', 'insufficient_evidence'].includes(data.status)) finish(data);
        else timer = setTimeout(poll, 400);
      } catch (error) {
        if (stopped || error.name === 'AbortError') return;
        finish({ id: active.id, status: 'failed', mode: analysisService.isDemo ? 'demo' : 'live', scope: 'visual_only', error: error.message, audio: { status: 'not_implemented', score: null }, evidence: [] });
      }
    }
    poll();
    return () => { stopped = true; clearTimeout(timer); controller.abort(); analysisService.releaseAnalysis(active.id); };
  }, [active]);

  function resetUpload() {
    startController.current?.abort();
    setSubmitting(false); setActive(null); setProgress(null); setResult(null); setReturnView(null); setAppError(null); setFile(null); setSource(null); setReady(false); setFileError(null); setView('upload');
  }

  function selectFile(nextFile) {
    const error = validateVideo(nextFile);
    setReady(false); setSource(null); setFileError(error); setResult(null);
    setFile(error ? null : nextFile);
    if (!error) analysisService.warmUp(); // loads the models while the user looks at the preview
  }

  const invalidatePreview = useCallback((message) => { setReady(false); setFileError(message); }, []);

  async function startAnalysis(example = false) {
    if (submitting || active) return;
    if (!analysisService.isDemo && !health?.ready) return;
    if (!example && (!file || !ready || fileError)) return;
    const selectedSource = example ? { kind: 'example', name: 'Example verification session', size: null, duration: null } : { kind: 'upload', name: file.name, size: file.size, duration: source.duration, width: source.width, height: source.height };
    const selectedFile = file;
    if (example) { setFile(null); setSource(null); setReady(false); setFileError(null); }
    const controller = new AbortController();
    startController.current = controller;
    setSubmitting(true); setAppError(null);
    try {
      const created = await analysisService.createAnalysis(example ? null : selectedFile, { scenario, source: selectedSource, signal: controller.signal });
      if (controller.signal.aborted) return;
      setActive({ id: created.id, source: selectedSource, file: example ? null : selectedFile, created_at: new Date().toISOString() });
      setProgress({ stage: 'queued' }); setResult(null); setView('processing');
    } catch (error) { if (error.name !== 'AbortError') setAppError(error.message); }
    finally { if (startController.current === controller) { setSubmitting(false); startController.current = null; } }
  }

  function navigate(nextView, query = '', finding = 'all') {
    setSearchOpen(false);
    if (nextView === 'history') setHistoryStart({ query, finding });
    if (nextView === 'upload' && active) setView('processing');
    else if (nextView === 'upload') resetUpload();
    else { setAppError(null); setView(nextView); }
  }

  function openRecord(record, from = null) {
    // Saved results have no images, so prefer the copy this tab still holds.
    setSearchOpen(false); setFinished(null); setAppError(null);
    setResult(kept.current.get(record.id)?.record || record); setReturnView(from); setView('results');
  }

  async function downloadBackendReport(id = result?.id) {
    if (downloading || !id) return;
    const controller = new AbortController(); reportController.current = controller;
    setDownloading(true); setAppError(null);
    try { const blob = await analysisService.downloadReport(id, { signal: controller.signal }); saveDownload(blob, `${id}-report.pdf`); }
    catch (error) { if (error.name !== 'AbortError') setAppError(error.message); }
    finally { setDownloading(false); reportController.current = null; }
  }

  function retryAnalysis() {
    if (returnView) setView(returnView);
    else if (result?.source.kind === 'example') startAnalysis(true);
    else if (file && ready && kept.current.get(result.id)?.file === file) startAnalysis(false);
    else navigate('upload');
  }

  function addRecord(record, media) {
    keep(record, media);
    setHistory((old) => {
      const updated = [record, ...old.filter((entry) => entry.id !== record.id)];
      return analysisService.isDemo ? updated.slice(0, 20) : updated;
    });
  }

  useEffect(() => {
    function shortcut(event) {
      if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 'k') return;
      event.preventDefault();
      if (!document.querySelector('dialog[open]')) setSearchOpen(true);
    }
    document.addEventListener('keydown', shortcut);
    return () => document.removeEventListener('keydown', shortcut);
  }, []);

  const isDemo = analysisService.isDemo;
  const newest = history[0];
  const refresh = () => { setHistoryLoading(true); refreshHistory(); };
  const saveJson = (value, name) => saveDownload(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }), name);
  const videoReady = (metadata) => {
    if (fileRef.current !== file) return;
    const error = isDemo ? null : validateLiveMetadata(metadata);
    setSource(metadata); setReady(!error); setFileError(error);
  };
  return <>
    <AppLayout {...{ view, isDemo, health }} busy={submitting} historyCount={history.length} activity={{ upload: active && view !== 'processing' ? 'Live' : '', batch: batchProgress }} onNavigate={navigate} onHelp={() => setHelpOpen(true)} onSearch={() => setSearchOpen(true)}>
      {appError && <Notice tone="danger">{appError} <button type="button" className="text-button" onClick={() => setAppError(null)}>Dismiss</button></Notice>}
      {view === 'overview' && <OverviewPage {...{ isDemo, historyLoading, historyError }} records={history} images={newest && kept.current.get(newest.id)?.record} onRefresh={refresh} onNavigate={navigate} onReview={() => navigate('history', '', 'suspicious')} onOpen={openRecord} />}
      {view === 'upload' && <UploadPage {...{ isDemo, health, scenario, setScenario, file, source, ready, submitting, fingerprint }} url={previewUrl} error={fileError} onSelect={selectFile} onBatchSelect={(files) => { setIncomingBatchFiles(files); navigate('batch'); }} onReady={videoReady} onInvalid={invalidatePreview} onRemove={() => { setFile(null); setSource(null); setReady(false); setFileError(null); }} onStart={() => startAnalysis(false)} onExample={() => startAnalysis(true)} />}
      <div hidden={view !== 'batch'}><BatchPage {...{ isDemo, health }} incomingFiles={incomingBatchFiles} onIncomingHandled={() => setIncomingBatchFiles(null)} onProgress={setBatchProgress} onRecord={addRecord} onOpen={(record) => openRecord(record, 'batch')} onExport={(records) => saveJson(records.map(exportRecord), 'deep-forensics-batch-results.json')} /></div>
      <div hidden={view !== 'call'}><CallPage {...{ isDemo, health, downloading }} onRecord={addRecord} onForget={forget} onOpen={(record) => openRecord(record, 'call')} onReport={downloadBackendReport} /></div>
      {view === 'processing' && active && <ProcessingPage {...{ active, progress, isDemo, health }} onLeave={() => { setActive(null); setProgress(null); setView('upload'); }} />}
      {view === 'results' && result && <ResultsPage {...{ result, downloading }} file={kept.current.get(result.id)?.file} newLabel={returnView === 'batch' ? 'Back to batch' : returnView === 'call' ? 'Back to call' : 'New check'} onNew={() => navigate(returnView || 'upload')} onRetry={retryAnalysis} onSummary={() => setReportOpen(true)} onJson={() => saveJson(exportRecord(result), `${result.id}-result.json`)} onReport={() => downloadBackendReport()} />}
      {view === 'history' && <HistoryPage key={`${historyStart.query}:${historyStart.finding}`} records={history} initialQuery={historyStart.query} initialFinding={historyStart.finding} {...{ isDemo, historyLoading, historyError }} onRefresh={refresh} onOpen={openRecord} onClear={() => setHistory([])} onNew={() => navigate('upload')} />}
    </AppLayout>
    {finished && <div className="toast" role="status"><span>Check finished: <b>{verdictOf(finished).name}</b><small>{finished.source.name}</small></span><Button onClick={() => openRecord(finished)}>Open</Button><Button variant="ghost" onClick={() => setFinished(null)}>Dismiss</Button></div>}
    {searchOpen && <QuickSearch records={history} onNavigate={navigate} onOpen={openRecord} onClose={() => setSearchOpen(false)} />}
    {helpOpen && <Modal title="How it works" onClose={() => setHelpOpen(false)} footer={<Button onClick={() => setHelpOpen(false)}>Close</Button>}><WorkflowGuide isDemo={isDemo} audioReady={health?.audio_ready === true} /></Modal>}
    {reportOpen && result && <Modal title={result.mode === 'demo' ? 'Sample summary' : 'Unsigned summary'} onClose={() => setReportOpen(false)} footer={<><Button variant="secondary" onClick={() => setReportOpen(false)}>Close</Button><Button onClick={() => window.print()}>Print or save as PDF</Button></>}><ReportView result={result} /></Modal>}
    {result?.status === 'complete' && <div className="print-report"><ReportView result={result} /></div>}
  </>;
}
