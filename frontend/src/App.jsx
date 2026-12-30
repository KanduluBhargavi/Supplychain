import React from "react";
import { useEffect, useState } from 'react';
import { api, clearToken, getToken, setToken } from './services/api.js';
import LoginPage from './pages/LoginPage.jsx';
import ProductCataloguePage from './pages/ProductCataloguePage.jsx';
import InventoryPage from './pages/InventoryPage.jsx';
import POSBillingPage from './pages/POSBillingPage.jsx';

function App() {
  const [user, setUser] = useState(null);
  const [checkingSession, setCheckingSession] = useState(true);
  const [activeSection, setActiveSection] = useState('products');

  useEffect(() => {
    let active = true;
    const token = getToken();
    if (!token) {
      setCheckingSession(false);
      return undefined;
    }

    api.me()
      .then((currentUser) => {
        if (active) setUser(currentUser);
      })
      .catch(() => clearToken())
      .finally(() => {
        if (active) setCheckingSession(false);
      });

    return () => { active = false; };
  }, []);

  useEffect(() => {
    const handleExpired = () => setUser(null);
    window.addEventListener('supplychain:auth-expired', handleExpired);
    return () => window.removeEventListener('supplychain:auth-expired', handleExpired);
  }, []);

  async function handleLogin(email, password) {
    const result = await api.login(email, password);
    setToken(result.access_token);
    try {
      setUser(await api.me());
    } catch (error) {
      clearToken();
      throw error;
    }
  }

  function handleLogout() {
    clearToken();
    setUser(null);
  }

  if (checkingSession) {
    return (
      <main className="session-loading" aria-live="polite">
        <span className="brand-mark brand-mark--small">S</span>
        <span>Checking your session…</span>
      </main>
    );
  }
  if (!user) return <LoginPage onLogin={handleLogin} />;
  if (activeSection === 'inventory') return <InventoryPage user={user} onLogout={handleLogout} onNavigate={setActiveSection} />;
  if (activeSection === 'pos') return <POSBillingPage user={user} onLogout={handleLogout} onNavigate={setActiveSection} />;
  return <ProductCataloguePage user={user} onLogout={handleLogout} onNavigate={setActiveSection} />;
}

export default App;
