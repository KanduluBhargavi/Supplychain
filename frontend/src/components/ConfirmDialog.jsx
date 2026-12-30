import React from "react";
import Icon from './Icons.jsx';

function ConfirmDialog({ product, busy, error, onCancel, onConfirm }) {
  if (!product) return null;
  return (
    <div className="modal-backdrop" onMouseDown={(event) => event.target === event.currentTarget && !busy && onCancel()}>
      <section className="confirm-panel" role="dialog" aria-modal="true" aria-labelledby="deactivate-title">
        <span className="confirm-icon"><Icon name="alert" size={23} /></span>
        <button className="icon-button confirm-close" onClick={onCancel} disabled={busy} aria-label="Close confirmation"><Icon name="close" /></button>
        <h2 id="deactivate-title">Deactivate this product?</h2>
        <p><strong>{product.name}</strong> will be hidden from the active catalogue. Its sales history and stock record will remain.</p>
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="modal-actions">
          <button className="button button--secondary" onClick={onCancel} disabled={busy}>Keep product</button>
          <button className="button button--danger" onClick={onConfirm} disabled={busy}>{busy ? 'Deactivating…' : 'Deactivate'}</button>
        </div>
      </section>
    </div>
  );
}

export default ConfirmDialog;
