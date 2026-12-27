import React, { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Bell,
  Bike,
  Bot,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  ShieldCheck,
  ShoppingBag,
  Store,
  User,
  X,
} from 'lucide-react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { BrandLogo, ThemeToggle } from '../components/ui/Primitives';
import { useNotificationsWebSocket } from '../hooks/useNotificationsWebSocket';
import { useAuthStore } from '../store/useAuthStore';
import { useCartStore } from '../store/useCartStore';
import { api } from '../services/api';
import type { NotificationItem } from '../types';

interface NavLinkItem {
  label: string;
  to: string;
  icon: React.ReactNode;
}

export const DashboardLayout: React.FC<{ children: React.ReactNode; title?: string }> = ({
  children,
  title,
}) => {
  const { user, logout } = useAuthStore();
  const cartCount = useCartStore((s) => s.itemCount());
  const qc = useQueryClient();
  const location = useLocation();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const notifRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!notifOpen) return;
    const onOutside = (e: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
    };
    const onEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setNotifOpen(false);
    };
    document.addEventListener('mousedown', onOutside);
    document.addEventListener('keydown', onEsc);
    return () => {
      document.removeEventListener('mousedown', onOutside);
      document.removeEventListener('keydown', onEsc);
    };
  }, [notifOpen]);

  const { data: notifications = [], refetch: refetchNotifs } = useQuery<NotificationItem[]>({
    queryKey: ['notifications'],
    queryFn: async () => (await api.get('/api/notifications?limit=15')).data,
    enabled: !!user,
    refetchInterval: 30000,
  });

  useNotificationsWebSocket(!!user, () => {
    refetchNotifs();
    if (user?.role === 'RESTAURANT') qc.invalidateQueries({ queryKey: ['restaurant-orders'] });
    if (user?.role === 'RIDER') {
      qc.invalidateQueries({ queryKey: ['rider-offers'] });
      qc.invalidateQueries({ queryKey: ['rider-assignments'] });
      qc.invalidateQueries({ queryKey: ['rider-available-orders'] });
    }
    if (user?.role === 'CUSTOMER') qc.invalidateQueries({ queryKey: ['my-orders'] });
    if (user?.role === 'ADMIN') {
      qc.invalidateQueries({ queryKey: ['admin-metrics'] });
      qc.invalidateQueries({ queryKey: ['admin-dispatch-overview'] });
    }
  });

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const markAllRead = async () => {
    await api.post('/api/notifications/read-all');
    refetchNotifs();
  };

  const navItems: NavLinkItem[] = React.useMemo(() => {
    if (!user) return [];
    const base: NavLinkItem[] = [];
    if (user.role === 'CUSTOMER') {
      base.push(
        { label: 'Home', to: '/customer/dashboard', icon: <LayoutDashboard className="h-4 w-4" /> },
        { label: 'Restaurants', to: '/customer/restaurants', icon: <Store className="h-4 w-4" /> },
        { label: 'My Orders', to: '/customer/orders', icon: <Package className="h-4 w-4" /> },
        { label: 'Cart', to: '/customer/cart', icon: <ShoppingBag className="h-4 w-4" /> },
        { label: 'Profile', to: '/customer/profile', icon: <User className="h-4 w-4" /> }
      );
    } else if (user.role === 'RESTAURANT') {
      base.push({ label: 'Kitchen Ops', to: '/restaurant/dashboard', icon: <Store className="h-4 w-4" /> });
    } else if (user.role === 'RIDER') {
      base.push({ label: 'Dispatch Hub', to: '/rider/dashboard', icon: <Bike className="h-4 w-4" /> });
    } else if (user.role === 'ADMIN') {
      base.push(
        { label: 'Overview', to: '/admin/dashboard', icon: <ShieldCheck className="h-4 w-4" /> },
        { label: 'Restaurants', to: '/customer/restaurants', icon: <Store className="h-4 w-4" /> }
      );
    }
    base.push({ label: 'AI Support', to: '/support', icon: <Bot className="h-4 w-4" /> });
    return base;
  }, [user]);

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  return (
    <div className="min-h-screen bg-ivory text-ink">
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-forest-dark/50 backdrop-blur-xs lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Signature Deep Forest Green Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col bg-forest-dark text-white transition-transform duration-200 lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0 shadow-floating' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-white/10 px-5">
          <Link to="/" onClick={() => setSidebarOpen(false)}>
            <BrandLogo inverted />
          </Link>
          <button
            className="rounded-lg p-1 text-white/70 hover:bg-white/10 hover:text-white lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-5">
          {navItems.map((item) => {
            const active =
              location.pathname === item.to ||
              (item.to !== '/' && location.pathname.startsWith(`${item.to}/`));
            return (
              <Link
                key={item.to}
                to={item.to}
                onClick={() => setSidebarOpen(false)}
                className={`flex items-center justify-between rounded-xl px-3.5 py-2.5 text-sm font-semibold transition-all ${
                  active
                    ? 'bg-sunshine text-forest-dark shadow-sm'
                    : 'text-white/75 hover:bg-white/10 hover:text-white'
                }`}
              >
                <span className="flex items-center gap-3">
                  {item.icon}
                  {item.label}
                </span>
                {item.to === '/customer/cart' && cartCount > 0 && (
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-extrabold ${
                      active ? 'bg-forest-dark text-sunshine' : 'bg-tomato text-white'
                    }`}
                  >
                    {cartCount}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>

        {user && (
          <div className="border-t border-white/10 p-4">
            <div className="mb-3 flex items-center gap-3 rounded-xl bg-white/10 p-2.5">
              <div className="cta-gradient flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-sm font-extrabold text-white">
                {user.full_name.slice(0, 1).toUpperCase()}
              </div>
              <div className="min-w-0">
                <p className="truncate text-sm font-bold text-white">{user.full_name}</p>
                <p className="text-[10px] font-bold uppercase tracking-wider text-sunshine">
                  {user.role}
                </p>
              </div>
            </div>
            <button
              onClick={handleLogout}
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-xs font-bold text-white/80 transition-colors hover:border-tomato/50 hover:bg-tomato hover:text-white"
            >
              <LogOut className="h-3.5 w-3.5" />
              Logout
            </button>
          </div>
        )}
      </aside>

      {/* Main Content */}
      <div className="lg:pl-64">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-line bg-white/95 px-4 backdrop-blur-md sm:px-6">
          <div className="flex items-center gap-3">
            <button
              className="rounded-xl border border-line bg-cream p-2 text-forest-dark lg:hidden"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <h1 className="text-base font-extrabold text-forest-dark sm:text-lg">
              {title || 'TOMATO LIVE'}
            </h1>
          </div>

          <div className="flex items-center gap-2.5">
            {user?.role === 'CUSTOMER' && (
              <Link
                to="/customer/cart"
                className="btn-elastic flex h-9 items-center gap-2 rounded-full border border-line bg-cream px-3.5 text-xs font-bold text-forest-dark hover:border-forest/40"
              >
                <ShoppingBag className="h-4 w-4 text-tomato" />
                <span className="hidden sm:inline">Cart</span>
                {cartCount > 0 && (
                  <span className="flex h-5 min-w-[20px] items-center justify-center rounded-full bg-tomato px-1 text-[10px] font-extrabold text-white">
                    {cartCount}
                  </span>
                )}
              </Link>
            )}

            <div className="relative" ref={notifRef}>
              <button
                onClick={() => setNotifOpen((o) => !o)}
                aria-label="Notifications"
                className="btn-elastic relative flex h-9 w-9 items-center justify-center rounded-full border border-line bg-white text-forest-dark hover:border-forest/40"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-tomato px-1 text-[10px] font-extrabold text-white">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 overflow-hidden rounded-2xl border border-line bg-white shadow-floating">
                  <div className="flex items-center justify-between border-b border-line bg-cream px-4 py-3">
                    <span className="text-[11px] font-extrabold uppercase tracking-wider text-forest-dark">
                      Notifications
                    </span>
                    {unreadCount > 0 && (
                      <button
                        onClick={markAllRead}
                        className="text-xs font-bold text-tomato hover:underline"
                      >
                        Mark all read
                      </button>
                    )}
                  </div>
                  <div className="max-h-80 divide-y divide-line overflow-y-auto">
                    {notifications.length === 0 ? (
                      <p className="px-4 py-8 text-center text-xs text-ink-muted">
                        No notifications yet
                      </p>
                    ) : (
                      notifications.map((n) => (
                        <div key={n.id} className={`px-4 py-3 ${!n.is_read ? 'bg-forest-soft/70' : ''}`}>
                          <p className="text-xs font-bold text-forest-dark">{n.title}</p>
                          <p className="mt-0.5 text-xs text-ink-muted">{n.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <ThemeToggle />
          </div>
        </header>

        <main className="mx-auto max-w-7xl p-4 pb-24 sm:p-6 lg:p-8 lg:pb-8">{children}</main>
      </div>

      {/* Mobile-First Bottom Navigation Bar (Customer & Rider) */}
      {(user?.role === 'CUSTOMER' || user?.role === 'RIDER') && (
        <nav
          aria-label="Mobile quick navigation"
          className="fixed inset-x-0 bottom-0 z-40 flex items-center justify-around border-t border-line bg-white/95 px-2 py-2 shadow-card backdrop-blur-md lg:hidden"
        >
          {(user.role === 'CUSTOMER'
            ? [
                { label: 'Home', to: '/customer/dashboard', icon: <LayoutDashboard className="h-5 w-5" /> },
                { label: 'Explore', to: '/customer/restaurants', icon: <Store className="h-5 w-5" /> },
                { label: 'Cart', to: '/customer/cart', icon: <ShoppingBag className="h-5 w-5" /> },
                { label: 'Orders', to: '/customer/orders', icon: <Package className="h-5 w-5" /> },
                { label: 'AI', to: '/support', icon: <Bot className="h-5 w-5" /> },
              ]
            : [
                { label: 'Hub', to: '/rider/dashboard', icon: <Bike className="h-5 w-5" /> },
                { label: 'AI', to: '/support', icon: <Bot className="h-5 w-5" /> },
                { label: 'Profile', to: '/customer/profile', icon: <User className="h-5 w-5" /> },
              ]
          ).map((item) => {
            const active =
              location.pathname === item.to ||
              (item.to !== '/' && location.pathname.startsWith(`${item.to}/`));
            return (
              <Link
                key={item.to}
                to={item.to}
                className={`relative flex flex-col items-center gap-0.5 rounded-xl px-3 py-1 text-[10px] font-bold transition-colors ${
                  active ? 'text-forest' : 'text-ink-muted'
                }`}
              >
                {item.icon}
                <span>{item.label}</span>
                {item.to === '/customer/cart' && cartCount > 0 && (
                  <span className="absolute right-1.5 top-0 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-tomato px-1 text-[9px] font-extrabold text-white">
                    {cartCount}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
      )}
    </div>
  );
};
