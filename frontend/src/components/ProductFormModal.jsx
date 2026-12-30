import React from "react";
import { useEffect, useState } from 'react';
import { ApiError } from '../services/api.js';
import Icon from './Icons.jsx';

const fields = [
  ['name', 'Product name', 'text', true],
  ['sku', 'SKU', 'text', false],
  ['barcode', 'Barcode', 'text', false],
  ['category', 'Category', 'text', false],
  ['unit', 'Unit', 'text', true],
  ['selling_price', 'Selling price (₹)', 'number', true],
  ['cost_price', 'Cost price (₹)', 'number', false],
  ['reorder_level', 'Reorder level', 'number', false],
];

function initialValues(product) {
  return Object.fromEntries(fields.map(([key]) => [key, product?.[key] ?? '']));
}

function normalizedValue(key, value) {
  if (['selling_price', 'cost_price', 'reorder_level'].includes(key)) {
    return value === '' || value === null ? null : Number(value);
  }
  const trimmed = typeof value === 'string' ? value.trim() : value;
  return trimmed === '' ? null : trimmed;
}

function ProductFormModal({ product, onClose, onSave }) {
  const [values, setValues] = useState(() => initialValues(product));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const editing = Boolean(product);

  useEffect(() => {
    function handleKeyDown(event) {
      if (event.key === 'Escape' && !saving) onClose();
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose, saving]);

  function updateField(event) {
    setValues((current) => ({ ...current, [event.target.name]: event.target.value }));
  }

  async function submit(event) {
    event.preventDefault();
    setError('');
    const payload = {};
    for (const [key] of fields) {
      const next = normalizedValue(key, values[key]);
      if (editing) {
        const previous = normalizedValue(key, product[key]);
        if (next !== previous) payload[key] = next;
      } else {
        payload[key] = ['selling_price'].includes(key) ? String(values[key]).trim() : next;
      }
    }

    if (editing && Object.keys(payload).length === 0) {
      setError('There are no changes to save.');
      return;
    }

    setSaving(true);
    try {
      await onSave(payload);
    } catch (saveError) {
      setError(saveError instanceof ApiError ? saveError.message : 'Could not save this product. Please try again.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="modal-backdrop" onMouseDown={(event) => event.target === event.currentTarget && !saving && onClose()}>
      <section className="modal-panel" role="dialog" aria-modal="true" aria-labelledby="product-form-title">
        <div className="modal-heading">
          <div><span className="modal-kicker">CATALOGUE</span><h2 id="product-form-title">{editing ? 'Edit product' : 'Add product'}</h2><p>Keep the details your team needs to identify and price this item.</p></div>
          <button className="icon-button" onClick={onClose} disabled={saving} aria-label="Close form"><Icon name="close" /></button>
        </div>

        <form onSubmit={submit}>
          <div className="form-grid">
            {fields.map(([key, label, type, required]) => (
              <label className={`field ${key === 'name' ? 'field--wide' : ''}`} key={key}>
                <span>{label}{required && <b aria-hidden="true"> *</b>}</span>
                <input
                  name={key}
                  type={type}
                  value={values[key]}
                  onChange={updateField}
                  required={required}
                  min={type === 'number' ? '0' : undefined}
                  step={key === 'reorder_level' ? '0.001' : key.includes('price') ? '0.01' : undefined}
                  max={type === 'number' ? '9999999999.99' : undefined}
                  autoComplete="off"
                />
              </label>
            ))}
          </div>
          <p className="form-note">Stock is managed through inventory movements and can’t be edited here.</p>
          {error && <p className="form-error" role="alert">{error}</p>}
          <div className="modal-actions">
            <button type="button" className="button button--secondary" onClick={onClose} disabled={saving}>Cancel</button>
            <button type="submit" className="button button--primary" disabled={saving}>
              {saving && <span className="button-spinner" />}{saving ? 'Saving…' : editing ? 'Save changes' : 'Add product'}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

export default ProductFormModal;
