import { useState } from 'react';
import Icon from './Icon.jsx';
import { Modal, Tag } from './UI.jsx';
import { filterSessionRecords } from '../lib/dashboard.js';
import { verdictOf } from '../lib/channels.js';
import { PAGES } from './AppLayout.jsx';

export default function QuickSearch({ records, onNavigate, onOpen, onClose }) {
  const [query, setQuery] = useState('');
  const pages = PAGES.filter((page) => page.name.toLowerCase().includes(query.trim().toLowerCase()));
  const sessions = filterSessionRecords(records, { query }).slice(0, 6);
  const first = pages[0] ? () => onNavigate(pages[0].id) : sessions[0] ? () => onOpen(sessions[0]) : null;
  return <Modal title="Quick search" onClose={onClose}>
    <form onSubmit={(event) => { event.preventDefault(); first?.(); }}><input className="search-input" autoFocus autoComplete="off" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Page, video name or session ID" aria-label="Search pages and sessions" /></form>
    <div className="search-hits">
      {pages.map((page) => <button type="button" key={page.id} onClick={() => onNavigate(page.id)}><Icon name={page.icon} size={19} /><span>{page.name}</span><small>Page</small></button>)}
      {sessions.map((record) => { const verdict = verdictOf(record); return <button type="button" key={record.id} onClick={() => onOpen(record)}><Icon name="video" size={19} /><span>{record.source.name}</span><Tag tone={verdict.tone}>{verdict.name}</Tag></button>; })}
      {!pages.length && !sessions.length && <p className="hint">Nothing matches. Try a video name or a session ID.</p>}
    </div>
  </Modal>;
}
