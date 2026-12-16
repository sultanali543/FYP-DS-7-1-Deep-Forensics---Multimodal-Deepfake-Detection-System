import { useEffect, useMemo, useState } from 'react';
import Icon from './Icon.jsx';
import { Button, VerdictBadge } from './UI.jsx';
import { audioLabel, filterSessionRecords, visualLabel } from '../lib/dashboard.js';
import { formatDate, formatDuration, formatSize, scorePercent } from '../lib/utils.js';

const PAGE_SIZE = 8;

function Signal({ label, score, status }) {
  if (label === 'Failed') return <span className="session-signal"><VerdictBadge status="failed" /></span>;
  if (label === 'Insufficient') return <span className="session-signal"><VerdictBadge status="insufficient_evidence" /></span>;
  if (['REAL', 'FAKE', 'SUSPICIOUS'].includes(label)) {
    return <span className="session-signal"><VerdictBadge verdict={label} status={status} /><small>{scorePercent(score)}</small></span>;
  }
  return <span className="session-signal"><span className="session-unavailable">{label}</span></span>;
}

export default function SessionTable({ records, onOpen, onNew, compact = false, isDemo = false, initialQuery = '' }) {
  const [query, setQuery] = useState(initialQuery);
  const [finding, setFinding] = useState('all');
  const [sort, setSort] = useState('newest');
  const [page, setPage] = useState(1);
  const filtered = useMemo(() => filterSessionRecords(records, { query, finding, sort }), [records, query, finding, sort]);
  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const visible = compact ? filtered.slice(0, 5) : filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  useEffect(() => setPage(1), [query, finding, sort]);
  useEffect(() => { if (page > pageCount) setPage(pageCount); }, [page, pageCount]);

  return <div className="session-ledger">
    {!compact && <div className="ledger-toolbar">
      <label className="ledger-search"><Icon name="search" size={17} /><span className="visually-hidden">Search sessions</span><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search video or session ID" /></label>
      <div className="ledger-controls">
        <label>Visual finding <select value={finding} onChange={(event) => setFinding(event.target.value)}><option value="all">All findings</option><option value="real">Real signal</option><option value="fake">Fake signal</option><option value="suspicious">Suspicious</option><option value="insufficient">Insufficient</option><option value="failed">Failed</option></select></label>
        <label>Sort <select value={sort} onChange={(event) => setSort(event.target.value)}><option value="newest">Newest first</option><option value="score">Highest visual score</option><option value="name">Video name</option></select></label>
      </div>
    </div>}
    {!records.length ? <div className="ledger-empty"><span><Icon name="video" size={26} /></span><h3>No analyses yet</h3><p>Run a video to see its actual visual and audio findings here.</p><Button onClick={onNew} icon="plus">Analyze videos</Button></div>
      : !filtered.length ? <div className="ledger-empty"><span><Icon name="search" size={26} /></span><h3>No matching sessions</h3><p>Try another video name, session ID, or visual finding.</p><button className="text-button" onClick={() => { setQuery(''); setFinding('all'); }}>Clear filters</button></div>
        : <div className="ledger-scroll"><table className="ledger-table"><thead><tr><th scope="col">Video / session</th><th scope="col">Visual finding</th><th scope="col">Audio finding</th><th scope="col">File details</th><th scope="col">Analyzed</th><th scope="col"><span className="visually-hidden">View details</span></th></tr></thead><tbody>{visible.map((record) => <tr key={record.id}>
          <td><button className="ledger-name" onClick={() => onOpen(record)} title={record.source.name}><span className="ledger-video-icon"><Icon name="video" size={18} /></span><span><strong>{record.source.name}</strong><small><span className="mono">{record.id}</span> · {record.batch_id ? `Batch ${record.batch_id.slice(-6)}` : 'Single analysis'} · {record.mode === 'demo' ? 'Demo sample' : 'Live model'}</small></span></button></td>
          <td><Signal label={visualLabel(record)} score={record.visual?.score} status={record.status} /></td>
          <td><Signal label={audioLabel(record)} score={record.audio?.score} /></td>
          <td className="ledger-meta">{Number.isFinite(record.source.duration) ? formatDuration(record.source.duration) : 'Duration unknown'}<small>{formatSize(record.source.size)}</small></td>
          <td className="ledger-date">{formatDate(record.created_at)}</td>
          <td><button className="ledger-open" onClick={() => onOpen(record)} aria-label={`View details for ${record.source.name}`}><Icon name="arrow" size={17} /></button></td>
        </tr>)}</tbody></table></div>}
    {!compact && records.length > 0 && <div className="ledger-footer"><span>{filtered.length ? `Showing ${(page - 1) * PAGE_SIZE + 1}–${Math.min(page * PAGE_SIZE, filtered.length)} of ${filtered.length}` : '0 matching sessions'} · {records.length} {isDemo ? 'in this tab' : 'saved locally'}</span>{pageCount > 1 && <div className="ledger-pages"><button onClick={() => setPage((value) => Math.max(1, value - 1))} disabled={page === 1}>Previous</button><span>{page} / {pageCount}</span><button onClick={() => setPage((value) => Math.min(pageCount, value + 1))} disabled={page === pageCount}>Next</button></div>}</div>}
  </div>;
}
