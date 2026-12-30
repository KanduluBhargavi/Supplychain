import React from "react";
import { useState } from 'react';
import Icon from '../components/Icons.jsx';
import { ApiError } from '../services/api.js';

function LoginPage({ onLogin }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function submit(event) {
    event.preventDefault();
    setLoading(true);
    setError('');
    try {
      await onLogin(email.trim(), password);
    } catch (loginError) {
      const message = loginError instanceof ApiError ? loginError.message : 'Sign in failed. Please try again.';
      setError(loginError?.status === 401 ? 'Email or password is incorrect.' : message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="login-page">
      <section className="login-story">
        <div className="login-brand"><span className="brand-mark">S</span><strong>SupplyChain AI</strong></div>
        <div className="login-story-content">
          <span className="login-overline">RETAIL, IN GOOD ORDER</span>
          <h1>A clearer view of your store starts here.</h1>
          <p>Keep your product catalogue organized and your team working from the same source of truth.</p>
          <div className="login-story-rule"><span /><span /><span /></div>
        </div>
        <span className="login-story-footer">Intelligent retail management for independent stores.</span>
      </section>

      <section className="login-content">
        <div className="login-card">
          <div className="login-mobile-mark"><span className="brand-mark">S</span></div>
          <span className="login-kicker">WELCOME BACK</span>
          <h2>Sign in to your store</h2>
          <p className="login-help">Use the owner or team account provided by your store.</p>
          <form onSubmit={submit} className="login-form">
            <label className="field">
              <span>Email address</span>
              <input type="email" autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} required autoFocus />
            </label>
            <label className="field">
              <span>Password</span>
              <input type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required />
            </label>
            {error && <div className="login-error" role="alert"><Icon name="alert" size={18} />{error}</div>}
            <button type="submit" className="button button--primary login-submit" disabled={loading}>
              {loading ? <><span className="button-spinner" /> Signing in…</> : <>Sign in <Icon name="chevron" size={17} /></>}
            </button>
          </form>
          <p className="login-security"><span className="security-dot" />Your session is protected with a secure access token.</p>
        </div>
        <footer className="login-footnote">SupplyChain AI <span>·</span> Retail management workspace</footer>
      </section>
    </main>
  );
}

export default LoginPage;
