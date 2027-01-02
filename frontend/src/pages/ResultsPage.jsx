import { useState } from 'react';
import ReviewPlayer from '../components/ReviewPlayer.jsx';
import { Ring } from '../components/Charts.jsx';
import { Button, Card, Notice, PageHeading } from '../components/UI.jsx';
import { channelsOf, sourceKind, verdictOf } from '../lib/channels.js';
import { formatSize, formatDuration, formatDate, scorePercent } from '../lib/utils.js';

const bandText = { real: 'low signal', borderline: 'borderline', fake: 'strong fake signal' };

function reasonOf(result) {
  if (result.status !== 'complete') return result.error || result.reason || 'The service could not produce a usable result. Try another video.';
  if (result.mode === 'demo') return 'This is a fixed sample score. No model looked at a video.';
  return result.final?.reason || 'This result was saved before final decisions were added. Analyze the video again.';
}

function Limit({ name, tone, channel }) {
  if (channel.skipped) return <><dt className={`tone-${tone}`}>{name}</dt><dd>Not checked in video calls. A fake voice would not be found.</dd></>;
  return <><dt className={`tone-${tone}`}>{name}</dt><dd>{channel.fakeFrom ? `Real below ${scorePercent(channel.realBelow)}, strong fake signal from ${scorePercent(channel.fakeFrom)}. This video: ${bandText[channel.band]}.` : 'No score from the main model.'}</dd></>;
}

export default function ResultsPage({ result, file, newLabel, onNew, onRetry, onSummary, onJson, onReport, downloading }) {
  const [copied, setCopied] = useState(false);
  const demo = result.mode === 'demo';
  const complete = result.status === 'complete';
  const verdict = verdictOf(result);
  const { picture, voice } = channelsOf(result);
  const ffpp = result.visual_models?.ffpp;
  const baseline = result.visual_models?.baseline || result.visual;
  const audio = result.audio || {};
  return <div className="page">
    <PageHeading title={result.source.name} action={<>{!demo && result.report_available && <Button variant="secondary" onClick={onReport} disabled={downloading} icon="download">{downloading ? 'Preparing PDF' : 'Download report'}</Button>}<Button variant="secondary" onClick={onSummary} disabled={!complete}>View summary</Button><Button variant="secondary" onClick={onJson}>Export JSON</Button><Button onClick={onNew}>{newLabel}</Button></>}>{demo ? 'Demo' : sourceKind(result)} check, {formatDate(result.created_at)}{Number.isFinite(result.source.size) && `, ${formatSize(result.source.size)}`}{Number.isFinite(result.source.duration) && `, ${formatDuration(result.source.duration)}`}</PageHeading>
    {demo && <Notice tone="amber">No model analyzed this video. The chosen sample decides the result. Follow README.md to start the connected app.</Notice>}
    {result.cleanup_warning && <Notice tone="danger">{result.cleanup_warning}</Notice>}
    {result.history_warning && <Notice tone="danger">{result.history_warning}</Notice>}
    <div className="grid two result-grid">
      <ReviewPlayer key={result.id} result={result} file={file} />
      <div className="stack">
        <Card className="final"><p className="hint">{demo ? 'Sample result' : 'Final result'}</p><b className={`verdict verdict-large tone-${verdict.tone}`}>{verdict.name}</b>{voice.skipped && <p><strong>Video check only, voice not checked</strong></p>}<p>{reasonOf(result)}</p>
          {complete ? <div className="ring-pair"><Ring value={picture.score} tone="picture" label="Picture" size={132} />{!voice.skipped && <Ring value={voice.score} tone="voice" label="Voice" size={132} />}</div> : <Button onClick={onRetry}>Try again</Button>}
          {!complete && ffpp?.status === 'complete' && <p className="hint">EfficientNet-B4 gave {scorePercent(ffpp.score)}, but no clear face was found, so it is not used.</p>}
          {!complete && audio.status === 'complete' && <p className="hint">The voice model gave {scorePercent(audio.score)}. Without picture evidence there is no final result.</p>}</Card>
        {!demo && complete && <Card title="Limits used"><dl><Limit name="Picture" tone="picture" channel={picture} />{ffpp && ffpp.status !== 'complete' && <><dt>Why</dt><dd>{ffpp.reason}</dd></>}<Limit name="Voice" tone="voice" channel={voice} />{!voice.skipped && audio.status !== 'complete' && audio.reason && <><dt>Why</dt><dd>{audio.reason}</dd></>}{audio.status === 'complete' && voice.band === 'unavailable' && <><dt>Why</dt><dd>Another voice model gave {scorePercent(audio.score)}. It is not used in the final result.</dd></>}<dt>ResNet18</dt><dd>{scorePercent(baseline?.score)}, for comparison only</dd></dl><p className="hint">These limits are provisional and can be wrong.{!voice.skipped && ' The voice alone cannot give Fake.'}</p></Card>}
        <Card title="Check record"><dl>
          <dt>Session</dt><dd className="mono">{result.id}</dd>
          <dt>SHA-256</dt><dd>{result.sha256 ? <><span className="mono">{result.sha256}</span> <button type="button" className="text-button" onClick={() => navigator.clipboard?.writeText(result.sha256).then(() => setCopied(true)).catch(() => {})}>{copied ? 'Copied' : 'Copy'}</button></> : 'Not generated'}</dd>
          {!demo && <><dt>Clear faces</dt><dd>{Number.isInteger(result.usable_frames) ? `${result.usable_frames} of ${result.sampled_frames} frames` : 'Not recorded'}</dd>
            <dt>Models</dt><dd className="mono">{[ffpp?.model_version, audio.model_version, result.visual?.model_version || result.model_version].filter(Boolean).map((name) => <span key={name}>{name}<br /></span>)}</dd>
            {Number.isFinite(result.visual?.threshold) && <><dt>ResNet18 limit</dt><dd>Fake from {(result.visual.threshold * 100).toFixed(2)}%</dd></>}
            {Number.isFinite(result.elapsed_seconds) && <><dt>Time taken</dt><dd>{result.elapsed_seconds} s</dd></>}
            <dt>Uploaded copy</dt><dd>{result.upload_deleted ? 'Deleted after the check' : 'Deletion not confirmed'}</dd></>}
          <dt>Signature</dt><dd>Not signed</dd></dl></Card>
      </div>
    </div>
  </div>;
}
