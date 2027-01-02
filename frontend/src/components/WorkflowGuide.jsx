import { Notice } from './UI.jsx';

export default function WorkflowGuide({ isDemo, audioReady = false }) {
  return <div className="guide">
    <ol>
      <li><strong>Add a video.</strong> {isDemo ? 'Use an MP4 or try the example.' : 'Use an MP4 up to 50 MB and 60 seconds, with one clearly visible face. For a live call, open Call analysis.'}</li>
      <li><strong>Start the check.</strong> {isDemo ? 'The sample result you choose decides the score.' : `EfficientNet-B4 scores the picture and ${audioReady ? 'the voice model scores the voice' : 'the voice model is not installed here'}. Scores appear as each part finishes.`}</li>
      <li><strong>Read the evidence.</strong> Compare the original with the heatmap, look at each frame and voice section, then read the reason.</li>
      <li><strong>Keep a record.</strong> Download the PDF report, print a summary or export JSON.</li>
    </ol>
    <dl><dt className="tone-real">Real</dt><dd>Both models gave a low fake signal. It does not verify who the person is.</dd><dt className="tone-mid">Suspicious</dt><dd>A score is borderline or missing, or only the voice looks fake. A person must decide.</dd><dt className="tone-fake">Fake</dt><dd>The picture model found a strong fake signal. It is a prediction, not proof.</dd></dl>
    <Notice>{isDemo ? 'Demo scores are fixed examples. Follow README.md to start the connected app and run the trained models.' : 'The models are experimental and make mistakes in both directions. Limits are provisional and reports are not digitally signed.'}</Notice>
    {!isDemo && <p className="hint">The server deletes its copy of the video after every check, including failed ones. Results are saved on this computer. The video, heatmaps and spectrogram stay in this browser tab until you reload it.</p>}
  </div>;
}
