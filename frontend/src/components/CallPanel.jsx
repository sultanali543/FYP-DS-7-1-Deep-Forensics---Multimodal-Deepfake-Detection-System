import Icon from './Icon.jsx';
import { scorePercent } from '../lib/utils.js';

const verdictText = { REAL: 'Real', SUSPICIOUS: 'Suspicious', FAKE: 'Fake' };

/** The small panel that stays on top of the call. It also works inside the page. */
export default function CallPanel({ phase, secondsLeft, seconds, elapsed, result, error, ready, sound, downloading, onCheck, onCancel, onOpen, onReport }) {
  const final = result?.status === 'complete' ? result.final : null;
  if (phase === 'recording') return <div className="call-panel" role="status">
    <span className="call-count" style={{ '--part': `${(1 - secondsLeft / seconds) * 100}%` }}><strong>{secondsLeft}</strong></span>
    <strong>Recording the call</strong><p>Keep the person in view.</p><button className="call-link" onClick={onCancel}>Cancel</button>
  </div>;
  if (phase === 'checking') return <div className="call-panel" role="status">
    <span className="call-working"><Icon name="scan" size={30} /></span>
    <strong>Checking picture and voice</strong><p>{elapsed} s. You can keep talking.</p><button className="call-link" onClick={onCancel}>Stop waiting</button>
  </div>;
  if (phase === 'done' && result) return <div className={`call-panel call-result call-${(final?.verdict || 'none').toLowerCase()}`} role="status">
    <strong className="call-verdict">{final ? verdictText[final.verdict] : 'No result'}</strong>
    <p>{final?.reason || result.error || result.reason || 'This clip could not be checked. Mark one clear face and try again.'}</p>
    {final && <div className="call-scores"><span>Picture <b>{scorePercent(final.visual?.score)}</b></span><span>Voice <b>{scorePercent(final.audio?.score)}</b></span></div>}
    <div className="call-actions"><button className="call-main" onClick={onCheck} disabled={!ready}>Check again</button><button onClick={onOpen}>Full result</button>{result.report_available && <button onClick={onReport} disabled={downloading}>{downloading ? 'Preparing' : 'Report'}</button>}</div>
  </div>;
  return <div className="call-panel">
    <button className="call-icon" onClick={onCheck} disabled={!ready} aria-label={`Check this call, records ${seconds} seconds`}><Icon name="shield" size={38} /></button>
    <strong>Check this call</strong>
    {error ? <p className="call-problem" role="alert">{error}</p> : <p>{!ready ? 'Choose the call window first.' : sound ? `Records ${seconds} seconds.` : `Records ${seconds} seconds, without sound.`}</p>}
  </div>;
}
