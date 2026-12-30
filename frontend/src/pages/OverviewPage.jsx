import Icon from '../components/Icon.jsx';
import Hero from '../components/Hero.jsx';
import SessionTable from '../components/SessionTable.jsx';
import { ActivityChart, Count, Donut, Funnel, ScoreMap, Sparkline } from '../components/Charts.jsx';
import { Button, Card, Notice } from '../components/UI.jsx';
import { batchSummaries, finalLabel, recentActivity, sessionMetrics } from '../lib/dashboard.js';
import { funnelOf } from '../lib/channels.js';
import { formatDate } from '../lib/utils.js';

const START = [
  { id: 'upload', name: 'Single analysis', text: 'One recorded video', icon: 'video', tone: 'picture' },
  { id: 'batch', name: 'Batch analysis', text: 'Up to 10 videos', icon: 'batch', tone: 'blue' },
  { id: 'call', name: 'Call analysis', text: 'A call happening now', icon: 'call', tone: 'voice' },
];

export default function OverviewPage({ isDemo, records, images, historyLoading, historyError, onRefresh, onNavigate, onReview, onOpen }) {
  const metrics = sessionMetrics(records);
  const suspicious = records.filter((record) => finalLabel(record) === 'SUSPICIOUS').length;
  const days = recentActivity(records, 14);
  const daysOf = (verdict) => recentActivity(records.filter((record) => finalLabel(record) === verdict), 14).map((day) => day.total);
  const week = (values) => values.slice(7).reduce((sum, value) => sum + value, 0);
  const batches = batchSummaries(records).slice(0, 4);
  const cards = [
    { label: 'Videos checked', value: metrics.total, tone: 'picture', values: days.map((day) => day.total) },
    { label: 'Real', value: metrics.real, tone: 'real', values: daysOf('REAL') },
    { label: 'Suspicious', value: suspicious, tone: 'mid', values: daysOf('SUSPICIOUS') },
    { label: 'Fake', value: metrics.fake, tone: 'fake', values: daysOf('FAKE') },
  ];
  return <div className="page">
    {isDemo && <Notice tone="amber">Demo mode. Every score is a fixed example and no model runs. Follow README.md to start the connected app.</Notice>}
    {!isDemo && historyLoading && <p className="hint" role="status">Loading saved results</p>}
    {!isDemo && historyError && <Notice tone="danger">Saved results could not be loaded: {historyError} <button type="button" className="text-button" onClick={onRefresh}>Retry</button></Notice>}
    <Hero latest={records[0]} images={images} waiting={suspicious} total={metrics.total} onSingle={() => onNavigate('upload')} onReview={onReview} onOpen={onOpen} />
    <div className="grid four">{cards.map((card) => <Card key={card.label} className="kpi"><span>{card.label}</span><b><Count value={card.value} /></b><small>{week(card.values)} in 7 days</small><Sparkline values={card.values} tone={card.tone} /></Card>)}</div>
    <div className="grid three">
      <Card title="Checks in 14 days" action={<div className="chart-key"><span className="tone-picture">All</span><span className="tone-fake">Fake</span></div>}><ActivityChart days={days} /></Card>
      <Card title="Final results"><Donut total={metrics.total} parts={[{ label: 'Real', value: metrics.real, tone: 'real' }, { label: 'Suspicious', value: suspicious, tone: 'mid' }, { label: 'Fake', value: metrics.fake, tone: 'fake' }, { label: 'No result', value: metrics.review - suspicious, tone: 'none' }]} /><p className="hint">Voice was scored in {metrics.audio} of {metrics.total} checks.</p></Card>
      <Card title="How many videos pass each step"><Funnel steps={funnelOf(records)} /></Card>
    </div>
    <div className="grid two">
      <Card title="Latest checks" action={<Button variant="secondary" onClick={() => onNavigate('history')}>All sessions</Button>}><SessionTable records={records} onOpen={onOpen} onNew={() => onNavigate('upload')} compact /></Card>
      <div className="stack"><Card title="Score map"><ScoreMap records={records} onOpen={onOpen} /></Card>
        <Card title="Recent batches">{batches.length ? <div className="batch-links">{batches.map((batch) => <button type="button" key={batch.id} onClick={() => onNavigate('history', batch.id)}><span><strong>Batch {batch.id.slice(-6)}</strong><small>{formatDate(batch.created_at)}, {batch.metrics.total} video{batch.metrics.total === 1 ? '' : 's'}</small></span><span className="batch-counts"><i className="tone-real">{batch.metrics.real} real</i><i className="tone-fake">{batch.metrics.fake} fake</i><i className="tone-mid">{batch.metrics.review} other</i></span></button>)}</div> : <p className="empty-line">Batches you run will be listed here.</p>}</Card></div>
    </div>
    <div className="grid starts">{START.map((item) => <button type="button" key={item.id} className={`glass tone-${item.tone}`} onClick={() => onNavigate(item.id)}><Icon name={item.icon} size={42} /><span>{item.name}<small>{item.text}</small></span></button>)}</div>
  </div>;
}
