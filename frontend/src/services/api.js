const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8001').replace(/\/$/, '');
const TOKEN_KEY = 'supplychain_access_token';

export class ApiError extends Error {
  constructor(message, status = 0, details = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.details = details;
  }
}

export function getToken() {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  sessionStorage.removeItem(TOKEN_KEY);
}

function getErrorMessage(detail) {
  if (Array.isArray(detail)) {
    return detail
      .map((issue) => `${issue.loc?.at(-1) || 'Field'}: ${issue.msg || 'Invalid value'}`)
      .join(' ');
  }
  if (typeof detail === 'string') return detail;
  return 'The request could not be completed.';
}

async function request(path, { method = 'GET', body, formData, authenticated = true, ...options } = {}) {
  const headers = new Headers(options.headers || {});
  if (body !== undefined) headers.set('Content-Type', 'application/json');

  const token = authenticated ? getToken() : null;
  if (token) headers.set('Authorization', `Bearer ${token}`);

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      method,
      headers,
      body: formData ?? (body === undefined ? undefined : JSON.stringify(body)),
    });
  } catch {
    throw new ApiError('Cannot reach the SupplyChain AI API. Check that the backend is running.');
  }

  if (response.status === 204) return null;
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && token && path !== '/auth/login') {
      clearToken();
      window.dispatchEvent(new Event('supplychain:auth-expired'));
    }
    throw new ApiError(getErrorMessage(payload?.detail), response.status, payload?.detail ?? null);
  }
  return payload;
}

export const api = {
  login(email, password) {
    return request('/auth/login', { method: 'POST', authenticated: false, body: { email, password } });
  },
  me() {
    return request('/auth/me');
  },
  listProducts({ search, category, includeInactive = false, limit = 25, offset = 0 } = {}) {
    const params = new URLSearchParams({
      include_inactive: String(includeInactive),
      limit: String(limit),
      offset: String(offset),
    });
    if (search?.trim()) params.set('search', search.trim());
    if (category) params.set('category', category);
    return request(`/products?${params.toString()}`);
  },
  createProduct(product) {
    return request('/products', { method: 'POST', body: product });
  },
  updateProduct(productId, changes) {
    return request(`/products/${productId}`, { method: 'PATCH', body: changes });
  },
  deactivateProduct(productId) {
    return request(`/products/${productId}`, { method: 'DELETE' });
  },
  importProducts(file) {
    const formData = new FormData();
    formData.append('file', file);
    return request('/products/import', { method: 'POST', formData });
  },
  listInventoryStock({ search, limit = 25, offset = 0 } = {}) {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (search?.trim()) params.set('search', search.trim());
    return request(`/inventory/stock?${params.toString()}`);
  },
  listLowStock({ limit = 25, offset = 0 } = {}) {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    return request(`/inventory/low-stock?${params.toString()}`);
  },
  listInventoryMovements({ productId, limit = 25, offset = 0 } = {}) {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (productId) params.set('product_id', String(productId));
    return request(`/inventory/movements?${params.toString()}`);
  },
  receiveStock(receipt) {
    return request('/inventory/receipts', { method: 'POST', body: receipt });
  },
  adjustStock(adjustment) {
    return request('/inventory/adjustments', { method: 'POST', body: adjustment });
  },
  checkoutSale(checkout) {
    return request('/transactions/checkout', { method: 'POST', body: checkout });
  },
};

export { API_BASE_URL };
