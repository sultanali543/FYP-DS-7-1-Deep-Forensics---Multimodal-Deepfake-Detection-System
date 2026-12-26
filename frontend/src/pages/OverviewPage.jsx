import Icon from '../components/Icon.jsx';
import { Button } from '../components/UI.jsx';
import SessionTable from '../components/SessionTable.jsx';
import { batchSummaries, recentActivity, sessionMetrics } from '../lib/dashboard.js';
import { formatDate } from '../lib/utils.js';

const dayFormat = new Intl.DateTimeFormat(undefined, { weekday: 'short' });

export default function OverviewPage({ isDemo, health, records, historyLoading, historyError, onRefresh, onEnter, onSingle, onHistory, onOpen }) {
  const metrics = sessionMetrics(records);
  const batches = batchSummaries(records);
  const activity = recentActivity(records);
  const peak = Math.max(1, ...activity.map((day) => day.total));
  const share = metrics.total ? Math.round(metrics.fake / metrics.total * 100) : 0;
  const cards = [
    { label: 'Videos analyzed', value: metrics.total, icon: 'video', detail: isDemo ? 'Sample records in this tab' : 'Saved on this workstation', tone: 'neutral' },
    { label: 'Final result: real', value: metrics.real, icon: 'shield', detail: 'Low signal from both main models', tone: 'real' },
    { label: 'Final result: fake', value: metrics.fake, icon: 'warning', detail: 'Flagged by a main model', tone: 'fake' },
    { label: 'Needs review', value: metrics.review + metrics.disagreements, icon: 'scan', detail: metrics.disagreements ? `${metrics.disagreements} cross-modal disagreement${metrics.disagreements === 1 ? '' : 's'}` : 'Borderline or incomplete results', tone: 'review' },
  ];

  return <div className="dashboard-page">
    <div className="dashboard-intro"><div><span className="dashboard-eyebrow"><span /> WORKSPACE OVERVIEW</span><h1>Verification dashboard</h1><p>Monitor analyzed videos and review each model finding in one place.</p></div><div className="dashboard-intro-actions"><span className={`dashboard-mode ${!isDemo && health?.ready ? 'online' : ''}`}><span />{isDemo ? 'Demo preview' : health?.ready ? 'Local models ready' : 'Models unavailable'}</span><Button onClick={onEnter} icon="plus">New batch analysis</Button></div></div>
    {!isDemo && historyLoading && <div className="dashboard-data-state" role="status">Loading saved results…</div>}
    {!isDemo && historyError && <div className="dashboard-data-state error" role="alert">Saved results could not be loaded: {historyError} <button onClick={onRefresh}>Retry</button></div>}

    <section className="dashboard-stats" aria-label="Analysis summary">{cards.map((card) => <article className={`dashboard-stat stat-${card.tone}`} key={card.label}><div className="stat-top"><span>{card.label}</span><span className="stat-icon"><Icon name={card.icon} size={19} /></span></div><strong>{String(card.value).padStart(2, '0')}</strong><p>{card.detail}</p></article>)}</section>

    <div className="dashboard-insights"><section className="dashboard-panel activity-panel"><div className="panel-heading"><div><span className="panel-eyebrow">ACTIVITY</span><h2>Analysis volume</h2><p>Videos processed over the last seven days</p></div><span className="panel-period">Last 7 days</span></div><div className="activity-chart" role="img" aria-label={`Seven-day analysis volume: ${activity.map((day) => `${dayFormat.format(day.date)} ${day.total}`).join(', ')}`}><div className="chart-grid"><span>{peak}</span><span>{Math.ceil(peak / 2)}</span><span>0</span></div><div className="chart-bars">{activity.map((day) => <div className="chart-column" key={day.date.toISOString()}><div className="chart-track"><span className="chart-bar" style={{ height: `${day.total ? Math.max(9, day.total / peak * 100) : 0}%` }}><span className="chart-bar-fake" style={{ height: `${day.total ? day.fake / day.total * 100 : 0}%` }} /></span></div><small>{dayFormat.format(day.date)}</small></div>)}</div></div><div className="chart-legend"><span><i className="legend-total" />Analyzed</span><span><i className="legend-fake" />Final result: fake</span></div></section>
      <section className="dashboard-panel coverage-panel"><div className="panel-heading"><div><span className="panel-eyebrow">FINDINGS</span><h2>Signal breakdown</h2><p>Final results across saved videos</p></div></div><div className="coverage-content"><div className={`coverage-ring ${metrics.total ? '' : 'coverage-empty'}`} style={{ '--real-share': `${metrics.total ? metrics.real / metrics.total * 100 : 0}%`, '--fake-share': `${metrics.total ? (metrics.real + metrics.fake) / metrics.total * 100 : 0}%` }}><div><strong>{metrics.total}</strong><small>VIDEOS</small></div></div><div className="coverage-list"><div><span><i className="dot-real" />Real signal</span><strong>{metrics.real}</strong></div><div><span><i className="dot-fake" />Fake signal</span><strong>{metrics.fake}</strong></div><div><span><i className="dot-review" />Other / incomplete</span><strong>{metrics.review}</strong></div></div></div><div className="coverage-footer"><span>Audio analyzed <strong>{metrics.audio} / {metrics.total}</strong></span><span>Fake share <strong>{share}%</strong></span></div></section></div>

    <section className="dashboard-panel batches-panel"><div className="panel-heading recent-heading"><div><span className="panel-eyebrow">BATCH RUNS</span><h2>Recent batches</h2><p>Every batch keeps its individual video findings.</p></div></div>{batches.length ? <div className="batch-summary-list">{batches.slice(0, 4).map((batch) => <button key={batch.id} className="batch-summary" onClick={() => onHistory(batch.id)}><span className="batch-summary-icon"><Icon name="video" size={18} /></span><span className="batch-summary-name"><strong>Batch {batch.id.slice(-6).toUpperCase()}</strong><small>{formatDate(batch.created_at)} · {batch.metrics.total} video{batch.metrics.total === 1 ? '' : 's'}</small></span><span className="batch-summary-counts"><span className="count-real">{batch.metrics.real} real signal</span><span className="count-fake">{batch.metrics.fake} fake signal</span><span className="count-review">{batch.metrics.review} other</span></span><Icon name="arrow" size={17} /></button>)}</div> : <div className="batch-summary-empty">No batch has been analyzed yet. Start a batch of up to 10 videos to see it here.</div>}</section>

    <section className="dashboard-panel recent-panel"><div className="panel-heading recent-heading"><div><span className="panel-eyebrow">RECENT EVIDENCE</span><h2>Video analysis records</h2><p>Final results use EfficientNet-B4 and RawNet2. Baselines are for comparison only.</p></div><button className="panel-link" onClick={() => onHistory()}>View all sessions <Icon name="arrow" size={17} /></button></div><SessionTable records={records} onOpen={onOpen} onNew={onEnter} isDemo={isDemo} compact /></section>

    <div className="dashboard-bottom"><div className="dashboard-note"><Icon name="info" size={20} /><p><strong>Research prototype.</strong> Scores can be wrong and do not verify identity. The final result uses provisional, uncalibrated rules. Uploaded video copies are deleted after analysis. {isDemo ? 'Sample summaries stay in this browser tab.' : 'Result summaries are stored locally without video files.'}</p></div><button className="dashboard-single" onClick={onSingle}><span><Icon name="scan" size={19} /></span><span>Analyze one video<small>Open the single-video workstation</small></span><Icon name="arrow" size={18} /></button></div>
  </div>;
}
