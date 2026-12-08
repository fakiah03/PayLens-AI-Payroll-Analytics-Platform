import React, { useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  Users,
  Wallet,
  BarChart3,
  ShieldAlert,
  TrendingUp,
  Bot,
  FileSpreadsheet,
  ClipboardList,
  Settings,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Bell,
  Sun,
  Moon,
  LogOut,
  FileText,
  Sparkles,
  Menu,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiFetch } from '../lib/api';
import { cn } from '../lib/format';

interface NavSection {
  label: string;
  items: {
    to: string;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
    roles: string[];
  }[];
}

const NAV_SECTIONS: NavSection[] = [
  {
    label: 'WORKSPACE',
    items: [
      { to: '/', label: 'Overview', icon: LayoutDashboard, roles: ['admin', 'payroll_officer', 'data_analyst'] },
      { to: '/employees', label: 'Employees', icon: Users, roles: ['admin', 'payroll_officer', 'data_analyst'] },
      { to: '/payroll', label: 'Payroll Management', icon: Wallet, roles: ['admin', 'payroll_officer'] },
      { to: '/my-payslips', label: 'My Payslips', icon: FileText, roles: ['employee'] },
    ],
  },
  {
    label: 'AI INTELLIGENCE',
    items: [
      { to: '/analytics', label: 'AI Analytics', icon: BarChart3, roles: ['admin', 'payroll_officer', 'data_analyst'] },
      { to: '/anomalies', label: 'Anomaly Detection', icon: ShieldAlert, roles: ['admin', 'payroll_officer', 'data_analyst'] },
      { to: '/forecasting', label: 'Payroll Forecasting', icon: TrendingUp, roles: ['admin', 'payroll_officer', 'data_analyst'] },
      { to: '/assistant', label: 'AI Assistant', icon: Bot, roles: ['admin', 'payroll_officer', 'data_analyst'] },
    ],
  },
  {
    label: 'MANAGEMENT',
    items: [
      { to: '/reports', label: 'Reports', icon: FileSpreadsheet, roles: ['admin', 'payroll_officer', 'data_analyst'] },
      { to: '/audit-logs', label: 'Audit Logs', icon: ClipboardList, roles: ['admin'] },
      { to: '/settings', label: 'Settings', icon: Settings, roles: ['admin', 'payroll_officer'] },
    ],
  },
];

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [dark, setDark] = useState(() => localStorage.getItem('paylens_theme') === 'dark');
  const [searchQ, setSearchQ] = useState('');
  const [searchRes, setSearchRes] = useState<any>(null);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<any[]>([]);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    localStorage.setItem('paylens_theme', dark ? 'dark' : 'light');
  }, [dark]);

  useEffect(() => {
    apiFetch<any[]>('/api/dashboard/notifications')
      .then(setNotifications)
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!searchQ.trim() || searchQ.trim().length < 2 || user?.role === 'employee') {
      setSearchRes(null);
      return;
    }
    const t = setTimeout(() => {
      apiFetch(`/api/dashboard/search?q=${encodeURIComponent(searchQ.trim())}`)
        .then(setSearchRes)
        .catch(() => setSearchRes(null));
    }, 250);
    return () => clearTimeout(t);
  }, [searchQ, user?.role]);

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const markRead = async (id: number, link?: string) => {
    await apiFetch(`/api/dashboard/notifications/${id}/read`, { method: 'POST' }).catch(() => {});
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
    setNotifOpen(false);
    if (link) navigate(link);
  };

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const role = user?.role || 'employee';

  const SidebarContent = () => (
    <div className="flex flex-col h-full">
      <div className="h-14 flex items-center justify-between px-4 border-b border-slate-200/80 dark:border-slate-800">
        <Link to={role === 'employee' ? '/my-payslips' : '/'} className="flex items-center gap-2.5 min-w-0">
          <div className="h-8 w-8 rounded-lg bg-[#6366F1] flex items-center justify-center text-white shrink-0">
            <Sparkles className="h-4 w-4" />
          </div>
          {!collapsed && (
            <div className="truncate">
              <span className="font-semibold text-sm tracking-tight text-slate-900 dark:text-white">PayLens</span>
              <span className="font-semibold text-sm tracking-tight text-[#6366F1] ml-1">AI</span>
            </div>
          )}
        </Link>
        <button
          onClick={() => setCollapsed(!collapsed)}
          className="hidden lg:flex p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 dark:hover:bg-slate-800"
          title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
        {NAV_SECTIONS.map((section) => {
          const visibleItems = section.items.filter((i) => i.roles.includes(role));
          if (visibleItems.length === 0) return null;
          return (
            <div key={section.label}>
              {!collapsed && (
                <p className="px-2.5 mb-1.5 text-[11px] font-semibold tracking-wider text-slate-400 dark:text-slate-500">
                  {section.label}
                </p>
              )}
              <div className="space-y-0.5">
                {visibleItems.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.to === '/'}
                      onClick={() => setMobileOpen(false)}
                      className={({ isActive }) =>
                        cn(
                          'flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-sm font-medium transition-colors',
                          isActive
                            ? 'bg-indigo-50 text-[#6366F1] dark:bg-indigo-950/60 dark:text-indigo-300'
                            : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/70 hover:text-slate-900 dark:hover:text-slate-100'
                        )
                      }
                      title={collapsed ? item.label : undefined}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      {!collapsed && <span className="truncate">{item.label}</span>}
                    </NavLink>
                  );
                })}
              </div>
            </div>
          );
        })}
      </nav>

      <div className="p-3 border-t border-slate-200/80 dark:border-slate-800">
        <div className="flex items-center gap-2.5 px-2 py-1.5">
          <div className="h-8 w-8 rounded-full bg-indigo-100 dark:bg-indigo-900/60 text-[#6366F1] dark:text-indigo-300 flex items-center justify-center text-xs font-semibold shrink-0">
            {(user?.full_name || 'U').slice(0, 2).toUpperCase()}
          </div>
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold text-slate-900 dark:text-slate-100 truncate">{user?.full_name}</p>
              <p className="text-[11px] text-slate-500 dark:text-slate-400 capitalize truncate">
                {user?.role.replace('_', ' ')}
              </p>
            </div>
          )}
          {!collapsed && (
            <button
              onClick={handleLogout}
              className="p-1.5 rounded-lg text-slate-400 hover:text-red-500 hover:bg-red-50 dark:hover:bg-red-950/40"
              title="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#F8FAFC] dark:bg-slate-950 text-[#0F172A] dark:text-slate-100">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          'hidden lg:flex flex-col shrink-0 border-r border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 transition-all duration-200 no-print',
          collapsed ? 'w-16' : 'w-60'
        )}
      >
        <SidebarContent />
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex no-print">
          <div className="fixed inset-0 bg-slate-900/40" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-64 bg-white dark:bg-slate-900 h-full shadow-xl">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute top-3 right-3 p-1.5 rounded-lg text-slate-500"
            >
              <X className="h-5 w-5" />
            </button>
            <SidebarContent />
          </aside>
        </div>
      )}

      {/* Main content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Topbar */}
        <header className="h-14 shrink-0 border-b border-slate-200/80 dark:border-slate-800 bg-white/90 dark:bg-slate-900/90 backdrop-blur-sm px-4 lg:px-6 flex items-center justify-between gap-4 sticky top-0 z-20 no-print">
          <div className="flex items-center gap-3 flex-1 max-w-md relative">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Menu className="h-5 w-5" />
            </button>
            {role !== 'employee' && (
              <div className="relative flex-1">
                <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={searchQ}
                  onChange={(e) => setSearchQ(e.target.value)}
                  placeholder="Search employees, periods, anomalies..."
                  className="w-full pl-9 pr-3 py-1.5 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60 focus:bg-white dark:focus:bg-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
                />
                {searchRes && (
                  <div className="absolute left-0 right-0 mt-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-lg p-2 z-30 text-xs space-y-2">
                    {searchRes.employees?.length > 0 && (
                      <div>
                        <p className="px-2 py-1 font-semibold text-slate-400">EMPLOYEES</p>
                        {searchRes.employees.map((e: any) => (
                          <button
                            key={e.id}
                            onClick={() => {
                              setSearchQ('');
                              setSearchRes(null);
                              navigate(`/employees?search=${encodeURIComponent(e.code)}`);
                            }}
                            className="w-full text-left px-2 py-1.5 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800 flex justify-between"
                          >
                            <span className="font-medium">{e.name}</span>
                            <span className="text-slate-400">{e.code}</span>
                          </button>
                        ))}
                      </div>
                    )}
                    {searchRes.periods?.length > 0 && (
                      <div>
                        <p className="px-2 py-1 font-semibold text-slate-400">PERIODS</p>
                        {searchRes.periods.map((p: any) => (
                          <button
                            key={p.id}
                            onClick={() => {
                              setSearchQ('');
                              setSearchRes(null);
                              navigate('/payroll');
                            }}
                            className="w-full text-left px-2 py-1.5 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800 flex justify-between"
                          >
                            <span>{p.period_code}</span>
                            <span className="text-slate-400">{p.status}</span>
                          </button>
                        ))}
                      </div>
                    )}
                    {searchRes.employees?.length === 0 && searchRes.periods?.length === 0 && (
                      <p className="px-2 py-2 text-slate-400 text-center">No matches found</p>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setDark(!dark)}
              className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
              title="Toggle theme"
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <div className="relative">
              <button
                onClick={() => setNotifOpen(!notifOpen)}
                className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 relative"
                title="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-red-500" />
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-lg z-30 overflow-hidden">
                  <div className="px-3.5 py-2.5 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
                    <span className="text-xs font-semibold">Notifications</span>
                    <span className="text-[11px] text-slate-400">{unreadCount} unread</span>
                  </div>
                  <div className="max-h-72 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800">
                    {notifications.length === 0 ? (
                      <p className="p-4 text-xs text-slate-400 text-center">No notifications yet.</p>
                    ) : (
                      notifications.map((n) => (
                        <button
                          key={n.id}
                          onClick={() => markRead(n.id, n.link)}
                          className={cn(
                            'w-full text-left px-3.5 py-2.5 hover:bg-slate-50 dark:hover:bg-slate-800/60 transition-colors',
                            !n.is_read && 'bg-indigo-50/40 dark:bg-indigo-950/20'
                          )}
                        >
                          <p className="text-xs font-medium text-slate-900 dark:text-slate-100">{n.title}</p>
                          <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5 line-clamp-2">{n.message}</p>
                        </button>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1440px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
