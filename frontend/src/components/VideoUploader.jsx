import { useEffect, useRef, useState } from 'react';
import Icon from './Icon.jsx';
import { Button } from './UI.jsx';
import { formatSize, formatDuration } from '../lib/utils.js';

export default function VideoUploader({ file, url, source, error, ready, canStart, startLabel, onStart, onExample, onSelect, onBatchSelect, onReady, onInvalid, onRemove }) {
  const input = useRef(null);
  const [dragging, setDragging] = useState(false);
  const dragDepth = useRef(0);
  useEffect(() => {
    if (!file || ready || error || !url) return undefined;
    const timeout = setTimeout(() => onInvalid('The video preview could not load. Try another MP4 encoded for browser playback.'), 12000);
    return () => clearTimeout(timeout);
  }, [file, url, ready, error, onInvalid]);

  function receiveFiles(files) {
    if (files.length > 1) { onBatchSelect(Array.from(files)); return; }
    if (files[0]) onSelect(files[0]);
  }
  function loaded(event) {
    const video = event.currentTarget;
    if (!Number.isFinite(video.duration) || video.duration <= 0) onInvalid('This video has no readable duration. Choose another MP4.');
    else onReady({ duration: video.duration, width: video.videoWidth, height: video.videoHeight });
  }

  return <>
    <input ref={input} id="video-file" className="visually-hidden" tabIndex={-1} type="file" accept="video/mp4,.mp4" multiple aria-label="Choose one or more MP4 videos" onChange={(event) => { receiveFiles(event.target.files); event.target.value = ''; }} />
    {file && url ? <>
      <div className="stage"><video key={url} src={url} controls playsInline preload="metadata" onLoadedMetadata={loaded} onError={() => onInvalid('This video cannot be played in your browser. Try an MP4 with H.264 video encoding.')} /></div>
      <div className="selected-file"><div><h2 title={file.name}>{file.name}</h2><p className="hint">{formatSize(file.size)}, {ready ? formatDuration(source?.duration) : error ? 'preview unavailable' : 'loading preview'}</p></div>
        <div className="row"><Button variant="ghost" onClick={() => input.current.click()}>Choose another</Button><Button variant="secondary" onClick={onRemove}>Remove</Button><Button onClick={onStart} disabled={!canStart}>{startLabel}</Button></div></div>
    </> : <div className={`drop drop-tall ${dragging ? 'dragging' : ''}`} onDragEnter={(event) => { event.preventDefault(); dragDepth.current += 1; setDragging(true); }} onDragOver={(event) => event.preventDefault()} onDragLeave={(event) => { event.preventDefault(); dragDepth.current -= 1; if (dragDepth.current <= 0) setDragging(false); }} onDrop={(event) => { event.preventDefault(); dragDepth.current = 0; setDragging(false); receiveFiles(event.dataTransfer.files); }}>
      <Icon name="upload" size={30} /><h2>{dragging ? 'Drop it here' : 'Drop a KYC video here'}</h2><p>MP4, up to 50 MB and 60 seconds. Several files start a batch.</p>
      <div className="row"><Button onClick={() => input.current.click()}>Choose video</Button>{onExample && <Button variant="secondary" onClick={onExample}>Try an example</Button>}</div></div>}
    {error && <p className="field-error" role="alert">{error}</p>}
  </>;
}
