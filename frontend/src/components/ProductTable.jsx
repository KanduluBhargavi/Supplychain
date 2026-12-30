import React from "react";
import Icon from './Icons.jsx';

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 });
const quantity = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 3 });

function money(value) {
  return value === null || value === undefined ? '—' : inr.format(Number(value));
}

function ProductTable({ products, loading, error, onRetry, onEdit, onDeactivate, onAdd, canManage }) {
  if (loading) {
    return <div className="table-state" aria-live="polite"><span className="spinner" /><strong>Loading catalogue</strong><span>Fetching products for your store…</span></div>;
  }

  if (error) {
    return <div className="table-state table-state--error"><span className="state-icon"><Icon name="alert" /></span><strong>We couldn’t load the catalogue</strong><span>{error}</span><button className="button button--secondary" onClick={onRetry}>Try again</button></div>;
  }

  if (products.length === 0) {
    return (
      <div className="table-state">
        <span className="empty-box"><Icon name="package" size={25} /></span>
        <strong>No products found</strong>
        <span>Try another search or add your first product to this catalogue.</span>
        {canManage && <button className="button button--primary" onClick={onAdd}><Icon name="plus" size={17} /> Add product</button>}
      </div>
    );
  }

  return (
    <div className="table-scroll">
      <table className="product-table">
        <thead>
          <tr>
            <th>Product</th><th>SKU</th><th>Barcode</th><th>Category</th><th>Unit</th>
            <th className="numeric">Selling price</th><th className="numeric">Cost</th>
            <th className="numeric">Stock</th><th className="numeric">Reorder at</th><th>Status</th>{canManage && <th className="actions-heading">Actions</th>}
          </tr>
        </thead>
        <tbody>
          {products.map((product) => (
            <tr key={product.id}>
              <td><div className="product-name-cell"><span className="product-thumb"><Icon name="package" size={18} /></span><strong>{product.name}</strong></div></td>
              <td className="muted-cell">{product.sku || '—'}</td>
              <td className="muted-cell">{product.barcode || '—'}</td>
              <td>{product.category || 'Uncategorized'}</td>
              <td><span className="unit-tag">{product.unit}</span></td>
              <td className="numeric price-cell">{money(product.selling_price)}</td>
              <td className="numeric muted-cell">{money(product.cost_price)}</td>
              <td className="numeric">{quantity.format(Number(product.current_stock))}</td>
              <td className="numeric muted-cell">{product.reorder_level === null ? '—' : quantity.format(Number(product.reorder_level))}</td>
              <td><span className={`status-pill ${product.is_active ? 'status-pill--active' : 'status-pill--inactive'}`}><span />{product.is_active ? 'Active' : 'Inactive'}</span></td>
              {canManage && <td>
                <div className="row-actions">
                  <button className="icon-button row-action" onClick={() => onEdit(product)} aria-label={`Edit ${product.name}`} title="Edit product"><Icon name="edit" size={17} /></button>
                  {product.is_active && <button className="text-action" onClick={() => onDeactivate(product)}>Deactivate</button>}
                </div>
              </td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default ProductTable;
