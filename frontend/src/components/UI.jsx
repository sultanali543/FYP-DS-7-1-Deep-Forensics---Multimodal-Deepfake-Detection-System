import { useEffect, useRef } from 'react';
import Icon from './Icon.jsx';

export function Button({ children, icon, variant = 'primary', className = '', ...props }) {
  return <button type="button" className={`button button-${variant} ${className}`} {...props}>{icon && <Icon name={icon} size={18} />}{children}</button>;
}

export function Tag({ tone = 'none', children }) { return <span className={`tag tone-${tone}`}>{children}</span>; }

export function VerdictBadge({ verdict, status }) {
  if (status === 'failed') return <Tag tone="none">Failed</Tag>;
  if (status === 'insufficient_evidence') return <Tag tone="none">Not enough evidence</Tag>;
  const known = { REAL: ['real', 'Real'], SUSPICIOUS: ['mid', 'Suspicious'], FAKE: ['fake', 'Fake'] }[verdict];
  return known ? <Tag tone={known[0]}>{known[1]}</Tag> : <Tag>No final result</Tag>;
}

export function PageHeading({ title, children, action }) {
  return <div className="page-heading"><div><h1>{title}</h1>{children && <p>{children}</p>}</div>{action && <div className="row">{action}</div>}</div>;
}

export function Notice({ children, tone = 'info' }) {
  return <div className={`notice notice-${tone}`} role={tone === 'danger' ? 'alert' : 'note'}><Icon name={tone === 'info' ? 'info' : 'warning'} size={19} /><div>{children}</div></div>;
}

export function Card({ title, action, className = '', children, ...props }) {
  return <section className={`glass card ${className}`} {...props}>{(title || action) && <div className="card-head">{title && <h2>{title}</h2>}{action}</div>}{children}</section>;
}

export function Modal({ title, children, onClose, footer }) {
  const dialog = useRef(null);
  useEffect(() => {
    const element = dialog.current;
    element.showModal();
    return () => element.close();
  }, []);
  return <dialog ref={dialog} className="modal" aria-label={title} onCancel={(event) => { event.preventDefault(); onClose(); }} onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}><div className="modal-header"><h2>{title}</h2><button className="icon-button" type="button" aria-label="Close dialog" onClick={onClose}><Icon name="close" /></button></div><div className="modal-body">{children}</div>{footer && <div className="modal-footer">{footer}</div>}</dialog>;
}
