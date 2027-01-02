import { useEffect, useMemo, useState } from 'react';
import { Duo } from './Charts.jsx';
import { Button, Tag } from './UI.jsx';
import { filterSessionRecords } from '../lib/dashboard.js';
import { channelsOf, sourceKind, verdictOf } from '../lib/channels.js';
import { formatDate, formatDuration, formatSize } from '../lib/utils.js';

const PAGE_SIZE = 10;
const FILTERS = [['all', 'All'], ['fake', 'Fake'], ['suspicious', 'Suspicious'], ['real', 'Real'], ['insufficient', 'Not enough evidence'], ['failed', 'Failed'], ['call', 'From calls']];

export function SessionRows({ records, onOpen }) {
  return <div className="table-scroll"><table><thead><tr><th scope="col">Video</th><th scope="col">Result</th><th scope="col"><span className="tone-picture">Picture</span> and <span className="tone-voice">voice</span></th><th scope="col" className="wide-only">From</th><th scope="col" className="wide-only">Checked</th></tr></thead><tbody>{records.map((record) => {
    const verdict = verdictOf(record);
    return <tr key={record.id}><td><button type="button" className="row-link" onClick={() => onOpen(record)}>{record.source.name}</button><small>{formatSize(record.source.size)}{Number.isFinite(record.source.duration) && `, ${formatDuration(record.source.duration)}`}</small></td><td><Tag tone={verdict.tone}>{verdict.name}</Tag>{channelsOf(record).voice.skipped && <small>Video check only</small>}</td><td><Duo record={record} /></td><td className="wide-only">{record.mode === 'demo' ? 'Demo' : sourceKind(record)}{record.batch_id && <small>{record.batch_id.slice(-6)}</small>}</td><td className="wide-only">{formatDate(record.created_at)}</td></tr>;
  })}</tbody></table></div>;
}

export default function SessionTable({ records, onOpen, onNew, compact = false, initialQuery = '', initialFinding = 'all' }) {
  const [query, setQuery] = useState(initialQuery);
  const [finding, setFinding] = useState(initialFinding);
  const [sort, setSort] = useState('newest');
  const [page, setPage] = useState(1);
  const filtered = useMemo(() => filterSessionRecords(records, { query, finding, sort }), [records, query, finding, sort]);
  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const visible = compact ? filtered.slice(0, 6) : filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  useEffect(() => setPage(1), [query, finding, sort]);
  useEffect(() => { if (page > pageCount) setPage(pageCount); }, [page, pageCount]);

  if (!records.length) return <div className="empty"><h3>No checks yet</h3><p>Check a video to see its result here.</p><Button onClick={onNew}>Check a video</Button></div>;
  if (compact) return <SessionRows records={visible} onOpen={onOpen} />;
  return <>
    <div className="table-tools"><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search video, session or batch" aria-label="Search sessions" />
      <label className="field">Sort<select value={sort} onChange={(event) => setSort(event.target.value)}><option value="newest">Newest first</option><option value="score">Highest score first</option><option value="name">Video name</option></select></label></div>
    <div className="row filters" role="group" aria-label="Filter by result">{FILTERS.map(([id, name]) => <button type="button" key={id} className="chip" aria-pressed={finding === id} onClick={() => setFinding(id)}>{name}</button>)}</div>
    {filtered.length ? <SessionRows records={visible} onOpen={onOpen} /> : <div className="empty"><h3>No session matches</h3><p>Try another name, session ID or result.</p><Button variant="secondary" onClick={() => { setQuery(''); setFinding('all'); }}>Clear filters</Button></div>}
    <div className="table-foot"><span>{filtered.length ? `${(page - 1) * PAGE_SIZE + 1} to ${Math.min(page * PAGE_SIZE, filtered.length)} of ${filtered.length}` : '0 sessions'}</span>{pageCount > 1 && <div className="row"><Button variant="secondary" onClick={() => setPage(page - 1)} disabled={page === 1}>Previous</Button><Button variant="secondary" onClick={() => setPage(page + 1)} disabled={page === pageCount}>Next</Button></div>}</div>
  </>;
}
