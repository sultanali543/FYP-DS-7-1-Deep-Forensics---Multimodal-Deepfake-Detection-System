import { useEffect, useState } from 'react';
import { Bars, Ring } from '../components/Charts.jsx';
import { Button, Card, PageHeading } from '../components/UI.jsx';
import { STAGES } from '../mocks/analyses.js';
import { average, voiceModelName } from '../lib/channels.js';
import { formatSize } from '../lib/utils.js';

const STEPS = [
  { id: 'queued', label: 'In the queue' }, { id: 'opening', label: 'Open the video' }, { id: 'faces', label: 'Find the face' },
  { id: 'picture', label: 'Check the picture' }, { id: 'voice', label: 'Check the voice' }, { id: 'deciding', label: 'Final result' },
];

function Channel({ title, model, tone, state, waiting, places }) {
  const scores = state?.scores || [];
  return <Card className="channel" title={title}><p className="hint">{model}</p><Ring value={average(scores)} tone={tone} label={scores.length ? 'average so far' : ''} size={170} empty={waiting} /><Bars scores={scores} total={state?.total || places} tone={tone} /><p className="hint" aria-live="polite">{scores.length ? `${scores.length} of ${state.total} finished` : 'Scores appear here as they finish.'}</p></Card>;
}

export default function ProcessingPage({ active, progress, onLeave, isDemo, health }) {
  const steps = isDemo ? STAGES : STEPS;
  const live = progress?.progress;
  const step = Math.max(0, steps.findIndex((item) => item.id === (isDemo ? progress?.stage : progress?.status === 'running' ? live?.step || 'opening' : 'queued')));
  const [url, setUrl] = useState(null);
  useEffect(() => {
    if (!active.file) return undefined;
    const next = URL.createObjectURL(active.file);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [active.file]);
  const waitingFor = (id) => isDemo ? 'Not run' : step > steps.findIndex((item) => item.id === id) ? 'No score' : 'Waiting';
  return <div className="page">
    <PageHeading title={isDemo ? 'Demo check' : 'Checking the video'} action={<Button variant="secondary" onClick={onLeave}>Stop watching</Button>}>{active.source.name}{Number.isFinite(active.source.size) && `, ${formatSize(active.source.size)}`}</PageHeading>
    <Card><ol className="steps">{steps.map((item, index) => <li key={item.id} className={index < step ? 'done' : index === step ? 'current' : ''} aria-current={index === step ? 'step' : undefined}>{item.label}</li>)}</ol></Card>
    <div className="grid live">
      <Card className="live-video"><div className="stage">{url ? <video src={url} autoPlay muted loop playsInline /> : <p className="stage-empty">{isDemo ? 'This example has no video.' : 'No preview for this video.'}</p>}<span className="scan-line" /><p className="stage-label">{steps[step].label}</p></div></Card>
      <Channel title="Picture channel" model="EfficientNet-B4" tone="picture" state={live?.picture} places={8} waiting={!isDemo && !health?.ffpp_ready ? 'Not installed' : waitingFor('picture')} />
      <Channel title="Voice channel" model={voiceModelName(health?.audio_model_version)} tone="voice" state={live?.voice} places={4} waiting={!isDemo && !health?.audio_ready ? 'Not installed' : waitingFor('voice')} />
    </div>
    <p className="hint">{isDemo ? 'These steps are simulated. The sample result you chose decides the score.' : 'You can open other pages while this runs. If you stop watching, the server still finishes the check and saves it in Video sessions.'}</p>
  </div>;
}
