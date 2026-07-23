import React, { useState, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, Link, useNavigate, useLocation } from 'react-router-dom';
import { 
  LayoutDashboard, Users, Landmark, FileText, Settings, 
  LogOut, ShieldAlert, CheckCircle2, ChevronRight, Menu, Sparkles
} from 'lucide-react';

import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import Members from './pages/Members';
import Loans from './pages/Loans';
import Ledger from './pages/Ledger';
import KikiTuning from './pages/KikiTuning';

function NavigationLayout({ children }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [user, setUser] = useState(null);

  useEffect(() => {
    const storedUser = localStorage.getItem('user');
    if (!storedUser) {
      navigate('/login');
    } else {
      setUser(JSON.parse(storedUser));
    }
  }, [navigate]);

  const handleLogout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    navigate('/login');
  };

  if (!user) return null;

  const links = [
    { to: '/', label: 'Dashboard', icon: LayoutDashboard },
    { to: '/members', label: 'Members & KYC', icon: Users },
    { to: '/loans', label: 'Loans & Risk', icon: ShieldAlert },
    { to: '/ledger', label: 'General Ledger', icon: Landmark },
    { to: '/kiki-tuning', label: 'Kiki AI Tuning', icon: Sparkles }
  ];

  return (
    <div className="flex h-screen bg-slate-950 text-slate-100 overflow-hidden">
      {/* Sidebar */}
      <aside className="w-64 bg-slate-900 border-r border-slate-800 flex flex-col justify-between">
        <div>
          {/* Header */}
          <div className="p-6 border-b border-slate-800 flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-brand-500 flex items-center justify-center font-bold text-white shadow-lg shadow-brand-500/30">
              W
            </div>
            <div>
              <h1 className="font-bold text-sm tracking-wide">WELFARE SACCO</h1>
              <p className="text-xs text-slate-500">Admin Console</p>
            </div>
          </div>

          {/* Navigation Links */}
          <nav className="p-4 space-y-1">
            {links.map((link) => {
              const Icon = link.icon;
              const isActive = location.pathname === link.to;
              return (
                <Link
                  key={link.to}
                  to={link.to}
                  className={`flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium transition-all ${
                    isActive 
                      ? 'bg-brand-500/10 text-brand-400 border border-brand-500/20' 
                      : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-200 border border-transparent'
                  }`}
                >
                  <Icon className="w-5 h-5" />
                  {link.label}
                </Link>
              );
            })}
          </nav>
        </div>

        {/* User Info & Logout */}
        <div className="p-4 border-t border-slate-800">
          <div className="flex items-center justify-between p-2 rounded-lg bg-slate-800/30 border border-slate-800/50">
            <div>
              <p className="text-sm font-medium text-slate-200">{user.full_name}</p>
              <p className="text-xs text-slate-500">{user.role}</p>
            </div>
            <button 
              onClick={handleLogout}
              className="p-2 text-slate-400 hover:text-red-400 hover:bg-red-500/10 rounded-lg transition-colors"
              title="Sign Out"
            >
              <LogOut className="w-5 h-5" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <main className="flex-1 flex flex-col overflow-y-auto bg-slate-950">
        <header className="h-16 border-b border-slate-800 flex items-center justify-between px-8 bg-slate-900/50 backdrop-blur-md">
          <div className="text-sm text-slate-400 flex items-center gap-2">
            <span>Core System</span>
            <ChevronRight className="w-4 h-4 text-slate-600" />
            <span className="text-slate-200 capitalize">
              {location.pathname === '/' ? 'Overview' : location.pathname.substring(1)}
            </span>
          </div>
          <div className="flex items-center gap-3">
            <span className="flex h-2.5 w-2.5 relative">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500"></span>
            </span>
            <span className="text-xs font-semibold text-emerald-400 tracking-wider">LIVE NODE</span>
          </div>
        </header>
        
        <div className="p-8 flex-1">
          {children}
        </div>
      </main>
    </div>
  );
}

export default function App() {
  return (
    <Router>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/" element={<NavigationLayout><Dashboard /></NavigationLayout>} />
        <Route path="/members" element={<NavigationLayout><Members /></NavigationLayout>} />
        <Route path="/loans" element={<NavigationLayout><Loans /></NavigationLayout>} />
        <Route path="/ledger" element={<NavigationLayout><Ledger /></NavigationLayout>} />
        <Route path="/kiki-tuning" element={<NavigationLayout><KikiTuning /></NavigationLayout>} />
      </Routes>
    </Router>
  );
}
