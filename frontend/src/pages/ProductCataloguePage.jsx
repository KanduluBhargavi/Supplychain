import React from "react";
import { useEffect, useMemo, useState } from 'react';
import ConfirmDialog from '../components/ConfirmDialog.jsx';
import Icon from '../components/Icons.jsx';
import ProductFormModal from '../components/ProductFormModal.jsx';
import ProductImportModal from '../components/ProductImportModal.jsx';
import ProductTable from '../components/ProductTable.jsx';
import Sidebar from '../components/Sidebar.jsx';
import { api, ApiError } from '../services/api.js';

const PAGE_SIZE = 25;

function MetricCard({ label, value, tone, icon }) {
  return (
    <article className="metric-card">
      <span className={`metric-icon metric-icon--${tone}`}><Icon name={icon} size={19} /></span>
      <div className="metric-copy"><span>{label}</span><strong>{value}</strong></div>
      <span className={`metric-accent metric-accent--${tone}`} />
    </article>
  );
}

function ProductCataloguePage({ user, onLogout, onNavigate }) {
  const [products, setProducts] = useState([]);
  const [allProducts, setAllProducts] = useState([]);
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [includeInactive, setIncludeInactive] = useState(false);
  const [page, setPage] = useState(0);
  const [loadingProducts, setLoadingProducts] = useState(true);
  const [catalogueError, setCatalogueError] = useState('');
  const [statsError, setStatsError] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);
  const [modalProduct, setModalProduct] = useState(null);
  const [formOpen, setFormOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [deactivateTarget, setDeactivateTarget] = useState(null);
  const [deactivating, setDeactivating] = useState(false);
  const [deactivateError, setDeactivateError] = useState('');
  const [toast, setToast] = useState('');
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const canManage = user.role === 'owner' || user.role === 'manager';

  useEffect(() => {
    const timeout = window.setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(0);
    }, 280);
    return () => window.clearTimeout(timeout);
  }, [searchInput]);

  useEffect(() => {
    let active = true;
    setLoadingProducts(true);
    setCatalogueError('');
    api.listProducts({ search, category, includeInactive, limit: PAGE_SIZE, offset: page * PAGE_SIZE })
      .then((data) => { if (active) setProducts(data); })
      .catch((error) => { if (active) setCatalogueError(error.message); })
      .finally(() => { if (active) setLoadingProducts(false); });
    return () => { active = false; };
  }, [search, category, includeInactive, page, refreshKey]);

  useEffect(() => {
    let active = true;
    async function loadSummary() {
      setStatsError('');
      try {
        const collected = [];
        let offset = 0;
        while (true) {
          const batch = await api.listProducts({ includeInactive: true, limit: 100, offset });
          collected.push(...batch);
          if (batch.length < 100) break;
          offset += 100;
        }
        if (active) setAllProducts(collected);
      } catch (error) {
        if (active) setStatsError(error.message);
      }
    }
    loadSummary();
    return () => { active = false; };
  }, [refreshKey]);

  useEffect(() => {
    if (!toast) return undefined;
    const timeout = window.setTimeout(() => setToast(''), 3200);
    return () => window.clearTimeout(timeout);
  }, [toast]);

  const activeCount = allProducts.filter((product) => product.is_active).length;
  const inactiveCount = allProducts.length - activeCount;
  const categories = useMemo(
    () => [...new Set(allProducts.map((product) => product.category).filter(Boolean))].sort((a, b) => a.localeCompare(b)),
    [allProducts],
  );

  function refreshCatalogue() {
    setRefreshKey((current) => current + 1);
  }

  async function saveProduct(payload) {
    if (modalProduct) await api.updateProduct(modalProduct.id, payload);
    else await api.createProduct(payload);
    setFormOpen(false);
    setModalProduct(null);
    setPage(0);
    refreshCatalogue();
    setToast(modalProduct ? 'Product details updated.' : 'Product added to your catalogue.');
  }

  async function confirmDeactivation() {
    if (!deactivateTarget) return;
    setDeactivating(true);
    setDeactivateError('');
    try {
      await api.deactivateProduct(deactivateTarget.id);
      setDeactivateTarget(null);
      refreshCatalogue();
      setToast(`${deactivateTarget.name} was deactivated.`);
    } catch (error) {
      setDeactivateError(error instanceof ApiError ? error.message : 'Could not deactivate the product.');
    } finally {
      setDeactivating(false);
    }
  }

  function openEdit(product) {
    setModalProduct(product);
    setFormOpen(true);
  }

  function openCreate() {
    setModalProduct(null);
    setFormOpen(true);
  }

  return (
    <div className="app-shell">
      <Sidebar user={user} onLogout={onLogout} mobileOpen={mobileNavOpen} activePage="products" onNavigate={onNavigate} onClose={() => setMobileNavOpen(false)} />
      <main className="main-content" id="products">
        <header className="topbar">
          <button className="icon-button mobile-menu" onClick={() => setMobileNavOpen(true)} aria-label="Open navigation"><Icon name="grid" /></button>
          <div className="breadcrumbs"><span>Workspace</span><Icon name="chevron" size={14} /><strong>Products</strong></div>
          <div className="topbar-right">
            <span className="store-chip"><span className="store-chip-dot" />Store #{user.store_id}</span>
            <span className="topbar-avatar" title={`${user.role} account`}>{user.role.slice(0, 1).toUpperCase()}</span>
          </div>
        </header>

        <div className="page-content">
          <section className="page-heading">
            <div>
              <span className="page-eyebrow">YOUR STORE</span>
              <h1>Product catalogue</h1>
              <p>Manage product details, pricing and catalogue status in one place.</p>
            </div>
            {canManage && <div className="catalogue-heading-actions">
              <button className="button button--secondary import-products-button" onClick={() => setImportOpen(true)}><Icon name="package" size={17} /> Import products</button>
              <button className="button button--primary add-product-button" onClick={openCreate}><Icon name="plus" size={18} /> Add product</button>
            </div>}
          </section>

          <section className="metrics-grid" aria-label="Product summary">
            <MetricCard label="All products" value={statsError ? '—' : allProducts.length} tone="green" icon="box" />
            <MetricCard label="Active products" value={statsError ? '—' : activeCount} tone="blue" icon="check" />
            <MetricCard label="Inactive products" value={statsError ? '—' : inactiveCount} tone="amber" icon="package" />
            {statsError && <span className="stats-note" role="status">Summary unavailable: {statsError}</span>}
          </section>

          <section className="catalogue-panel" aria-labelledby="catalogue-title">
            <div className="catalogue-heading">
              <div><h2 id="catalogue-title">All products</h2><p>Catalogue details for Store #{user.store_id}</p></div>
              <span className="result-count">{loadingProducts ? 'Loading…' : `${products.length} shown`}</span>
            </div>

            <div className="catalogue-toolbar">
              <label className="search-box">
                <Icon name="search" size={18} />
                <input type="search" placeholder="Search name, SKU or barcode" value={searchInput} onChange={(event) => setSearchInput(event.target.value)} aria-label="Search products by name, SKU or barcode" />
                {searchInput && <button type="button" className="search-clear" onClick={() => setSearchInput('')} aria-label="Clear search"><Icon name="close" size={16} /></button>}
              </label>
              <label className="filter-select"><Icon name="filter" size={17} /><select aria-label="Filter by category" value={category} onChange={(event) => { setCategory(event.target.value); setPage(0); }}><option value="">All categories</option>{categories.map((item) => <option key={item} value={item}>{item}</option>)}</select><Icon name="down" size={15} /></label>
              <label className="inactive-toggle"><input type="checkbox" checked={includeInactive} onChange={(event) => { setIncludeInactive(event.target.checked); setPage(0); }} /><span className="toggle-track" /><span>Include inactive</span></label>
            </div>

            <ProductTable
              products={products}
              loading={loadingProducts}
              error={catalogueError}
              onRetry={refreshCatalogue}
              onEdit={openEdit}
              onDeactivate={(product) => { setDeactivateTarget(product); setDeactivateError(''); }}
              onAdd={openCreate}
              canManage={canManage}
            />

            <div className="pagination-bar">
              <span>{loadingProducts ? ' ' : products.length ? `Showing ${page * PAGE_SIZE + 1}–${page * PAGE_SIZE + products.length}` : 'No results on this page'}</span>
              <div className="pagination-controls">
                <button className="button button--pagination" onClick={() => setPage((current) => Math.max(0, current - 1))} disabled={page === 0 || loadingProducts}>Previous</button>
                <span>Page {page + 1}</span>
                <button className="button button--pagination" onClick={() => setPage((current) => current + 1)} disabled={loadingProducts || products.length < PAGE_SIZE}>Next</button>
              </div>
            </div>
          </section>

          <footer className="page-footer"><span>SupplyChain AI</span><span>Catalogue data is scoped to your authenticated store.</span></footer>
        </div>
      </main>

      {formOpen && <ProductFormModal product={modalProduct} onClose={() => { setFormOpen(false); setModalProduct(null); }} onSave={saveProduct} />}
      {importOpen && <ProductImportModal onClose={() => setImportOpen(false)} onImported={() => { setPage(0); refreshCatalogue(); }} />}
      <ConfirmDialog product={deactivateTarget} busy={deactivating} error={deactivateError} onCancel={() => !deactivating && setDeactivateTarget(null)} onConfirm={confirmDeactivation} />
      {toast && <div className="toast-message" role="status"><span className="toast-check"><Icon name="check" size={15} /></span>{toast}</div>}
    </div>
  );
}

export default ProductCataloguePage;
