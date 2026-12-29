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
  Network,
  Newspaper,
  PanelLeftClose,
  PanelLeftOpen,
  QrCode,
  Repeat,
  Search,
  Shield,
  Sparkles,
  Target,
  TrendingUp,
  UserCheck,
  UserMinus,
  Users,
  Wallet,
  X,
} from 'lucide-react';

export const ROLE_META = {
  admin: {
    label: 'Quản trị viên',
    workspace: 'Admin Console',
    badge: 'bg-violet-50 text-violet-700 ring-violet-200',
    dot: 'bg-violet-500',
    avatar: 'bg-violet-600 text-white',
  },
  hr: {
    label: 'Nhân sự (HR)',
    workspace: 'HR Workspace',
    badge: 'bg-brand-50 text-brand-700 ring-brand-200',
    dot: 'bg-brand-600',
    avatar: 'bg-brand-600 text-white',
  },
  manager: {
    label: 'Trưởng phòng',
    workspace: 'Manager Hub',
    badge: 'bg-teal-50 text-teal-700 ring-teal-200',
    dot: 'bg-teal-500',
    avatar: 'bg-teal-600 text-white',
  },
  employee: {
    label: 'Nhân viên',
    workspace: 'Self-Service',
    badge: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
    dot: 'bg-emerald-500',
    avatar: 'bg-emerald-600 text-white',
  },
};

// Danh mục route gốc: icon + quyền truy cập.
export const ROUTE_CATALOG = {
  '/': { label: 'Tổng quan', icon: LayoutDashboard, end: true },
  '/chatbot': { label: 'Chatbot HR', icon: Bot },
  '/briefing': { label: 'Báo cáo điều hành', icon: Sparkles, roles: ['admin', 'hr'] },
  '/admin': { label: 'Quản trị hệ thống', icon: Shield, roles: ['admin'] },
  '/employees': { label: 'Nhân viên', icon: Users, roles: ['admin', 'hr', 'manager'] },
  '/departments': { label: 'Phòng ban', icon: Building2, roles: ['admin', 'hr', 'manager'] },
  '/org-chart': { label: 'Sơ đồ tổ chức', icon: Network, roles: ['admin', 'hr', 'manager'] },
  '/team-calendar': { label: 'Lịch team', icon: CalendarDays, roles: ['admin', 'hr', 'manager'] },
  '/attendance': { label: 'Chấm công', icon: Clock },
  '/checkin-qr': { label: 'Chấm công QR', icon: QrCode, roles: ['admin', 'hr'] },
  '/leave': { label: 'Nghỉ phép', icon: Calendar },
  '/holidays': { label: 'Ngày lễ', icon: CalendarClock, roles: ['admin', 'hr'] },
  '/shifts': { label: 'Ca làm', icon: CalendarClock },
  '/shift-swaps': { label: 'Đổi ca', icon: Repeat },
  '/payroll': { label: 'Bảng lương', icon: Wallet },
  '/performance': { label: 'Hiệu suất', icon: TrendingUp },
  '/onboarding': { label: 'Hội nhập', icon: UserCheck },
  '/probation': { label: 'Thử việc', icon: ClipboardCheck, roles: ['admin', 'hr', 'manager'] },
  '/disciplinary': { label: 'Kỷ luật', icon: AlertTriangle, roles: ['admin', 'hr', 'manager'] },
  '/offboarding': { label: 'Nghỉ việc', icon: UserMinus, roles: ['admin', 'hr'] },
  '/documents': { label: 'Hồ sơ & giấy tờ', icon: FileText },
  '/skills': { label: 'Bản đồ năng lực', icon: Target },
  '/training': { label: 'Đào tạo', icon: GraduationCap },
  '/assets': { label: 'Tài sản', icon: Laptop },
  '/recruitment': { label: 'Tuyển dụng', icon: Briefcase, roles: ['admin', 'hr', 'manager'] },
  '/offer-letters': { label: 'Thư mời nhận việc', icon: FileSignature, roles: ['admin', 'hr'] },
  '/attrition-risk': { label: 'Nguy cơ nghỉ việc', icon: AlertTriangle, roles: ['admin', 'hr', 'manager'] },
  '/mock-interview': { label: 'Phỏng vấn thử AI', icon: Mic },
  '/reports': { label: 'Báo cáo', icon: BarChart3, roles: ['admin', 'hr', 'manager'] },
  '/announcements': { label: 'Thông báo', icon: Megaphone },
  '/feed': { label: 'Bảng tin', icon: Newspaper },
  '/kudos': { label: 'Vinh danh', icon: Award },
  '/surveys': { label: 'Khảo sát', icon: HeartHandshake },
  '/my-journey': { label: 'Hành trình của tôi', icon: Compass, needsEmployee: true },
  '/rewards': { label: 'Cửa hàng quà', icon: Gift, needsEmployee: true },
};

// Cấu trúc sidebar tách riêng theo từng vai trò (tên nhóm, thứ tự, nhãn, trạng thái mở mặc định).
export const ROLE_SECTIONS = {
  admin: [
    {
      id: 'core',
      label: 'Hệ thống',
      defaultOpen: true,
      items: [
        { to: '/' },
        { to: '/admin' },
        { to: '/briefing' },
        { to: '/chatbot', label: 'Chatbot AI & KB' },
      ],
    },
    {
      id: 'people',
      label: 'Nhân sự & Tổ chức',
      defaultOpen: true,
      items: [
        { to: '/employees' },
        { to: '/departments' },
        { to: '/org-chart' },
        { to: '/team-calendar' },
        { to: '/documents' },
        { to: '/onboarding' },
        { to: '/probation' },
        { to: '/offboarding' },
      ],
    },
    {
      id: 'ops',
      label: 'Chấm công & Lương',
      defaultOpen: false,
      items: [
        { to: '/attendance' },
        { to: '/checkin-qr' },
        { to: '/leave' },
        { to: '/holidays' },
        { to: '/shifts' },
        { to: '/shift-swaps' },
        { to: '/payroll' },
        { to: '/assets' },
      ],
    },
    {
      id: 'talent',
      label: 'Tuyển dụng & Đánh giá',
      defaultOpen: false,
      items: [
        { to: '/recruitment' },
        { to: '/offer-letters' },
        { to: '/performance' },
        { to: '/skills' },
        { to: '/training' },
        { to: '/disciplinary' },
        { to: '/attrition-risk' },
        { to: '/reports' },
      ],
    },
    {
      id: 'culture',
      label: 'Truyền thông & Nội bộ',
      defaultOpen: false,
      items: [
        { to: '/announcements' },
        { to: '/feed' },
        { to: '/kudos' },
        { to: '/surveys' },
        { to: '/mock-interview' },
        { to: '/my-journey' },
        { to: '/rewards' },
      ],
    },
  ],
  hr: [
    {
      id: 'core',
      label: 'Tổng quan & AI',
      defaultOpen: true,
      items: [
        { to: '/' },
        { to: '/chatbot', label: 'Chatbot AI & KB' },
        { to: '/briefing' },
        { to: '/reports' },
      ],
    },
    {
      id: 'people',
      label: 'Nhân sự & Tổ chức',
      defaultOpen: true,
      items: [
        { to: '/employees' },
        { to: '/departments' },
        { to: '/org-chart' },
        { to: '/team-calendar' },
        { to: '/documents' },
        { to: '/onboarding' },
        { to: '/probation' },
        { to: '/offboarding' },
      ],
    },
    {
      id: 'time-pay',
      label: 'Chấm công & Lương',
      defaultOpen: true,
      items: [
        { to: '/attendance' },
        { to: '/checkin-qr' },
        { to: '/leave' },
        { to: '/holidays' },
        { to: '/shifts' },
        { to: '/shift-swaps' },
        { to: '/payroll' },
      ],
    },
    {
      id: 'talent',
      label: 'Tuyển dụng & Phát triển',
      defaultOpen: false,
      items: [
        { to: '/recruitment' },
        { to: '/offer-letters' },
        { to: '/attrition-risk' },
        { to: '/performance' },
        { to: '/skills' },
        { to: '/training' },
        { to: '/disciplinary' },
        { to: '/assets' },
        { to: '/mock-interview' },
      ],
    },
    {
      id: 'culture',
      label: 'Văn hóa & Cá nhân',
      defaultOpen: false,
      items: [
        { to: '/announcements' },
        { to: '/feed' },
        { to: '/kudos' },
        { to: '/surveys' },
        { to: '/my-journey' },
        { to: '/rewards' },
      ],
    },
  ],
  manager: [
    {
      id: 'core',
      label: 'Tổng quan',
      defaultOpen: true,
      items: [
        { to: '/' },
        { to: '/chatbot', label: 'Trợ lý AI HR' },
      ],
    },
    {
      id: 'team',
      label: 'Quản lý đội nhóm',
      defaultOpen: true,
      items: [
        { to: '/employees', label: 'Nhân sự team' },
        { to: '/leave', label: 'Duyệt nghỉ phép' },
        { to: '/team-calendar' },
        { to: '/probation' },
        { to: '/performance', label: 'Hiệu suất team' },
        { to: '/disciplinary' },
        { to: '/departments' },
        { to: '/org-chart' },
      ],
    },
    {
      id: 'growth',
      label: 'Tuyển dụng & Báo cáo',
      defaultOpen: true,
      items: [
        { to: '/recruitment' },
        { to: '/attrition-risk' },
        { to: '/reports' },
      ],
    },
    {
      id: 'personal',
      label: 'Cá nhân',
      defaultOpen: false,
      items: [
        { to: '/attendance' },
        { to: '/payroll', label: 'Phiếu lương của tôi' },
        { to: '/shifts' },
        { to: '/shift-swaps' },
        { to: '/documents' },
        { to: '/onboarding' },
        { to: '/skills' },
        { to: '/training' },
        { to: '/assets' },
        { to: '/my-journey' },
        { to: '/rewards' },
        { to: '/mock-interview' },
      ],
    },
    {
      id: 'culture',
      label: 'Truyền thông',
      defaultOpen: false,
      items: [
        { to: '/announcements' },
        { to: '/feed' },
        { to: '/kudos' },
        { to: '/surveys' },
      ],
    },
  ],
  employee: [
    {
      id: 'core',
      label: 'Không gian làm việc',
      defaultOpen: true,
      items: [
        { to: '/' },
        { to: '/chatbot', label: 'Trợ lý AI HR' },
      ],
    },
    {
      id: 'self-service',
      label: 'Cá nhân & Tự phục vụ',
      defaultOpen: true,
      items: [
        { to: '/attendance' },
        { to: '/leave', label: 'Nghỉ phép của tôi' },
        { to: '/payroll', label: 'Phiếu lương của tôi' },
        { to: '/shifts' },
        { to: '/shift-swaps' },
        { to: '/documents', label: 'Hồ sơ của tôi' },
      ],
    },
    {
      id: 'career',
      label: 'Phát triển & Đãi ngộ',
      defaultOpen: true,
      items: [
        { to: '/my-journey' },
        { to: '/rewards' },
        { to: '/skills' },
        { to: '/performance', label: 'Hiệu suất của tôi' },
        { to: '/training' },
        { to: '/onboarding', label: 'Hội nhập của tôi' },
        { to: '/mock-interview' },
      ],
    },
    {
      id: 'community',
      label: 'Nội bộ & Tiện ích',
      defaultOpen: false,
      items: [
        { to: '/feed' },
        { to: '/kudos' },
        { to: '/announcements' },
        { to: '/surveys' },
        { to: '/assets', label: 'Tài sản được cấp' },
      ],
    },
  ],
};

export function stripDiacritics(value) {
  return String(value || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/g, 'd');
}

export function isNavItemSelected(to, pathname) {
  if (to === '/') return pathname === '/';
  return pathname === to || pathname.startsWith(`${to}/`);
}

export function getInitials(name) {
  const parts = String(name || '?').trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return '?';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function buildRoleSections(user) {
  const role = user?.role || 'employee';
  const hasEmployee = Boolean(user?.employeeId);
  const template = ROLE_SECTIONS[role] || ROLE_SECTIONS.employee;

  return template
    .map((sec) => {
      const items = sec.items
        .map((entry) => {
          const base = ROUTE_CATALOG[entry.to];
          if (!base) return null;
          if (base.roles && !base.roles.includes(role)) return null;
          if (base.needsEmployee && !hasEmployee) return null;
          return {
            to: entry.to,
            label: entry.label || base.label,
            icon: base.icon,
            end: base.end,
            sectionId: sec.id,
            sectionLabel: sec.label,
          };
        })
        .filter(Boolean);
      return { ...sec, items };
    })
    .filter((sec) => sec.items.length > 0);
}

/* ============================================================================
   Command Palette Modal (⌘K / Ctrl+K)
   ============================================================================ */

