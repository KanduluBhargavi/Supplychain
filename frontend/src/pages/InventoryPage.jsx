import React from 'react';
import { useEffect, useState } from 'react';
import Icon from '../components/Icons.jsx';
import InventoryOperationModal from '../components/InventoryOperationModal.jsx';
import Sidebar from '../components/Sidebar.jsx';
import { api } from '../services/api.js';

const PAGE_SIZE = 25;

function readMovementType(movement) {
  const value = movement.movement_type ?? movement.type;
  return typeof value === 'string' && value.trim() ? value.trim() : null;
}

function InventoryPage({ user, onLogout, onNavigate }) {
  const canManage = user.role === 'owner' || user.role === 'manager';
  const [activeTab, setActiveTab] = useState('stock');
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [movementProductId, setMovementProductId] = useState('');
  const [page, setPage] = useState(0);
  const [rows, setRows] = useState([]);
  const [storeProducts, setStoreProducts] = useState([]);
  const [activeProducts, setActiveProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadingOptions, setLoadingOptions] = useState(true);
  const [error, setError] = useState('');
  const [optionsError, setOptionsError] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);
  const [operation, setOperation] = useState('');
  const [toast, setToast] = useState('');

  useEffect(() => {
    const timeout = window.setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(0);
    }, 250);
    return () => window.clearTimeout(timeout);
  }, [searchInput]);

  useEffect(() => {
    let active = true;
    async function loadActiveProducts() {
      setLoadingOptions(true);
      setOptionsError('');
      try {
        const collected = [];
        let offset = 0;
        while (true) {
          const batch = await api.listInventoryStock({ limit: 100, offset });
          collected.push(...batch);
          if (batch.length < 100) break;
          offset += 100;
        }
        if (active) {
          setStoreProducts(collected);
          setActiveProducts(collected.filter((product) => product.is_active));
        }
      } catch (loadError) {
        if (active) setOptionsError(loadError.message || 'Could not load products for stock updates.');
      } finally {
        if (active) setLoadingOptions(false);
      }
    }
    loadActiveProducts();
    return () => { active = false; };
  }, [refreshKey]);

  useEffect(() => {
    let active = true;
    async function loadInventory() {
      setLoading(true);
      setError('');
      try {
        let data;
        if (activeTab === 'stock') {
          data = await api.listInventoryStock({ search, limit: PAGE_SIZE, offset: page * PAGE_SIZE });
        } else if (activeTab === 'low') {
          if (search) {
            const allLowStock = [];
            let offset = 0;
            while (true) {
              const batch = await api.listLowStock({ limit: 100, offset });
              allLowStock.push(...batch);
              if (batch.length < 100) break;
              offset += 100;
            }
            const matches = allLowStock.filter((product) => [product.name, product.sku, product.barcode].some((field) => field?.toLowerCase().includes(search.toLowerCase())));
            data = matches.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
          } else {
            data = await api.listLowStock({ limit: PAGE_SIZE, offset: page * PAGE_SIZE });
          }
        } else {
          if (search) {
            const allMovements = [];
            let offset = 0;
            while (true) {
              const batch = await api.listInventoryMovements({ productId: movementProductId || undefined, limit: 100, offset });
              allMovements.push(...batch);
              if (batch.length < 100) break;
              offset += 100;
            }
            const matches = allMovements.filter((movement) => [movement.product_name, readMovementType(movement), movement.user_name, movement.reason].some((field) => field?.toLowerCase().includes(search.toLowerCase())));
            data = matches.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
          } else {
            data = await api.listInventoryMovements({ productId: movementProductId || undefined, limit: PAGE_SIZE, offset: page * PAGE_SIZE });
          }
        }
        if (active) setRows(data);
      } catch (loadError) {
        if (active) setError(loadError.message || 'Could not load inventory.');
      } finally {
        if (active) setLoading(false);
      }
    }
    loadInventory();
    return () => { active = false; };
  }, [activeTab, search, movementProductId, page, refreshKey]);

  useEffect(() => {
    if (!toast) return undefined;
    const timeout = window.setTimeout(() => setToast(''), 3500);
    return () => window.clearTimeout(timeout);
  }, [toast]);

  function changeTab(tab) {
    setActiveTab(tab);
    setSearchInput('');
    setSearch('');
    setPage(0);
  }

  function refreshInventory() {
    setRefreshKey((current) => current + 1);
  }

  function onOperationSuccess(type) {
    setOperation('');
    setPage(0);
    refreshInventory();
    if (type === 'receipt') setToast('Stock received successfully. Product balances and purchase details have been updated.');
    else setToast('Stock adjustment saved. The movement history has been updated.');
  }

  const pageTitle = activeTab === 'stock' ? 'Stock overview' : activeTab === 'low' ? 'Low stock' : 'Movement history';

  return (
    <div className="app-shell">
      <Sidebar user={user} onLogout={onLogout} mobileOpen={mobileNavOpen} activePage="inventory" onNavigate={onNavigate} onClose={() => setMobileNavOpen(false)} />
      <main className="main-content" id="inventory">
        <header className="topbar">
          <button className="icon-button mobile-menu" onClick={() => setMobileNavOpen(true)} aria-label="Open navigation"><Icon name="grid" /></button>
          <div className="breadcrumbs"><span>Workspace</span><Icon name="chevron" size={14} /><strong>Inventory</strong></div>
          <div className="topbar-right">
            <span className="store-chip"><span className="store-chip-dot" />Store #{user.store_id}</span>
            <span className="topbar-avatar" title={`${user.role} account`}>{user.role.slice(0, 1).toUpperCase()}</span>
          </div>
        </header>

        <div className="page-content">
          <section className="page-heading inventory-page-heading">
            <div>
              <span className="page-eyebrow">YOUR STORE</span>
              <h1>Inventory management</h1>
              <p>Track stock levels, receive deliveries and record stock changes.</p>
            </div>
            {canManage && <div className="inventory-action-group">
              <button className="button button--secondary" onClick={() => setOperation('adjustment')} disabled={loadingOptions || Boolean(optionsError)}><Icon name="edit" size={17} /> Adjust stock</button>
              <button className="button button--primary" onClick={() => setOperation('receipt')} disabled={loadingOptions || Boolean(optionsError)}><Icon name="plus" size={17} /> Receive stock</button>
            </div>}
          </section>

          {optionsError && canManage && <div className="inventory-inline-error" role="alert">{optionsError} <button className="text-button" onClick={refreshInventory}>Try again</button></div>}

          <section className="inventory-panel" aria-labelledby="inventory-table-title">
            <div className="inventory-tabs" role="tablist" aria-label="Inventory views">
              <button role="tab" aria-selected={activeTab === 'stock'} className={activeTab === 'stock' ? 'inventory-tab inventory-tab--active' : 'inventory-tab'} onClick={() => changeTab('stock')}><Icon name="package" size={17} />Stock overview</button>
              <button role="tab" aria-selected={activeTab === 'low'} className={activeTab === 'low' ? 'inventory-tab inventory-tab--active' : 'inventory-tab'} onClick={() => changeTab('low')}><Icon name="alert" size={17} />Low stock</button>
              {canManage && <button role="tab" aria-selected={activeTab === 'movements'} className={activeTab === 'movements' ? 'inventory-tab inventory-tab--active' : 'inventory-tab'} onClick={() => changeTab('movements')}><Icon name="more" size={17} />Movement history</button>}
            </div>

            <div className="inventory-view-heading">
              <div><h2 id="inventory-table-title">{pageTitle}</h2><p>{activeTab === 'low' ? 'Active products at or below their reorder level.' : activeTab === 'movements' ? 'A store-scoped record of stock coming in and going out.' : 'Current stock balances for your store products.'}</p></div>
              <span className="result-count">{loading ? 'Loading…' : `${rows.length} shown`}</span>
            </div>

            <div className="inventory-toolbar">
              <label className="search-box inventory-search">
                <Icon name="search" size={18} />
                <input type="search" placeholder={activeTab === 'movements' ? 'Search movement history' : 'Search name, SKU or barcode'} value={searchInput} onChange={(event) => setSearchInput(event.target.value)} aria-label="Search inventory" />
                {searchInput && <button type="button" className="search-clear" onClick={() => setSearchInput('')} aria-label="Clear search"><Icon name="close" size={16} /></button>}
              </label>
              {activeTab === 'movements' && <label className="filter-select"><Icon name="filter" size={17} /><select aria-label="Filter movement history by product" value={movementProductId} onChange={(event) => { setMovementProductId(event.target.value); setPage(0); }}><option value="">All products</option>{storeProducts.map((product) => <option key={product.id} value={product.id}>{product.name}{product.is_active ? '' : ' (inactive)'}</option>)}</select><Icon name="down" size={15} /></label>}
              {activeTab === 'movements' && <span className="inventory-role-note">Owner / manager view</span>}
            </div>

            {loading ? (
              <div className="table-state" aria-live="polite"><span className="spinner" /><strong>Loading inventory</strong><span>Fetching the latest stock information…</span></div>
            ) : error ? (
              <div className="table-state table-state--error"><span className="state-icon"><Icon name="alert" /></span><strong>We couldn’t load inventory</strong><span>{error}</span><button className="button button--secondary" onClick={refreshInventory}>Try again</button></div>
            ) : rows.length === 0 ? (
              <div className="table-state"><span className="empty-box"><Icon name={activeTab === 'low' ? 'check' : 'package'} /></span><strong>{activeTab === 'low' ? 'No low-stock products' : activeTab === 'movements' ? 'No movement records found' : 'No stock records found'}</strong><span>{activeTab === 'low' ? 'Products at or below their reorder level will appear here.' : 'Try a different search or check back after an inventory update.'}</span></div>
            ) : activeTab === 'movements' ? (
              <div className="table-scroll"><table className="inventory-table inventory-movement-table"><thead><tr><th>Product</th><th>Movement</th><th className="numeric">Quantity change</th><th>User</th><th>Date</th><th>Reason / details</th></tr></thead><tbody>
                {rows.map((movement) => <tr key={movement.id}>
                  <td><strong className="inventory-product-name">{movement.product_name}</strong></td>
                  <td>{(() => {
                    const movementType = readMovementType(movement);
                    return <span className={`movement-pill${movementType ? ` movement-pill--${movementType}` : ' movement-pill--unavailable'}`}>
                      {movementType ? movementType.replaceAll('_', ' ') : 'Movement type not provided'}
                    </span>;
                  })()}</td>
                  <td className={`numeric movement-quantity ${Number(movement.quantity_change) < 0 ? 'movement-quantity--negative' : 'movement-quantity--positive'}`}>{Number(movement.quantity_change) > 0 ? '+' : ''}{movement.quantity_change}</td>
                  <td>{movement.user_name || 'System'}</td>
                  <td>{new Date(movement.occurred_at).toLocaleString()}</td>
                  <td className="inventory-reason">{movement.reason || '—'}</td>
                </tr>)}
              </tbody></table></div>
            ) : (
              <div className="table-scroll"><table className="inventory-table"><thead><tr><th>Product</th><th>SKU</th><th className="numeric">Current stock</th><th className="numeric">Reorder level</th>{activeTab === 'low' && <th>Status</th>}</tr></thead><tbody>
                {rows.map((product) => {
                  const isLow = product.reorder_level !== null && Number(product.current_stock) <= Number(product.reorder_level);
                  return <tr key={product.id} className={isLow ? 'inventory-row--low' : ''}>
                    <td><strong className="inventory-product-name">{product.name}</strong>{!product.is_active && <span className="inventory-inactive-label">Inactive</span>}</td>
                    <td>{product.sku || '—'}</td>
                    <td className={`numeric inventory-stock-value${isLow ? ' inventory-stock-value--low' : ''}`}>{product.current_stock} <span>{product.unit}</span></td>
                    <td className="numeric">{product.reorder_level ?? '—'}{product.reorder_level !== null && <span className="inventory-unit"> {product.unit}</span>}</td>
                    {activeTab === 'low' && <td><span className="low-stock-pill"><span />Reorder soon</span></td>}
                  </tr>;
                })}
              </tbody></table></div>
            )}

            {!loading && !error && rows.length > 0 && <div className="pagination-bar">
              <span>Page {page + 1}</span>
              <div className="pagination-controls">
                <button className="button button--pagination" onClick={() => setPage((current) => Math.max(0, current - 1))} disabled={page === 0}>Previous</button>
                <span>Page {page + 1}</span>
                <button className="button button--pagination" onClick={() => setPage((current) => current + 1)} disabled={rows.length < PAGE_SIZE}>Next</button>
              </div>
            </div>}
          </section>

          <footer className="page-footer"><span>SupplyChain AI</span><span>Inventory data is scoped to your authenticated store.</span></footer>
        </div>
      </main>

      {operation && <InventoryOperationModal type={operation} products={activeProducts} onClose={() => setOperation('')} onSuccess={onOperationSuccess} />}
      {toast && <div className="toast-message" role="status"><span className="toast-check"><Icon name="check" size={15} /></span>{toast}</div>}
    </div>
  );
}

export default InventoryPage;
