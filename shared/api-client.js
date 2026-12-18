// ============================================================================
// Milk Man Dairy ERP - Unified Client API Service
// Automatically connects to FastAPI + PostgreSQL backend with token management
// ============================================================================

(function (window) {
  'use strict';

  function resolveApiBase() {
    if (typeof window !== 'undefined' && window.location) {
      const protocol = window.location.protocol || 'http:';
      const host = window.location.hostname || 'localhost';
      const port = window.location.port || '';
      if (protocol === 'file:') {
        return 'http://localhost:8000';
      }
      if ((host === 'localhost' || host === '127.0.0.1') && port && port !== '8000' && port !== '80' && port !== '443') {
        return `${protocol}//${host}:8000`;
      }
      return window.location.origin;
    }
    return 'http://localhost:8000';
  }

  const API_BASE = resolveApiBase();
  const TOKEN_KEY = 'milk_jwt_token';

  const ApiClient = {
    baseUrl: API_BASE,

    getToken() {
      return sessionStorage.getItem(TOKEN_KEY) || localStorage.getItem(TOKEN_KEY) || '';
    },

    setToken(token, persist = false) {
      if (persist) {
        localStorage.setItem(TOKEN_KEY, token);
      }
      sessionStorage.setItem(TOKEN_KEY, token);
    },

    clearToken() {
      sessionStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(TOKEN_KEY);
    },

    async request(endpoint, options = {}) {
      const url = `${this.baseUrl}${endpoint}`;
      const headers = {
        'Content-Type': 'application/json',
        ...(options.headers || {})
      };

      const token = this.getToken();
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }

      try {
        const response = await fetch(url, { ...options, headers });
        if (response.status === 401) {
          // Auth failed or expired
          this.clearToken();
        }
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
          return { ok: false, status: response.status, error: data.detail || 'Request failed', data };
        }
        return { ok: true, status: response.status, data };
      } catch (err) {
        return { ok: false, status: 0, error: err.message || 'Network connection failed' };
      }
    },

    // --- Health & System ---
    async checkHealth() {
      return this.request('/api/health');
    },

    // --- Authentication ---
    async login(username, password) {
      const res = await this.request('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username, password })
      });
      if (res.ok && res.data && res.data.access_token) {
        this.setToken(res.data.access_token);
      }
      return res;
    },

    async getMe() {
      return this.request('/api/auth/me');
    },

    async changePassword(oldPassword, newPassword) {
      return this.request('/api/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({ old_password: oldPassword, new_password: newPassword })
      });
    },

    // --- Core Master Data ---
    async getProducts() {
      return this.request('/api/products');
    },

    async saveProduct(product) {
      return this.request('/api/products', {
        method: 'POST',
        body: JSON.stringify(product)
      });
    },

    async getRetailers() {
      return this.request('/api/retailers');
    },

    async saveRetailer(retailer) {
      return this.request('/api/retailers', {
        method: 'POST',
        body: JSON.stringify(retailer)
      });
    },

    async getSettings() {
      return this.request('/api/settings');
    },

    async updateSettings(settings) {
      return this.request('/api/settings', {
        method: 'PUT',
        body: JSON.stringify(settings)
      });
    },

    // --- Daily Operations ---
    async getDailyRegister(dateStr) {
      return this.request(`/api/register/${dateStr}`);
    },

    async saveRegisterCell(dateStr, retailerId, productId, pouches, isZeroConfirmed = false) {
      return this.request('/api/register/cell', {
        method: 'POST',
        body: JSON.stringify({
          register_date: dateStr,
          retailer_id: retailerId,
          product_id: productId,
          ordered_pouches: pouches,
          is_zero_confirmed: isZeroConfirmed
        })
      });
    },

    async finalizeDay(dateStr, finalizedBy = 'admin') {
      return this.request('/api/register/finalize', {
        method: 'POST',
        body: JSON.stringify({ register_date: dateStr, finalized_by: finalizedBy })
      });
    },

    async reopenDay(dateStr, reason) {
      return this.request('/api/register/reopen', {
        method: 'POST',
        body: JSON.stringify({ register_date: dateStr, reason: reason })
      });
    },

    // --- Crate Management ---
    async getCrateTransactions(dateStr = null, retailerId = null) {
      let q = [];
      if (dateStr) q.push(`record_date=${encodeURIComponent(dateStr)}`);
      if (retailerId) q.push(`retailer_id=${encodeURIComponent(retailerId)}`);
      const qs = q.length ? `?${q.join('&')}` : '';
      return this.request(`/api/crates/transactions${qs}`);
    },

    async recordCrateTransaction(txData) {
      return this.request('/api/crates/transactions', {
        method: 'POST',
        body: JSON.stringify(txData)
      });
    },

    async voidCrateTransaction(txId) {
      return this.request(`/api/crates/transactions/${txId}/void`, {
        method: 'POST'
      });
    },

    // --- Payments & Collections ---
    async getPayments(dateStr = null, retailerId = null) {
      let q = [];
      if (dateStr) q.push(`payment_date=${encodeURIComponent(dateStr)}`);
      if (retailerId) q.push(`retailer_id=${encodeURIComponent(retailerId)}`);
      const qs = q.length ? `?${q.join('&')}` : '';
      return this.request(`/api/payments${qs}`);
    },

    async recordPayment(paymentData) {
      return this.request('/api/payments', {
        method: 'POST',
        body: JSON.stringify(paymentData)
      });
    },

    async voidPayment(paymentId, reason) {
      return this.request(`/api/payments/${paymentId}/void`, {
        method: 'POST',
        body: JSON.stringify({ void_reason: reason })
      });
    },

    // --- Synchronization & Migration ---
    async getSyncState(sinceVersion = null) {
      const qs = sinceVersion !== null && sinceVersion !== undefined ? `?since_version=${encodeURIComponent(sinceVersion)}` : '';
      return this.request(`/api/sync/state${qs}`);
    },

    async saveSyncState(erpState, baseVersion = null) {
      return this.request('/api/sync/state', {
        method: 'POST',
        body: JSON.stringify({ state: erpState, base_version: baseVersion })
      });
    },

    async syncAll(erpState) {
      return this.request('/api/sync', {
        method: 'POST',
        body: JSON.stringify(erpState)
      });
    },

    async migrateLocalStorage(erpState, dryRun = false) {
      return this.request(`/api/migrate/localstorage?dry_run=${dryRun ? 'true' : 'false'}`, {
        method: 'POST',
        body: JSON.stringify(erpState)
      });
    },

    async exportBackup() {
      return this.request('/api/backup/export');
    },

    async restoreBackup(backupPayload) {
      return this.request('/api/backup/restore', {
        method: 'POST',
        body: JSON.stringify(backupPayload)
      });
    }
  };

  window.ApiClient = ApiClient;
})(window);
