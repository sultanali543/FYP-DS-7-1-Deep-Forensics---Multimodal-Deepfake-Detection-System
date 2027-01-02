import Icon from './Icon.jsx';
import { voiceModelName } from '../lib/channels.js';

export const PAGES = [
  { id: 'overview', name: 'Dashboard', icon: 'grid' },
  { id: 'upload', name: 'Single analysis', icon: 'video' },
  { id: 'batch', name: 'Batch analysis', icon: 'batch' },
  { id: 'call', name: 'Call analysis', icon: 'call' },
  { id: 'history', name: 'Video sessions', icon: 'list' },
];

export default function AppLayout({ children, view, isDemo, health, historyCount, busy, activity, onNavigate, onHelp, onSearch }) {
  const section = PAGES.some((page) => page.id === view) ? view : view === 'processing' ? 'upload' : null;
  const ready = !isDemo && health?.ready === true;
  const status = isDemo ? 'Demo, no model runs' : ready ? 'Models ready' : health ? 'Models unavailable' : 'Connecting';
  const model = (installed) => isDemo ? 'Not used' : installed ? 'Ready' : ready ? 'Not installed' : '-';
  return <div className="app-shell">
    <a href="#main-content" className="skip-link">Skip to content</a>
    <aside className="sidebar glass">
      <button type="button" className="brand" onClick={() => onNavigate('overview')} aria-label="Deep Forensics dashboard"><span className="brand-mark"><Icon name="logo" size={21} /></span>Deep Forensics</button>
      <nav aria-label="Main navigation">{PAGES.map((page) => <button type="button" key={page.id} className={`nav-item nav-${page.id}`} disabled={busy} onClick={() => onNavigate(page.id)} aria-current={section === page.id ? 'page' : undefined}><Icon name={page.icon} size={20} />{page.name}{page.id === 'history' && <span>{historyCount}</span>}{activity[page.id] && <span className="nav-live">{activity[page.id]}</span>}</button>)}</nav>
      <div className="model-card"><strong><i className={ready ? 'on' : ''} />{status}</strong>
        <div className="tone-picture"><span>EfficientNet-B4</span><b>{model(health?.ffpp_ready)}</b></div>
        <div className="tone-voice"><span>{voiceModelName(health?.audio_model_version)}</span><b>{model(health?.audio_ready)}</b></div>
        <div><span>ResNet18, comparison</span><b>{model(ready)}</b></div></div>
    </aside>
    <div className="main-shell">
      <header className="topbar">
        <button type="button" className="find" onClick={onSearch} disabled={busy}><Icon name="search" size={19} />Search pages and sessions<kbd>Ctrl K</kbd></button>
        <span className="top-status"><i className={ready ? 'on' : ''} />{status}</span>
        <button type="button" className="button button-secondary" onClick={onHelp}>Guide</button>
      </header>
      <main id="main-content" tabIndex={-1}>{children}</main>
      <footer className="app-footer">Research prototype. Scores can be wrong and do not verify identity. A person should review every video.</footer>
    </div>
  </div>;
}
