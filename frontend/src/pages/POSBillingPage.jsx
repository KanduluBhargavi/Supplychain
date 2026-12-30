import React from 'react';
import { useEffect, useMemo, useState } from 'react';
import Icon from '../components/Icons.jsx';
import Sidebar from '../components/Sidebar.jsx';
import { ApiError, api } from '../services/api.js';

const PAGE_SIZE = 24;
const PAYMENT_METHODS = ['Cash', 'UPI', 'Card'];

const WHOLE_QUANTITY_UNITS = new Set(['piece', 'pieces', 'pc', 'pcs', 'packet', 'packets', 'pack', 'unit', 'units']);

function isWholeQuantityUnit(unit) {
  return WHOLE_QUANTITY_UNITS.has(String(unit || '').trim().toLowerCase());
}

function parseQuantityMilli(value, wholeNumber = false) {
  const raw = String(value ?? '').trim();
  const pattern = wholeNumber ? /^\d+$/ : /^(?:\d+(?:\.\d{0,3})?|\.\d{1,3})$/;
  if (!pattern.test(raw)) return null;
  const [whole = '0', fraction = ''] = raw.split('.');
  return Number(whole || 0) * 1000 + Number(fraction.padEnd(3, '0') || 0);
}

function stockMilli(value) {
  return Math.max(0, parseQuantityMilli(value) ?? 0);
}

function priceCents(value) {
  return Math.round(Number(value) * 100);
}

function lineTotalCents(price, quantityMilli) {
  return Math.round((priceCents(price) * quantityMilli) / 1000);
}

function moneyFromInput(value) {
  if (value === '') return 0;
  if (!/^\d+(\.\d{0,2})?$/.test(value)) return null;
  const amount = Number(value);
  return Number.isFinite(amount) ? Math.round(amount * 100) : null;
}

function formatMoney(cents) {
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(cents / 100);
}

function formatQuantity(milli) {
  return (milli / 1000).toFixed(3).replace(/\.?0+$/, '');
}

function quantityError(product, rawValue) {
  const wholeNumber = isWholeQuantityUnit(product.unit);
  if (String(rawValue).trim() === '') return 'Enter a quantity before continuing.';
  const quantity = parseQuantityMilli(rawValue, wholeNumber);
  if (quantity === null) {
    return wholeNumber
      ? 'Enter a whole number quantity for this product.'
      : 'Enter a positive quantity with up to three decimal places.';
  }
  if (quantity <= 0) return 'Quantity must be greater than zero.';
  const available = stockMilli(product.current_stock);
  if (quantity > available) return `Only ${formatQuantity(available)} ${product.unit} available for ${product.name}.`;
  return '';
}

function checkoutError(error) {
  if (!(error instanceof ApiError)) return 'The sale could not be completed. Please try again.';
  if (error.status === 401) return 'Your session has expired. Sign in again to continue billing.';
  if (error.status === 403) return 'Your account does not have permission to complete sales.';
  if (error.status === 409) return error.message || 'Stock changed while billing. Review the available stock and try again.';
  if (error.status === 422) return error.message || 'Please check the quantities, discount and payment details.';
  return error.message || 'The sale could not be completed. Please try again.';
}

function POSBillingPage({ user, onLogout, onNavigate }) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [products, setProducts] = useState([]);
  const [page, setPage] = useState(0);
  const [loadingProducts, setLoadingProducts] = useState(true);
  const [productError, setProductError] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);
  const [cart, setCart] = useState({});
  const [quantityDrafts, setQuantityDrafts] = useState({});
  const [discount, setDiscount] = useState('0.00');
  const [paymentMethod, setPaymentMethod] = useState('Cash');
  const [cartError, setCartError] = useState('');
  const [checkingOut, setCheckingOut] = useState(false);
  const [checkoutErrorText, setCheckoutErrorText] = useState('');
  const [lastSale, setLastSale] = useState(null);

  useEffect(() => {
    const timeout = window.setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(0);
    }, 250);
    return () => window.clearTimeout(timeout);
  }, [searchInput]);

  useEffect(() => {
    let active = true;
    setLoadingProducts(true);
    setProductError('');
    api.listProducts({ search, includeInactive: false, limit: PAGE_SIZE, offset: page * PAGE_SIZE })
      .then((data) => { if (active) setProducts(data); })
      .catch((error) => { if (active) setProductError(error.message || 'Could not load products.'); })
      .finally(() => { if (active) setLoadingProducts(false); });
    return () => { active = false; };
  }, [search, page, refreshKey]);

  const cartLines = useMemo(() => Object.values(cart), [cart]);
  const subtotalCents = cartLines.reduce((sum, line) => sum + lineTotalCents(line.product.selling_price, line.quantityMilli), 0);
  const discountCents = moneyFromInput(discount);
  const discountInvalid = discountCents === null || discountCents > subtotalCents;
  const totalCents = discountInvalid ? subtotalCents : Math.max(0, subtotalCents - discountCents);
  const itemCount = cartLines.reduce((sum, line) => sum + line.quantityMilli, 0);
  const invalidCartQuantity = cartLines.some((line) => {
    const wholeNumber = isWholeQuantityUnit(line.product.unit);
    const draft = quantityDrafts[line.product.id];
    return (draft !== undefined && Boolean(quantityError(line.product, draft)))
      || line.quantityMilli <= 0
      || line.quantityMilli > stockMilli(line.product.current_stock)
      || (wholeNumber && line.quantityMilli % 1000 !== 0);
  });

  function addProduct(product) {
    setCheckoutErrorText('');
    setCartError('');
    const available = stockMilli(product.current_stock);
    if (available <= 0) return;
    const current = cart[product.id];
    if (!current && available < 1000) {
      setCartError(`At least 1 ${product.unit} is needed to add ${product.name} to the sale.`);
      return;
    }
    const nextQuantity = current ? current.quantityMilli + 1000 : 1000;
    if (nextQuantity > available) {
      setCartError(`Only ${formatQuantity(available)} ${product.unit} available for ${product.name}.`);
      return;
    }
    setCart((currentCart) => ({ ...currentCart, [product.id]: { product, quantityMilli: nextQuantity } }));
  }

  function updateQuantityDraft(productId, rawValue) {
    setQuantityDrafts((current) => ({ ...current, [productId]: rawValue }));
    const line = cart[productId];
    if (!line) return;
    const error = quantityError(line.product, rawValue);
    if (error) return;
    const quantityMilli = parseQuantityMilli(rawValue, isWholeQuantityUnit(line.product.unit));
    setCart((current) => ({ ...current, [productId]: { ...current[productId], quantityMilli } }));
    setCartError('');
  }

  function finishQuantityEdit(productId) {
    const rawValue = quantityDrafts[productId];
    if (rawValue === undefined) return true;
    const line = cart[productId];
    if (!line) return true;
    const error = quantityError(line.product, rawValue);
    if (error) {
      setCartError(error);
      return false;
    }
    const quantityMilli = parseQuantityMilli(rawValue, isWholeQuantityUnit(line.product.unit));
    setCart((current) => ({ ...current, [productId]: { ...current[productId], quantityMilli } }));
    setQuantityDrafts((current) => {
      const next = { ...current };
      delete next[productId];
      return next;
    });
    setCartError('');
    return true;
  }

  function removeFromCart(productId) {
    setCart((currentCart) => {
      const next = { ...currentCart };
      delete next[productId];
      return next;
    });
    setQuantityDrafts((current) => {
      const next = { ...current };
      delete next[productId];
      return next;
    });
    setCartError('');
  }

  async function submitCheckout() {
    if (!cartLines.length || discountInvalid || checkingOut) return;
    for (const line of cartLines) {
      const draft = quantityDrafts[line.product.id];
      const finalValue = draft === undefined ? formatQuantity(line.quantityMilli) : draft;
      const error = quantityError(line.product, finalValue);
      if (error) {
        setCartError(error);
        return;
      }
    }
    if (invalidCartQuantity) {
      setCartError('Review each product quantity and make sure it is within the available stock.');
      return;
    }
    setCheckingOut(true);
    setCheckoutErrorText('');
    setCartError('');
    try {
      const result = await api.checkoutSale({
        items: cartLines.map((line) => ({ product_id: line.product.id, quantity: (line.quantityMilli / 1000).toFixed(3) })),
        discount_amount: (discountCents / 100).toFixed(2),
        payment_method: paymentMethod,
      });
      setLastSale({ ...result, confirmedAt: new Date().toISOString() });
      setCart({});
      setDiscount('0.00');
      setRefreshKey((current) => current + 1);
    } catch (error) {
      setCheckoutErrorText(checkoutError(error));
      if (error instanceof ApiError && error.status === 409) setRefreshKey((current) => current + 1);
    } finally {
      setCheckingOut(false);
    }
  }

  function startNewSale() {
    setLastSale(null);
    setCheckoutErrorText('');
    setCartError('');
  }

  return (
    <div className="app-shell">
      <Sidebar user={user} onLogout={onLogout} mobileOpen={mobileNavOpen} activePage="pos" onNavigate={onNavigate} onClose={() => setMobileNavOpen(false)} />
      <main className="main-content" id="pos">
        <header className="topbar">
          <button className="icon-button mobile-menu" onClick={() => setMobileNavOpen(true)} aria-label="Open navigation"><Icon name="grid" /></button>
          <div className="breadcrumbs"><span>Workspace</span><Icon name="chevron" size={14} /><strong>POS / Billing</strong></div>
          <div className="topbar-right"><span className="store-chip"><span className="store-chip-dot" />Store #{user.store_id}</span><span className="topbar-avatar" title={`${user.role} account`}>{user.role.slice(0, 1).toUpperCase()}</span></div>
        </header>

        <div className="page-content pos-page-content">
          <section className="page-heading pos-page-heading">
            <div><span className="page-eyebrow">POINT OF SALE</span><h1>Billing</h1><p>Search products, add them to the cart and complete the sale.</p></div>
            <span className="pos-cashier-chip"><span className="store-chip-dot" />{user.role} checkout</span>
          </section>

          <div className="pos-layout">
            <section className="pos-products-panel" aria-labelledby="pos-products-title">
              <div className="pos-panel-heading"><div><h2 id="pos-products-title">Products</h2><p>Active products with available stock</p></div><span className="result-count">{loadingProducts ? 'Loading…' : `${products.length} shown`}</span></div>
              <div className="pos-search-row"><label className="search-box pos-search-box"><Icon name="search" size={18} /><input type="search" placeholder="Search name, SKU or barcode" value={searchInput} onChange={(event) => setSearchInput(event.target.value)} aria-label="Search products by name, SKU or barcode" />{searchInput && <button className="search-clear" type="button" onClick={() => setSearchInput('')} aria-label="Clear product search"><Icon name="close" size={16} /></button>}</label></div>

              {loadingProducts ? <div className="table-state pos-products-state" aria-live="polite"><span className="spinner" /><strong>Loading products</strong><span>Checking current availability…</span></div>
                : productError ? <div className="table-state table-state--error pos-products-state"><span className="state-icon"><Icon name="alert" /></span><strong>Products unavailable</strong><span>{productError}</span><button className="button button--secondary" onClick={() => setRefreshKey((current) => current + 1)}>Try again</button></div>
                  : products.length === 0 ? <div className="table-state pos-products-state"><span className="empty-box"><Icon name="box" /></span><strong>No products found</strong><span>Try another name, SKU or barcode search.</span></div>
                    : <div className="pos-product-list">{products.map((product) => {
                      const available = stockMilli(product.current_stock);
                      const cartQuantity = cart[product.id]?.quantityMilli || 0;
                      return <article className="pos-product-card" key={product.id}>
                        <span className="pos-product-mark"><Icon name="package" size={18} /></span>
                        <div className="pos-product-copy"><strong>{product.name}</strong><span>{product.sku ? `SKU ${product.sku}` : product.barcode ? `Barcode ${product.barcode}` : product.category || 'Product'}</span><small className={available === 0 ? 'pos-stock-zero' : ''}>{available === 0 ? 'Out of stock' : `${formatQuantity(available)} ${product.unit} available`}</small></div>
                        <div className="pos-product-price"><strong>{formatMoney(priceCents(product.selling_price))}</strong><span>per {product.unit}</span></div>
                        <button className="button button--secondary pos-add-button" onClick={() => addProduct(product)} disabled={cartQuantity ? cartQuantity + 1000 > available : available < 1000} aria-label={`Add ${product.name} to cart`}><Icon name={cartQuantity ? 'check' : 'plus'} size={16} />{cartQuantity ? 'Add more' : 'Add'}</button>
                      </article>;
                    })}</div>}

              {!loadingProducts && !productError && products.length > 0 && <div className="pagination-bar pos-pagination"><span>Page {page + 1}</span><div className="pagination-controls"><button className="button button--pagination" onClick={() => setPage((current) => Math.max(0, current - 1))} disabled={page === 0}>Previous</button><span>Page {page + 1}</span><button className="button button--pagination" onClick={() => setPage((current) => current + 1)} disabled={products.length < PAGE_SIZE}>Next</button></div></div>}
            </section>

            <aside className="pos-cart-panel" aria-labelledby="pos-cart-title">
              {lastSale ? <section className="pos-success-panel" aria-live="polite">
                <span className="pos-success-icon"><Icon name="check" size={21} /></span>
                <span className="modal-kicker">SALE COMPLETE</span>
                <h2>Payment recorded</h2>
                <p className="pos-success-copy">Transaction #{lastSale.id} was completed successfully.</p>
                <div className="pos-success-summary"><div><span>Payment</span><strong>{lastSale.payment_method}</strong></div><div><span>Total paid</span><strong>{formatMoney(Math.round(Number(lastSale.total_amount) * 100))}</strong></div><div><span>Items</span><strong>{lastSale.items.length}</strong></div></div>
                <div className="pos-success-items">{lastSale.items.map((item) => <div key={item.id}><span>{item.product_name} <small>× {item.quantity} {item.unit}</small></span><strong>{formatMoney(Math.round(Number(item.line_total) * 100))}</strong></div>)}</div>
                <div className="pos-success-actions"><button className="button button--secondary" onClick={() => window.print()}><Icon name="package" size={16} /> Print receipt</button><button className="button button--primary" onClick={startNewSale}>New sale</button></div>
              </section> : <>
                <div className="pos-cart-heading"><div className="pos-cart-title-wrap"><span className="pos-cart-icon"><Icon name="cart" size={18} /></span><div><h2 id="pos-cart-title">Current sale</h2><p>{cartLines.length} product{cartLines.length === 1 ? '' : 's'} · {formatQuantity(itemCount)} total units</p></div></div><button className="text-button pos-clear-button" onClick={() => { setCart({}); setCartError(''); }} disabled={!cartLines.length || checkingOut}>Clear</button></div>

                {cartError && <p className="form-error pos-cart-error" role="alert">{cartError}</p>}
                {cartLines.length === 0 ? <div className="pos-cart-empty"><span className="empty-box"><Icon name="cart" /></span><strong>Your cart is empty</strong><span>Add an in-stock product to start a sale.</span></div> : <>
                  <div className="pos-cart-lines">{cartLines.map((line) => {
                    const wholeNumber = isWholeQuantityUnit(line.product.unit);
                    return <article className="pos-cart-line" key={line.product.id}>
                    <div className="pos-cart-line-head"><div><strong>{line.product.name}</strong><span>{formatMoney(priceCents(line.product.selling_price))} / {line.product.unit}</span></div><button className="icon-button pos-remove-button" onClick={() => removeFromCart(line.product.id)} aria-label={`Remove ${line.product.name}`}><Icon name="close" size={16} /></button></div>
                    <div className="pos-cart-line-bottom"><label><span>Quantity</span><input type="number" min={wholeNumber ? '1' : '0.001'} max={line.product.current_stock} step={wholeNumber ? '1' : '0.001'} value={quantityDrafts[line.product.id] ?? formatQuantity(line.quantityMilli)} onChange={(event) => updateQuantityDraft(line.product.id, event.target.value)} onBlur={() => finishQuantityEdit(line.product.id)} aria-label={`Quantity for ${line.product.name}`} /></label><strong>{formatMoney(lineTotalCents(line.product.selling_price, line.quantityMilli))}</strong></div>
                  </article>;
                  })}</div>

                  <div className="pos-cart-totals"><div><span>Subtotal</span><strong>{formatMoney(subtotalCents)}</strong></div><label><span>Discount</span><span className="pos-discount-input"><span>₹</span><input type="number" min="0" step="0.01" value={discount} onChange={(event) => setDiscount(event.target.value)} aria-label="Discount amount" /></span></label>{discountInvalid && <p className="pos-discount-error" role="alert">Enter a discount that does not exceed the subtotal.</p>}<div className="pos-total-row"><span>Total due</span><strong>{formatMoney(totalCents)}</strong></div></div>

                  <fieldset className="pos-payment-fieldset"><legend>Payment method</legend><div className="pos-payment-options">{PAYMENT_METHODS.map((method) => <button type="button" key={method} className={`pos-payment-option${paymentMethod === method ? ' pos-payment-option--selected' : ''}`} onClick={() => setPaymentMethod(method)} aria-pressed={paymentMethod === method}><span className="pos-payment-dot" />{method}</button>)}</div></fieldset>
                  {checkoutErrorText && <p className="form-error pos-cart-error" role="alert">{checkoutErrorText}</p>}
                  <button className="button button--primary pos-checkout-button" onClick={submitCheckout} disabled={checkingOut || !cartLines.length || discountInvalid || invalidCartQuantity}>{checkingOut && <span className="button-spinner" />}{checkingOut ? 'Completing sale…' : `Complete sale · ${formatMoney(totalCents)}`}</button>
                  <p className="pos-secure-note">Prices and final totals are confirmed by the store system.</p>
                </>}
              </>}
            </aside>
          </div>
          <footer className="page-footer"><span>SupplyChain AI</span><span>Checkout uses current prices and stock from your store.</span></footer>
        </div>
      </main>

      {lastSale && <section className="pos-receipt-print" aria-hidden="true">
        <h1>SupplyChain AI</h1><p>Store #{user.store_id}</p><hr /><p>Receipt · Transaction #{lastSale.id}</p><p>{new Date(lastSale.confirmedAt).toLocaleString()}</p><hr />
        {lastSale.items.map((item) => <div className="pos-print-line" key={item.id}><span>{item.product_name}<br />{item.quantity} {item.unit} × {formatMoney(Math.round(Number(item.unit_price) * 100))}</span><strong>{formatMoney(Math.round(Number(item.line_total) * 100))}</strong></div>)}
        <hr /><div className="pos-print-line"><span>Subtotal</span><strong>{formatMoney(Math.round(Number(lastSale.subtotal) * 100))}</strong></div><div className="pos-print-line"><span>Discount</span><strong>−{formatMoney(Math.round(Number(lastSale.discount_amount) * 100))}</strong></div><div className="pos-print-line pos-print-total"><span>Total paid</span><strong>{formatMoney(Math.round(Number(lastSale.total_amount) * 100))}</strong></div><p>Payment: {lastSale.payment_method}</p><p className="pos-print-thanks">Thank you!</p>
      </section>}
    </div>
  );
}

export default POSBillingPage;
