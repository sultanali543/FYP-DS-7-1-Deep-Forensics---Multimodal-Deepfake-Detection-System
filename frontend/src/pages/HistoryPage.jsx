import SessionTable from '../components/SessionTable.jsx';
import { Button, Card, Notice, PageHeading } from '../components/UI.jsx';

export default function HistoryPage({ records, isDemo, initialQuery, initialFinding, historyLoading, historyError, onRefresh, onOpen, onClear, onNew }) {
  return <div className="page">
    <PageHeading title="Video sessions" action={<>{isDemo && records.length > 0 && <Button variant="secondary" onClick={onClear}>Clear this list</Button>}<Button onClick={onNew}>New check</Button></>}>{isDemo ? 'Sample results stay in this browser tab only.' : 'Results are saved on this computer. Videos, heatmaps and spectrograms are not.'}</PageHeading>
    {!isDemo && historyLoading && <p className="hint" role="status">Loading saved results</p>}
    {!isDemo && historyError && <Notice tone="danger">Saved results could not be loaded: {historyError} <button type="button" className="text-button" onClick={onRefresh}>Retry</button></Notice>}
    <Card><SessionTable records={records} onOpen={onOpen} onNew={onNew} initialQuery={initialQuery} initialFinding={initialFinding} /></Card>
  </div>;
}
