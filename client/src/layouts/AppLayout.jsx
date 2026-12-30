import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import {
  AlertTriangle,
  Award,
  BarChart3,
  Bell,
  Bot,
  Briefcase,
  Building2,
  Calendar,
  CalendarClock,
  CalendarDays,
  ChevronDown,
  ChevronRight,
  ClipboardCheck,
  Clock,
  Compass,
  FileSignature,
  FileText,
  Gift,
  Globe,
  GraduationCap,
  HeartHandshake,
  Laptop,
  LayoutDashboard,
  LogOut,
  Menu,
  Megaphone,
  Mic,
  Moon,
  Network,
  Newspaper,
  PanelLeftClose,
  PanelLeftOpen,
  QrCode,
  Repeat,
  Search,
  Shield,
  Sparkles,
  Sun,
  Target,
  TrendingUp,
  UserCheck,
  UserMinus,
  Users,
  Wallet,
  X,
} from 'lucide-react';
import { useAuth } from '../app/AuthContext.jsx';
import { useTheme } from '../app/ThemeContext.jsx';
import { prefetchRoute } from '../app/pages.js';
import { notificationsApi } from '../api/index.js';
import {
  fetchOverview,
  overviewRetryDelay,
  shouldRetryOverview,
} from '../features/dashboard/services';
import { getAnnouncements } from '../features/announcements/services';
import PageTransition from '../components/motion/PageTransition.jsx';
import { ConfirmDialog } from '../components/ui';
import KoraChatPopup from '../features/chatbot/components/KoraChatPopup.jsx';
import KoraProactiveBanner from '../features/chatbot/components/KoraProactiveBanner.jsx';

/* ============================================================================
   Role-based Workspace Configuration
   Mỗi role có bộ nhận diện, tên nhóm và nhãn menu phù hợp công việc hằng ngày.
   ============================================================================ */

import {
  ROLE_META,
  ROUTE_CATALOG,
  stripDiacritics,
  isNavItemSelected,
  getInitials,
  buildRoleSections,
} from './navConfig.js';

function QuickSearchModal({ open, onClose, items, onSelect }) {
  const [query, setQuery] = useState('');
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef(null);

  useEffect(() => {
    if (open) {
      setQuery('');
      setActiveIndex(0);
      setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [open]);

  const filtered = useMemo(() => {
    const q = stripDiacritics(query).trim();
    if (!q) return items;
    return items.filter((item) => {
      const hay = stripDiacritics(`${item.label} ${item.sectionLabel} ${item.to}`);
      return hay.includes(q);
    });
  }, [items, query]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  if (!open) return null;

  const handleKeyDown = (e) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIndex((i) => (filtered.length ? (i + 1) % filtered.length : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIndex((i) => (filtered.length ? (i - 1 + filtered.length) % filtered.length : 0));
    } else if (e.key === 'Enter' && filtered[activeIndex]) {
      e.preventDefault();
      onSelect(filtered[activeIndex].to);
      onClose();
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-gray-950/45 px-4 pt-[12vh] backdrop-blur-[2px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Tìm kiếm nhanh"
    >
      <div
        className="w-full max-w-xl overflow-hidden rounded-[14px] border border-[color:var(--border-subtle)] bg-[var(--bg-surface)] shadow-pop"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={handleKeyDown}
      >
        <div className="flex items-center gap-3 border-b border-[color:var(--border-subtle)] px-4 py-3.5">
          <Search className="h-4 w-4 shrink-0 text-[color:var(--text-muted)]" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tìm trang chức năng (gõ không dấu cũng được)..."
            className="w-full bg-transparent text-sm text-[color:var(--text-primary)] placeholder:text-[color:var(--text-placeholder)] focus:outline-none"
          />
          <kbd className="rounded border border-gray-200 bg-gray-50 px-1.5 py-0.5 text-[11px] font-medium text-gray-500">
            ESC
          </kbd>
        </div>

        <div className="nice-scroll max-h-[360px] overflow-y-auto p-2">
          {filtered.length === 0 ? (
            <div className="py-10 text-center text-sm text-gray-500">
              Không tìm thấy trang nào khớp với “{query}”.
            </div>
          ) : (
            <ul className="space-y-0.5">
              {filtered.map((item, idx) => {
                const IconComp = item.icon;
                const active = idx === activeIndex;
                return (
                  <li key={item.to}>
                    <button
                      type="button"
                      onMouseEnter={() => setActiveIndex(idx)}
                      onClick={() => {
                        onSelect(item.to);
                        onClose();
                      }}
                      className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm transition-colors ${
                        active
                          ? 'bg-brand-50 text-brand-700'
                          : 'text-gray-700 hover:bg-gray-50'
                      }`}
                    >
                      <span
                        className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
                          active ? 'bg-brand-600 text-white' : 'bg-gray-100 text-gray-500'
                        }`}
                      >
                        <IconComp className="h-4 w-4" />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium">{item.label}</span>
                        <span className="block truncate text-xs text-gray-400">
                          {item.sectionLabel}
                        </span>
                      </span>
                      <ChevronRight className="h-4 w-4 shrink-0 text-gray-300" />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-gray-100 bg-gray-50 px-4 py-2 text-[11px] text-gray-500">
          <span>↑↓ di chuyển · Enter mở trang</span>
          <span>{filtered.length} mục theo quyền của bạn</span>
        </div>
      </div>
    </div>
  );
}

/* ============================================================================
   Main AppLayout
   ============================================================================ */

export default function AppLayout() {
  const reduce = useReducedMotion();
  const { user, logout } = useAuth();
  const { isDark, toggleTheme } = useTheme();
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [sidebarFilter, setSidebarFilter] = useState('');
  const [logoutConfirmOpen, setLogoutConfirmOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [chatPopupOpen, setChatPopupOpen] = useState(false);

  useEffect(() => {
    if (location.pathname === '/chatbot') setChatPopupOpen(false);
  }, [location.pathname]);

  const role = user?.role || 'employee';
  const roleMeta = ROLE_META[role] || ROLE_META.employee;
  const displayName = user?.fullName || user?.email || 'Người dùng';

  const sections = useMemo(() => buildRoleSections(user), [user]);
  const allItems = useMemo(() => sections.flatMap((s) => s.items), [sections]);

  // Trạng thái mở/đóng từng nhóm accordion trong sidebar.
  const [openSections, setOpenSections] = useState({});

  // Khởi tạo & tự mở nhóm đang chứa route hiện tại.
  useEffect(() => {
    setOpenSections((prev) => {
      const next = { ...prev };
      sections.forEach((sec) => {
        const hasActive = sec.items.some((item) =>
          isNavItemSelected(item.to, location.pathname),
        );
        if (hasActive) {
          next[sec.id] = true;
        } else if (next[sec.id] === undefined) {
          next[sec.id] = sec.defaultOpen;
        }
      });
      return next;
    });
  }, [sections, location.pathname]);

  // Đóng drawer mobile khi chuyển trang.
  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  // Lọc nhanh trong sidebar.
  const filteredSections = useMemo(() => {
    const q = stripDiacritics(sidebarFilter).trim();
    if (!q) return sections;
    return sections
      .map((sec) => ({
        ...sec,
        items: sec.items.filter((item) =>
          stripDiacritics(`${item.label} ${sec.label}`).includes(q),
        ),
      }))
      .filter((sec) => sec.items.length > 0);
  }, [sections, sidebarFilter]);

  // Tìm trang hiện tại cho tiêu đề tab & breadcrumb topbar.
  const activeRouteInfo = useMemo(() => {
    const sorted = [...allItems].sort((a, b) => b.to.length - a.to.length);
    return sorted.find((item) => isNavItemSelected(item.to, location.pathname)) || null;
  }, [allItems, location.pathname]);

  useEffect(() => {
    const label = activeRouteInfo?.label;
    document.title = label ? `${label} · Kora` : 'Kora · People Operations';
  }, [activeRouteInfo]);

  // Phím tắt Cmd+K / Ctrl+K mở QuickSearchModal.
  useEffect(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, []);

  // Prefetch dữ liệu trang Tổng quan khi mount.
  useEffect(() => {
    queryClient.prefetchQuery({
      queryKey: ['stats', 'overview'],
      queryFn: fetchOverview,
      retry: shouldRetryOverview,
      retryDelay: overviewRetryDelay,
      staleTime: 60_000,
    });
    queryClient.prefetchQuery({
      queryKey: ['announcements', 'latest'],
      queryFn: async () => (await getAnnouncements({ limit: 3 })).items,
      staleTime: 60_000,
    });
  }, [queryClient]);

  // Số thông báo chưa đọc.
  useEffect(() => {
    let cancelled = false;
    notificationsApi
      .unreadCount()
      .then((res) => {
        const body = res?.data ?? res;
        const count = body?.count ?? body?.unread_count ?? body?.unreadCount ?? 0;
        if (!cancelled) setUnreadCount(Number(count) || 0);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  const toggleSection = useCallback((id) => {
    setOpenSections((prev) => ({ ...prev, [id]: !prev[id] }));
  }, []);

  const renderSidebarContent = (isCompact) => (
    <div className="flex h-full flex-col bg-[#F5F5F3] text-zinc-700">
      {/* Brand + Role Workspace Header */}
      <div
        className={`flex h-14 shrink-0 items-center border-b border-zinc-200/80 ${
          isCompact ? 'justify-center px-2' : 'justify-between px-3.5'
        }`}
      >
        <NavLink
          to="/"
          className="flex min-w-0 items-center gap-2.5 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-900/20"
          title="Kora"
        >
          <img
            src="/logo.jpg"
            alt="Kora"
            className="h-9 w-9 shrink-0 rounded-xl object-cover shadow-card ring-1 ring-zinc-200/80"
          />
          {!isCompact && (
            <div className="min-w-0">
              <div className="truncate text-sm font-bold leading-tight tracking-[-0.025em] text-zinc-950">
                Kora
              </div>
              <div className="mt-0.5 flex items-center gap-1.5">
                <span className={`h-1.5 w-1.5 rounded-full ${roleMeta.dot}`} />
                <span className="truncate text-[10.5px] font-medium text-zinc-500">
                  {roleMeta.workspace}
                </span>
              </div>
            </div>
          )}
        </NavLink>

        {/* Mobile close button */}
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="flex h-8 w-8 items-center justify-center rounded-lg text-zinc-500 hover:bg-zinc-200/60 hover:text-zinc-900 lg:hidden"
          aria-label="Đóng menu"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Quick filter inside sidebar (chỉ hiện khi mở rộng) */}
      {!isCompact && (
        <div className="px-3 pt-3 pb-1.5">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-400" />
            <input
              type="text"
              value={sidebarFilter}
              onChange={(e) => setSidebarFilter(e.target.value)}
              placeholder="Lọc menu..."
              aria-label="Lọc mục trong thanh điều hướng"
              className="w-full rounded-lg border border-zinc-200/90 bg-white py-1.5 pl-8 pr-7 text-xs text-zinc-900 placeholder:text-zinc-400 transition-colors focus:border-zinc-400 focus:outline-none focus:ring-2 focus:ring-zinc-900/10"
            />
            {sidebarFilter && (
              <button
                type="button"
                onClick={() => setSidebarFilter('')}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-zinc-400 hover:text-zinc-700"
                aria-label="Xoá bộ lọc"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>
      )}

      {/* Navigation sections */}
      <nav
        aria-label="Điều hướng chính"
        className="nice-scroll flex-1 space-y-1.5 overflow-y-auto px-2.5 py-2"
      >
        {filteredSections.length === 0 ? (
          <div className="px-3 py-6 text-center text-xs text-zinc-400">
            Không có mục phù hợp.
          </div>
        ) : (
          filteredSections.map((section, idx) => {
            const isOpen = Boolean(sidebarFilter.trim()) || openSections[section.id] !== false;
            return (
              <div
                key={section.id}
                className={idx > 0 ? 'border-t border-zinc-200/70 pt-2' : ''}
              >
                {!isCompact ? (
                  <button
                    type="button"
                    onClick={() => toggleSection(section.id)}
                    className="group flex w-full items-center justify-between rounded-md px-2.5 py-1.5 text-[11px] font-medium text-zinc-500 transition-colors hover:text-zinc-900"
                    aria-expanded={isOpen}
                  >
                    <span className="truncate">{section.label}</span>
                    <span className="flex items-center gap-1">
                      <span className="text-[10px] tabular-nums text-zinc-400">
                        {section.items.length}
                      </span>
                      <ChevronDown
                        className={`h-3.5 w-3.5 text-zinc-400 transition-transform duration-200 ${
                          isOpen ? 'rotate-0' : '-rotate-90'
                        }`}
                      />
                    </span>
                  </button>
                ) : (
                  <div className="mx-auto my-2 h-px w-6 bg-zinc-200" />
                )}

                <AnimatePresence initial={false}>
                  {(isCompact || isOpen) && (
                    <motion.ul
                      key="items"
                      initial={isCompact ? false : { height: 0, opacity: 0 }}
                      animate={{ height: 'auto', opacity: 1 }}
                      exit={isCompact ? undefined : { height: 0, opacity: 0 }}
                      transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
                      className="mt-0.5 space-y-0.5 overflow-hidden"
                    >
                      {section.items.map((item) => {
                        const IconComp = item.icon;
                        const selected = isNavItemSelected(item.to, location.pathname);
                        return (
                          <li key={item.to}>
                            <NavLink
                              to={item.to}
                              end={item.end}
                              title={isCompact ? item.label : undefined}
                              onMouseEnter={() => prefetchRoute(item.to)}
                              onFocus={() => prefetchRoute(item.to)}
                              className={`group relative flex items-center rounded-lg text-[13px] transition-colors duration-150 ${
                                isCompact
                                  ? 'justify-center p-2.5'
                                  : 'gap-2.5 px-2.5 py-1.5'
                              } ${
                                selected
                                  ? 'font-semibold text-[color:var(--text-primary)]'
                                  : 'font-medium text-[color:var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[color:var(--text-primary)]'
                              }`}
                            >
                              {selected && (
                                <motion.span
                                  layoutId="sidebar-active-pill"
                                  transition={{ type: 'spring', stiffness: 450, damping: 36 }}
                                  className="absolute inset-0 rounded-lg bg-[var(--bg-surface)] shadow-card ring-1 ring-[color:var(--border-subtle)]"
                                  aria-hidden="true"
                                />
                              )}
                              <IconComp
                                className={`relative z-10 h-[17px] w-[17px] shrink-0 transition-colors ${
                                  selected
                                    ? 'text-[color:var(--accent-text)]'
                                    : 'text-[color:var(--text-muted)] group-hover:text-[color:var(--text-primary)]'
                                }`}
                              />
                              {!isCompact && (
                                <span className="relative z-10 truncate">{item.label}</span>
                              )}
                            </NavLink>
                          </li>
                        );
                      })}
                    </motion.ul>
                  )}
                </AnimatePresence>
              </div>
            );
          })
        )}
      </nav>

      {/* Sidebar Footer */}
      <div className="shrink-0 space-y-1.5 border-t border-[color:var(--border-subtle)] bg-[var(--bg-subtle)]/60 p-2.5">
        {['admin', 'hr', 'manager'].includes(role) && (
          <NavLink
            to="/jobs"
            title={isCompact ? 'Trang tuyển dụng công khai' : undefined}
            onMouseEnter={() => prefetchRoute('/jobs')}
            className={`flex items-center rounded-lg text-xs font-medium text-[color:var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-hover)] hover:text-[color:var(--text-primary)] ${
              isCompact ? 'justify-center p-2' : 'gap-2 px-2.5 py-1.5'
            }`}
          >
            <Globe className="h-3.5 w-3.5 shrink-0 text-[color:var(--text-muted)]" />
            {!isCompact && <span className="truncate">Cổng tuyển dụng công khai</span>}
          </NavLink>
        )}

        <div
          className={`flex items-center rounded-xl border border-[color:var(--border-subtle)] bg-[var(--bg-surface)] p-2 shadow-card ${
            isCompact ? 'justify-center' : 'gap-2.5'
          }`}
        >
          <div
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--action-bg)] text-xs font-semibold text-[color:var(--action-text)]"
            title={isCompact ? `${displayName} (${roleMeta.label})` : undefined}
          >
            {getInitials(displayName)}
          </div>
          {!isCompact && (
            <>
              <div className="min-w-0 flex-1">
                <div className="truncate text-[13px] font-semibold leading-tight text-[color:var(--text-primary)]">
                  {displayName}
                </div>
                <div className="mt-0.5 truncate text-[11px] font-medium text-[color:var(--text-muted)]">
                  {roleMeta.label}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setLogoutConfirmOpen(true)}
                className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-[color:var(--text-muted)] transition-colors duration-150 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-500/15 dark:hover:text-rose-400"
                title="Đăng xuất"
                aria-label="Đăng xuất"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-dvh bg-[var(--bg-canvas)] text-[color:var(--text-primary)]">
      {/* Desktop Fixed Sidebar */}
      <aside
        className={`hidden shrink-0 border-r border-[color:var(--border-subtle)] bg-[var(--bg-header)] transition-[width] duration-200 lg:sticky lg:top-0 lg:block lg:h-dvh ${
          collapsed ? 'w-[64px]' : 'w-[232px]'
        }`}
      >
        {renderSidebarContent(collapsed)}
      </aside>

      {/* Mobile Slide-Over Sidebar */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Menu điều hướng"
        >
          <div
            className="fixed inset-0 bg-zinc-950/45"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-10 h-dvh w-[272px] max-w-[85vw] border-r border-[color:var(--border-subtle)] bg-[var(--bg-header)] shadow-pop">
            {renderSidebarContent(false)}
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Sticky Topbar */}
        <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[color:var(--border-subtle)] bg-[var(--bg-surface)]/95 px-4 backdrop-blur-sm lg:px-6">
          {/* Left: Toggle + Breadcrumb */}
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="flex h-8 w-8 items-center justify-center rounded-lg border border-[color:var(--border-subtle)] bg-[var(--bg-surface)] text-[color:var(--text-secondary)] transition-colors duration-150 hover:bg-[var(--bg-hover)] lg:hidden"
              aria-label="Mở menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setCollapsed((v) => !v)}
              className="hidden h-8 w-8 items-center justify-center rounded-lg border border-[color:var(--border-subtle)] bg-[var(--bg-surface)] text-[color:var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-hover)] hover:text-[color:var(--text-primary)] lg:flex"
              aria-label={collapsed ? 'Mở rộng thanh điều hướng' : 'Thu gọn thanh điều hướng'}
              title={collapsed ? 'Mở rộng sidebar' : 'Thu gọn sidebar'}
            >
              {collapsed ? (
                <PanelLeftOpen className="h-4 w-4" />
              ) : (
                <PanelLeftClose className="h-4 w-4" />
              )}
            </button>

            <div className="min-w-0">
              {activeRouteInfo ? (
                <div className="flex items-center gap-1.5 text-sm">
                  <span className="hidden text-[color:var(--text-muted)] sm:inline">
                    {activeRouteInfo.sectionLabel}
                  </span>
                  <ChevronRight className="hidden h-3.5 w-3.5 text-[color:var(--text-placeholder)] sm:inline" />
                  <span className="truncate font-semibold text-[color:var(--text-primary)]">
                    {activeRouteInfo.label}
                  </span>
                </div>
              ) : (
                <span className="truncate text-sm font-semibold text-[color:var(--text-primary)]">
                  Kora
                </span>
              )}
            </div>
          </div>

          {/* Center: Command Palette Search Trigger */}
          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            className="hidden h-8 w-full max-w-xs items-center gap-2 rounded-lg border border-[color:var(--border-subtle)] bg-[var(--bg-subtle)]/70 px-3 text-xs text-[color:var(--text-muted)] transition-colors duration-150 hover:border-[color:var(--border-strong)] hover:bg-[var(--bg-surface)] md:flex lg:max-w-sm"
            aria-label="Tìm kiếm nhanh trang"
          >
            <Search className="h-3.5 w-3.5 shrink-0 text-[color:var(--text-muted)]" />
            <span className="flex-1 truncate text-left">Tìm nhanh chức năng...</span>
            <kbd className="rounded border border-[color:var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5 text-[10px] font-semibold text-[color:var(--text-muted)]">
              ⌘K
            </kbd>
          </button>

          {/* Right: Role Pill + Theme Toggle + Notification Bell + Collapsed Logout */}
          <div className="flex items-center gap-2">
            <span
              className={`hidden items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11.5px] font-medium ring-1 ring-inset xl:inline-flex ${roleMeta.badge}`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${roleMeta.dot}`} />
              {roleMeta.label}
            </span>

            <button
              type="button"
              onClick={toggleTheme}
              className="flex h-8 w-8 items-center justify-center rounded-lg border border-[color:var(--border-subtle)] bg-[var(--bg-surface)] text-[color:var(--text-secondary)] transition-colors duration-150 hover:bg-[var(--bg-hover)] hover:text-[color:var(--text-primary)]"
              aria-label={isDark ? 'Chuyển sang giao diện sáng' : 'Chuyển sang giao diện tối'}
              title={isDark ? 'Giao diện sáng' : 'Giao diện tối'}
            >
              {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <button
              type="button"
              onClick={() => navigate('/notifications')}
              className="relative flex h-8 w-8 items-center justify-center rounded-lg border border-[color:var(--border-subtle)] bg-[var(--bg-surface)] text-[color:var(--text-secondary)] transition-colors duration-150 hover:bg-[var(--bg-hover)] hover:text-[color:var(--text-primary)]"
              aria-label={
                unreadCount > 0 ? `Thông báo, ${unreadCount} chưa đọc` : 'Thông báo'
              }
              title="Thông báo"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-bold text-white ring-2 ring-[color:var(--bg-surface)]">
                  {unreadCount > 9 ? '9+' : unreadCount}
                </span>
              )}
            </button>

            {collapsed && (
              <button
                type="button"
                onClick={() => setLogoutConfirmOpen(true)}
                className="hidden h-8 w-8 items-center justify-center rounded-lg border border-[color:var(--border-subtle)] bg-[var(--bg-surface)] text-[color:var(--text-muted)] transition-colors duration-150 hover:border-rose-300 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-500/15 dark:hover:text-rose-400 lg:flex"
                title="Đăng xuất"
                aria-label="Đăng xuất"
              >
                <LogOut className="h-4 w-4" />
              </button>
            )}
          </div>
        </header>

        {/* Page Body */}
        <main className="min-w-0 flex-1">
          <PageTransition key={location.pathname}>
            <Outlet />
          </PageTransition>
        </main>
      </div>

      {/* Floating Kora AI Copilot Launcher + Synced Chat Popup */}
      {location.pathname !== '/chatbot' && (
        <>
          <KoraProactiveBanner
            hidden={chatPopupOpen}
            onOpenChat={() => setChatPopupOpen(true)}
          />
          <KoraChatPopup open={chatPopupOpen} onClose={() => setChatPopupOpen(false)} />
          <motion.button
            type="button"
            onClick={() => setChatPopupOpen((v) => !v)}
            initial={{ opacity: 0, scale: 0.85, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            whileHover={{ y: -2, scale: 1.03 }}
            whileTap={{ scale: 0.96 }}
            transition={{ type: 'spring', stiffness: 400, damping: 24 }}
            className={`fixed bottom-5 right-5 z-40 flex items-center gap-2.5 rounded-full border py-1.5 pl-1.5 pr-4 text-xs font-semibold shadow-pop backdrop-blur-md transition-colors ${
              chatPopupOpen
                ? 'border-zinc-900 bg-zinc-900 text-white'
                : 'border-zinc-200/90 bg-white/95 text-zinc-900 hover:border-zinc-900'
            }`}
            title={chatPopupOpen ? 'Thu gọn Kora AI' : 'Mở nhanh Kora AI'}
            aria-expanded={chatPopupOpen}
          >
            <span className="relative h-9 w-9 shrink-0">
              <span className="block h-full w-full overflow-hidden rounded-full bg-[#FFF9F2] ring-1 ring-zinc-200/90">
                <motion.img
                  src="/logo.jpg"
                  alt="Kora AI"
                  animate={reduce ? undefined : { y: [0, -1.5, 0], rotate: [-2, 2, -2] }}
                  transition={{ duration: 3.4, repeat: Infinity, ease: 'easeInOut' }}
                  className="h-full w-full object-cover"
                />
              </span>
              <span
                className={`absolute -bottom-0.5 -right-0.5 h-3 w-3 rounded-full bg-teal-500 ring-2 ${
                  chatPopupOpen ? 'ring-zinc-900' : 'ring-white'
                }`}
              >
                <span className="absolute inset-0 animate-ping rounded-full bg-teal-400 opacity-70" />
              </span>
            </span>
            <span className="hidden sm:inline">
              {chatPopupOpen ? 'Thu gọn' : 'Hỏi Kora AI'}
            </span>
          </motion.button>
        </>
      )}

      {/* Quick Search Modal (⌘K) */}
      <QuickSearchModal
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        items={allItems}
        onSelect={(to) => navigate(to)}
      />

      {/* Logout Confirm Dialog */}
      <ConfirmDialog
        open={logoutConfirmOpen}
        title="Đăng xuất?"
        description="Bạn có chắc chắn muốn đăng xuất khỏi hệ thống? Bạn sẽ cần đăng nhập lại để tiếp tục sử dụng."
        confirmLabel="Đăng xuất"
        cancelLabel="Huỷ"
        onConfirm={() => {
          setLogoutConfirmOpen(false);
          logout();
        }}
        onCancel={() => setLogoutConfirmOpen(false)}
      />
    </div>
  );
}
