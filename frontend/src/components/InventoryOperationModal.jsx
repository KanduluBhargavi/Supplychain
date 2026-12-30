import React from 'react';
import { useEffect, useState } from 'react';
import { ApiError, api } from '../services/api.js';
import Icon from './Icons.jsx';

function InventoryOperationModal({ type, products, onClose, onSuccess }) {
  const isReceipt = type === 'receipt';
  const [productId, setProductId] = useState(products[0] ? String(products[0].id) : '');
  const [quantity, setQuantity] = useState('');
  const [unitCost, setUnitCost] = useState('');
  const [supplierId, setSupplierId] = useState('');
  const [invoiceNumber, setInvoiceNumber] = useState('');
  const [reason, setReason] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const selectedProduct = products.find((product) => String(product.id) === productId);

  useEffect(() => {
    function handleKeyDown(event) {
      if (event.key === 'Escape' && !saving) onClose();
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose, saving]);

  async function submit(event) {
    event.preventDefault();
    if (saving) return;
    setSaving(true);
    setError('');
    try {
      let result;
      if (isReceipt) {
        const payload = {
          items: [{ product_id: Number(productId), quantity, unit_cost: unitCost }],
        };
        if (supplierId.trim()) payload.supplier_id = Number(supplierId);
        if (invoiceNumber.trim()) payload.supplier_invoice_number = invoiceNumber.trim();
        result = await api.receiveStock(payload);
      } else {
        result = await api.adjustStock({ product_id: Number(productId), quantity_change: quantity, reason: reason.trim() });
      }
      onSuccess(isReceipt ? 'receipt' : 'adjustment', result);
    } catch (requestError) {
      if (requestError instanceof ApiError && requestError.status === 401) {
        setError('Your session has expired. Please sign in again.');
      } else if (requestError instanceof ApiError && requestError.status === 403) {
        setError('Only store owners and managers can change stock.');
      } else {
        setError(requestError.message || 'The stock change could not be saved. Please try again.');
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="modal-backdrop" onMouseDown={(event) => event.target === event.currentTarget && !saving && onClose()}>
      <section className="modal-panel inventory-operation-modal" role="dialog" aria-modal="true" aria-labelledby="inventory-operation-title">
        <div className="modal-heading">
          <div>
            <span className="modal-kicker">INVENTORY</span>
            <h2 id="inventory-operation-title">{isReceipt ? 'Receive stock' : 'Adjust stock'}</h2>
            <p>{isReceipt ? 'Record a delivery and add the received quantity to your stock.' : 'Record a stock count correction or loss with a clear reason.'}</p>
          </div>
          <button className="icon-button" type="button" onClick={onClose} disabled={saving} aria-label="Close form"><Icon name="close" /></button>
        </div>

        {products.length === 0 ? (
          <div className="inventory-empty-products" role="status">There are no active products available for this stock change.</div>
        ) : (
          <form onSubmit={submit}>
            <div className="inventory-form-grid">
              <label className="field inventory-field-wide">
                <span>Product <b aria-hidden="true">*</b></span>
                <select value={productId} onChange={(event) => setProductId(event.target.value)} required>
                  {products.map((product) => <option key={product.id} value={product.id}>{product.name}{product.sku ? ` · ${product.sku}` : ''}</option>)}
                </select>
              </label>

              {selectedProduct && <p className="inventory-current-stock">Current stock: <strong>{selectedProduct.current_stock} {selectedProduct.unit}</strong></p>}

              <label className="field">
                <span>{isReceipt ? 'Quantity received' : 'Quantity change (+ or −)'} <b aria-hidden="true">*</b></span>
                <input type="number" min={isReceipt ? '0.001' : undefined} step="0.001" value={quantity} onChange={(event) => setQuantity(event.target.value)} required placeholder={isReceipt ? 'e.g. 12.500' : 'e.g. -0.500'} />
              </label>

              {isReceipt ? (
                <label className="field">
                  <span>Unit cost (₹) <b aria-hidden="true">*</b></span>
                  <input type="number" min="0" step="0.01" value={unitCost} onChange={(event) => setUnitCost(event.target.value)} required placeholder="e.g. 85.00" />
                </label>
              ) : (
                <label className="field inventory-field-wide">
                  <span>Reason <b aria-hidden="true">*</b></span>
                  <textarea value={reason} onChange={(event) => setReason(event.target.value)} required maxLength={500} rows={3} placeholder="For example: damaged item or stock count correction" />
                </label>
              )}

              {isReceipt && <>
                <label className="field">
                  <span>Supplier ID <small>(optional)</small></span>
                  <input type="number" min="1" step="1" value={supplierId} onChange={(event) => setSupplierId(event.target.value)} placeholder="Supplier ID" />
                </label>
                <label className="field">
                  <span>Supplier invoice number <small>(optional)</small></span>
                  <input type="text" maxLength={100} value={invoiceNumber} onChange={(event) => setInvoiceNumber(event.target.value)} placeholder="Invoice number" />
                </label>
                <p className="inventory-form-note inventory-field-wide">Stock and purchase details are saved together. A supplier ID must belong to your store.</p>
              </>}
            </div>

            {error && <p className="form-error" role="alert">{error}</p>}
            <div className="modal-actions">
              <button type="button" className="button button--secondary" onClick={onClose} disabled={saving}>Cancel</button>
              <button type="submit" className="button button--primary" disabled={saving || !productId}>
                {saving && <span className="button-spinner" />}{saving ? 'Saving…' : isReceipt ? 'Receive stock' : 'Save adjustment'}
              </button>
            </div>
          </form>
        )}
      </section>
    </div>
  );
}

export default InventoryOperationModal;
