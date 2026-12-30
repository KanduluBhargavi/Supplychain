import React from "react";
import Icon from './Icons.jsx';

function initials(name = '') {
  return name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join('').toUpperCase() || 'U';
}

function Sidebar({ user, onLogout, mobileOpen, onClose, activePage = 'products', onNavigate = () => {} }) {
  return (
    <>
      {mobileOpen && <button className="sidebar-backdrop" aria-label="Close navigation" onClick={onClose} />}
      <aside className={`sidebar ${mobileOpen ? 'sidebar--open' : ''}`}>
        <div className="sidebar-brand">
          <span className="brand-mark">S</span>
          <span className="brand-copy"><strong>SupplyChain</strong><small>AI retail workspace</small></span>
          <button className="icon-button sidebar-close" onClick={onClose} aria-label="Close navigation"><Icon name="close" /></button>
        </div>

        <div className="sidebar-section-label">WORKSPACE</div>
        <nav aria-label="Main navigation">
          <a className={`nav-link${activePage === 'products' ? ' nav-link--active' : ''}`} href="#products" aria-current={activePage === 'products' ? 'page' : undefined} onClick={(event) => { event.preventDefault(); onNavigate('products'); onClose(); }}>
            <Icon name="box" size={19} /><span>Products</span>
          </a>
          <a className={`nav-link${activePage === 'inventory' ? ' nav-link--active' : ''}`} href="#inventory" aria-current={activePage === 'inventory' ? 'page' : undefined} onClick={(event) => { event.preventDefault(); onNavigate('inventory'); onClose(); }}>
            <Icon name="package" size={19} /><span>Inventory</span>
          </a>
          <a className={`nav-link${activePage === 'pos' ? ' nav-link--active' : ''}`} href="#pos" aria-current={activePage === 'pos' ? 'page' : undefined} onClick={(event) => { event.preventDefault(); onNavigate('pos'); onClose(); }}>
            <Icon name="cart" size={19} /><span>POS / Billing</span>
          </a>
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-store">
          <div className="store-avatar">{initials(user.role)}</div>
          <div className="sidebar-user-copy"><strong>{user.role} account</strong><span>Store #{user.store_id}</span></div>
            <button className="icon-button logout-button" aria-label="Log out" title="Log out" onClick={onLogout}><Icon name="logout" size={18} /></button>
          </div>
        </div>
      </aside>
    </>
  );
}

export default Sidebar;
