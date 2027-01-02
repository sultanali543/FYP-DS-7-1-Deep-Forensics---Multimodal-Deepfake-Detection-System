import VideoUploader from '../components/VideoUploader.jsx';
import { Card, Notice, PageHeading, Tag } from '../components/UI.jsx';
import { SCENARIOS } from '../mocks/analyses.js';
import { voiceModelName } from '../lib/channels.js';

export function ScenarioSelect({ scenario, setScenario, disabled }) {
  return <label className="field">Sample result<select value={scenario} onChange={(event) => setScenario(event.target.value)} disabled={disabled}>{SCENARIOS.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label>;
}

export default function UploadPage({ isDemo, health, scenario, setScenario, file, url, source, ready, error, fingerprint, submitting, onStart, onExample, ...uploader }) {
  const live = !isDemo && health?.ready === true;
  const models = [
    { name: 'EfficientNet-B4', text: health?.ffpp_model_version === 'ffpp-efficientnet-b4-faces' ? 'Picture, on face crops' : 'Picture, on 8 frames', ready: health?.ffpp_ready, tone: 'picture' },
    { name: voiceModelName(health?.audio_model_version), text: 'Voice, in 4-second sections', ready: health?.audio_ready, tone: 'voice' },
    { name: 'ResNet18', text: 'Finds faces and gives a comparison score', ready: live, tone: 'none' },
  ];
  return <div className="page">
    <PageHeading title="Single analysis">One recorded video, with its picture and voice evidence.</PageHeading>
    {isDemo && <Notice tone="amber">Demo mode. The sample result below decides the score, and your video is not analyzed. Follow README.md to start the connected app.</Notice>}
    {!isDemo && !health?.ready && <Notice tone="amber">{health?.reason || 'Connecting to the local models'}</Notice>}
    <div className="grid two">
      <Card><VideoUploader {...uploader} {...{ file, url, source, error, ready, onStart }} canStart={ready && !error && !submitting && (isDemo || live)} startLabel={submitting ? 'Starting' : isDemo ? 'Start demo' : 'Start analysis'} onExample={isDemo && !submitting ? onExample : null} /></Card>
      <Card title="What gets checked">
        <div className="model-list">{models.map((model) => <div key={model.name}><span><b className={`tone-${model.tone}`}>{model.name}</b><small>{model.text}</small></span><Tag tone={live && model.ready ? 'real' : 'none'}>{isDemo ? 'Not run in demo' : live && model.ready ? 'Ready' : 'Not installed'}</Tag></div>)}</div>
        {isDemo && <><ScenarioSelect {...{ scenario, setScenario }} /><p className="hint">{SCENARIOS.find((item) => item.id === scenario).description}</p></>}
        {file && <><h2 className="gap">SHA-256 fingerprint</h2><p className="mono">{fingerprint.status === 'complete' ? fingerprint.value : fingerprint.status === 'working' ? 'Calculating' : 'Not available in this browser'}</p><p className="hint">Made in this browser from your file. The result shows the server’s own fingerprint, and both should match. It is not a signature.</p></>}
        <p className="hint gap">{isDemo ? 'Videos stay in this browser in demo mode.' : 'Use one clearly visible face. The uploaded copy is deleted after the check, and your own file is not changed.'}</p>
      </Card>
    </div>
  </div>;
}
