import Icon from '../components/Icon.jsx';
import SessionTable from '../components/SessionTable.jsx';
import { Button } from '../components/UI.jsx';

export default function HistoryPage({ records, isDemo, initialQuery, historyLoading, historyError, onRefresh, onOpen, onClear, onNew }) {
  return <div className="dashboard-page sessions-page">
    <div className="dashboard-intro"><div><span className="dashboard-eyebrow"><span /> EVIDENCE REGISTER</span><h1>Video sessions</h1><p>Search and compare the individual visual and audio findings for each analysis.</p></div><Button onClick={onNew} icon="plus">New analysis</Button></div>
    {!isDemo && historyLoading && <div className="dashboard-data-state" role="status">Loading saved results…</div>}
    {!isDemo && historyError && <div className="dashboard-data-state error" role="alert">Saved results could not be loaded: {historyError} <button onClick={onRefresh}>Retry</button></div>}
    <section className="dashboard-panel sessions-panel"><div className="panel-heading"><div><span className="panel-eyebrow">ANALYSIS REGISTER</span><h2>Analysis records <span className="session-count">{records.length}</span></h2><p>Open a row for its full result, model details and available evidence.</p></div></div><SessionTable records={records} onOpen={onOpen} onNew={onNew} isDemo={isDemo} initialQuery={initialQuery} /></section>
    <div className="sessions-foot"><p><Icon name="info" size={17} />{isDemo ? 'Demo summaries stay in this browser tab. Uploaded videos are not retained.' : 'Result summaries are saved on this workstation. Uploaded videos are deleted. This is not a signed audit database or a multi-user account system.'}</p>{isDemo && records.length > 0 && <Button variant="ghost" icon="trash" onClick={onClear}>Clear tab history</Button>}</div>
  </div>;
}
