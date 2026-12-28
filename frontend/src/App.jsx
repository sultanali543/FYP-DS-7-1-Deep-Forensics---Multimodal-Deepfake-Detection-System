import { useCallback, useEffect, useRef, useState } from 'react';
import AppLayout from './components/AppLayout.jsx';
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
import { ProcessingStreams, EvidenceInspector } from './components/DualStreamPanel.jsx';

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
  const [previewAnalysisId, setPreviewAnalysisId] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [appError, setAppError] = useState(null);
  const [health, setHealth] = useState(null);
  const [history, setHistory] = useState(() => { try { return analysisService.isDemo ? readHistory(window.sessionStorage) : []; } catch { return []; } });
  const [historyLoading, setHistoryLoading] = useState(!analysisService.isDemo);
  const [historyError, setHistoryError] = useState(null);
  const [historyQuery, setHistoryQuery] = useState('');
  const [batchProgress, setBatchProgress] = useState('BATCH READY');
  const [returnView, setReturnView] = useState(null); // the page a result was opened from
  const [incomingBatchFiles, setIncomingBatchFiles] = useState(null);
  const startController = useRef(null);
  const reportController = useRef(null);
  const fileRef = useRef(file);
  fileRef.current = file;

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
    document.title = `${view === 'overview' ? 'Dashboard' : view === 'batch' ? 'Batch workstation' : view === 'call' ? 'Call analysis' : view === 'results' ? 'Analysis results' : view === 'history' ? 'Video sessions' : view === 'processing' ? 'Processing' : 'New analysis'} · Deep Forensics`;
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
      setResult(record);
      setReturnView(null);
      setHistory((old) => {
        const updated = [record, ...old.filter((entry) => entry.id !== record.id)];
        return analysisService.isDemo ? updated.slice(0, 20) : updated;
      });
      setActive(null); setView('results');
    }
    async function poll() {
      try {
        const data = await analysisService.getAnalysis(active.id, { signal: controller.signal });
        if (stopped) return;
        setProgress(data);
        if (['complete', 'failed', 'insufficient_evidence'].includes(data.status)) finish(data);
        else timer = setTimeout(poll, 650);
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
    setSubmitting(false); setActive(null); setProgress(null); setResult(null); setReturnView(null); setAppError(null); setFile(null); setSource(null); setReady(false); setFileError(null); setPreviewAnalysisId(null); setView('upload');
  }

  function selectFile(nextFile) {
    const error = validateVideo(nextFile);
    setReady(false); setSource(null); setFileError(error); setResult(null); setPreviewAnalysisId(null);
    setFile(error ? null : nextFile);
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
      setActive({ id: created.id, source: selectedSource, created_at: new Date().toISOString() });
      setPreviewAnalysisId(created.id); setProgress({ stage: 'queued' }); setResult(null); setView('processing');
    } catch (error) { if (error.name !== 'AbortError') setAppError(error.message); }
    finally { if (startController.current === controller) { setSubmitting(false); startController.current = null; } }
  }

  function navigate(nextView, query = '') {
    if (nextView === 'history') setHistoryQuery(query);
    if (nextView === 'upload') resetUpload();
    else { setAppError(null); setView(nextView); }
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
    if (returnView) { setView(returnView); return; }
    if (result?.source.kind === 'example') startAnalysis(true);
    else if (file && ready) startAnalysis(false);
    else resetUpload();
  }

  function addRecord(record) {
    setHistory((old) => {
      const updated = [record, ...old.filter((entry) => entry.id !== record.id)];
      return analysisService.isDemo ? updated.slice(0, 20) : updated;
    });
  }

  function openCallResult(record, clip) {
    // The clip stays in this tab only, so the result page can play it back.
    setFile(clip || null); setPreviewAnalysisId(clip ? record.id : null);
    setResult(record); setReturnView('call'); setAppError(null); setView('results');
  }

  const isDemo = analysisService.isDemo;
  const busy = !!active || submitting;
  return <>
    <AppLayout {...{ view, isDemo, busy, health, batchProgress }} historyCount={history.length} onNavigate={navigate} onHelp={() => setHelpOpen(true)}>
      {appError && <div className="app-error"><Notice tone="danger" icon="warning">{appError}</Notice><button className="text-button" onClick={() => setAppError(null)}>Dismiss</button></div>}
      {view === 'overview' && <OverviewPage {...{ isDemo, health, historyLoading, historyError }} records={history} onRefresh={() => { setHistoryLoading(true); refreshHistory(); }} onEnter={() => navigate('batch')} onSingle={() => navigate('upload')} onHistory={(query) => navigate('history', query)} onOpen={(record) => { setResult(record); setReturnView(null); setPreviewAnalysisId(null); setView('results'); }} />}
      {view === 'upload' && <UploadPage {...{ isDemo, health, scenario, setScenario, file, source, ready, submitting, fingerprint }} url={previewUrl} error={fileError} onSelect={selectFile} onBatch={() => navigate('batch')} onCall={() => navigate('call')} onBatchSelect={(files) => { setIncomingBatchFiles(files); navigate('batch'); }} onReady={(metadata) => { if (fileRef.current !== file) return; const error = isDemo ? null : validateLiveMetadata(metadata); setSource(metadata); setReady(!error); setFileError(error); }} onInvalid={invalidatePreview} onRemove={() => { setFile(null); setSource(null); setReady(false); setFileError(null); }} onStart={() => startAnalysis(false)} onExample={() => startAnalysis(true)} />}
      <div style={{ display: view === 'batch' ? 'block' : 'none' }}><BatchPage {...{ isDemo, health }} incomingFiles={incomingBatchFiles} onIncomingHandled={() => setIncomingBatchFiles(null)} onSingle={() => navigate('upload')} onCall={() => navigate('call')} onProgress={setBatchProgress} onRecord={addRecord} onOpen={(record) => { setResult(record); setReturnView('batch'); setPreviewAnalysisId(null); setView('results'); }} onExport={(records) => saveDownload(new Blob([JSON.stringify(records.map(exportRecord), null, 2)], { type: 'application/json' }), 'deep-forensics-batch-results.json')} /></div>
      <div style={{ display: view === 'call' ? 'block' : 'none' }}><CallPage {...{ isDemo, health, downloading }} onSingle={() => navigate('upload')} onBatch={() => navigate('batch')} onRecord={addRecord} onOpen={openCallResult} onReport={downloadBackendReport} /></div>
      {view === 'processing' && active && <ProcessingPage {...{ active, progress, isDemo, health }} onLeave={() => { setActive(null); setProgress(null); setView('upload'); }} />}
      {view === 'processing' && active && <ProcessingStreams isDemo={isDemo} audioReady={!isDemo && health?.audio_ready === true} />}
      {view === 'results' && result && <ResultsPage {...{ result, downloading }} previewUrl={previewAnalysisId === result.id ? previewUrl : null} onNew={returnView ? () => setView(returnView) : resetUpload} onRetry={retryAnalysis} onReport={() => setReportOpen(true)} onJson={() => saveDownload(new Blob([JSON.stringify(exportRecord(result), null, 2)], { type: 'application/json' }), `${result.id}-result.json`)} onBackendReport={() => downloadBackendReport()} />}
      {view === 'results' && result && <EvidenceInspector result={result} />}
      {view === 'history' && <HistoryPage key={historyQuery} records={history} initialQuery={historyQuery} isDemo={isDemo} historyLoading={historyLoading} historyError={historyError} onRefresh={() => { setHistoryLoading(true); refreshHistory(); }} onOpen={(record) => { setResult(record); setReturnView(null); setPreviewAnalysisId(null); setAppError(null); setView('results'); }} onClear={() => setHistory([])} onNew={resetUpload} />}
    </AppLayout>
    {helpOpen && <Modal title="About this workspace" onClose={() => setHelpOpen(false)} footer={<Button onClick={() => setHelpOpen(false)}>Back to workspace</Button>}><WorkflowGuide isDemo={isDemo} audioReady={health?.audio_ready === true} /></Modal>}
    {reportOpen && result && <Modal title={result.mode === 'demo' ? 'Sample dossier preview' : 'Unsigned audit summary'} onClose={() => setReportOpen(false)} footer={<><Button variant="secondary" onClick={() => setReportOpen(false)}>Close</Button><Button icon="print" onClick={() => window.print()}>Print / Save PDF</Button></>}><ReportView result={result} /></Modal>}
    {result?.status === 'complete' && <div className="print-report"><ReportView result={result} /></div>}
  </>;
}
