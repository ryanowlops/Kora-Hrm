import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { motion, useReducedMotion } from 'motion/react';
import { ArrowRight, CheckCircle2, Lock, Mail, ShieldCheck, Sparkles, Users } from 'lucide-react';
import { useAuth } from '../../../app/AuthContext.jsx';
import { prefetchRoute } from '../../../app/pages.js';
import api from '../../../api/axiosClient';
import { login } from '../services';
import { Alert, Button } from '../../../components/ui';
import { IconEye, IconEyeOff } from '../../../components/icons.jsx';

const ERROR_MESSAGES = {
  INVALID_CREDENTIALS: 'Email hoặc mật khẩu không đúng. Vui lòng kiểm tra lại.',
  UNAUTHORIZED: 'Email hoặc mật khẩu không đúng. Vui lòng kiểm tra lại.',
  ACCOUNT_DISABLED: 'Tài khoản đã bị khóa. Vui lòng liên hệ phòng nhân sự (HR).',
  ACCOUNT_LOCKED: 'Tài khoản đã bị khóa tạm thời. Vui lòng liên hệ phòng nhân sự (HR).',
  TOO_MANY_REQUESTS: 'Bạn đã đăng nhập sai quá nhiều lần. Vui lòng thử lại sau ít phút.',
  VALIDATION_ERROR: 'Thông tin đăng nhập chưa hợp lệ. Vui lòng kiểm tra lại các trường bên dưới.',
  NETWORK_ERROR: 'Không kết nối được tới máy chủ. Vui lòng kiểm tra mạng và thử lại.',
  SERVER_ERROR: 'Máy chủ đang gặp sự cố. Vui lòng thử lại sau ít phút.',
};

function validateForm({ email, password }) {
  const errors = {};
  const emailValue = email.trim();
  if (!emailValue) {
    errors.email = 'Vui lòng nhập email.';
  } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailValue)) {
    errors.email = 'Email chưa đúng định dạng (ví dụ: ten@congty.vn).';
  }
  if (!password) {
    errors.password = 'Vui lòng nhập mật khẩu.';
  }
  return errors;
}

export default function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const reduce = useReducedMotion();
  const { user: authUser, loading: authLoading, refreshUser } = useAuth();

  const [values, setValues] = useState({ email: '', password: '' });
  const [fieldErrors, setFieldErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!authLoading && authUser) {
      navigate('/', { replace: true });
    }
  }, [authLoading, authUser, navigate]);

  useEffect(() => {
    api.get('/health').catch(() => {});
    prefetchRoute('/');
  }, []);

  const handleChange = (e) => {
    const { name, value } = e.target;
    setValues((prev) => ({ ...prev, [name]: value }));
    setFieldErrors((prev) => (prev[name] ? { ...prev, [name]: undefined } : prev));
    if (formError) setFormError('');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFormError('');

    const errors = validateForm(values);
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors);
      return;
    }

    setSubmitting(true);
    try {
      await login(values.email.trim(), values.password);
      await refreshUser();
      const redirectTo = location.state?.from?.pathname || '/';
      navigate(redirectTo, { replace: true });
    } catch (err) {
      const serverFieldErrors = err?.fieldErrors || {};
      if (Object.keys(serverFieldErrors).length > 0) {
        setFieldErrors(serverFieldErrors);
      }
      setFormError(
        ERROR_MESSAGES[err?.code] ||
          err?.message ||
          'Đăng nhập thất bại. Vui lòng thử lại.',
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F5F4F0] p-3 font-sans text-zinc-900 antialiased sm:p-4 lg:p-5">
      <div className="mx-auto grid min-h-[calc(100vh-2.5rem)] max-w-[1440px] grid-cols-1 overflow-hidden rounded-[28px] border border-zinc-200/90 bg-white shadow-pop lg:grid-cols-12">
        {/* ================= Cột trái: Showcase nổi bật có Preview Card thật ================= */}
        <div
          className="relative hidden flex-col justify-between overflow-hidden bg-[#121619] p-10 text-white lg:col-span-7 lg:flex xl:p-12"
          style={{
            backgroundImage:
              'radial-gradient(ellipse 75% 55% at 85% 15%, rgba(20,184,166,0.22), transparent 60%), radial-gradient(ellipse 65% 55% at 10% 95%, rgba(217,119,6,0.16), transparent 60%)',
          }}
        >
          {/* Lưới kiến trúc siêu mờ */}
          <div
            className="pointer-events-none absolute inset-0 opacity-[0.06]"
            style={{
              backgroundImage:
                'linear-gradient(to right, #ffffff 1px, transparent 1px), linear-gradient(to bottom, #ffffff 1px, transparent 1px)',
              backgroundSize: '44px 44px',
            }}
            aria-hidden="true"
          />

          {/* Top brand bar */}
          <div className="relative z-10 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <img
                src="/logo.jpg"
                alt="Kora"
                className="h-11 w-11 rounded-2xl object-cover shadow-lg ring-2 ring-white/15"
              />
              <div>
                <div className="text-lg font-bold leading-tight tracking-[-0.03em] text-white">
                  Kora
                </div>
                <div className="text-xs font-medium text-zinc-400">
                  People Operations & AI
                </div>
              </div>
            </div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.06] px-3 py-1 text-[11px] font-medium text-teal-300 backdrop-blur-sm">
              <span className="h-1.5 w-1.5 rounded-full bg-teal-400" />
              Enterprise Suite 2026
            </span>
          </div>

          {/* Middle: Headline + Floating Visual Product Preview */}
          <div className="relative z-10 my-auto py-8">
            <motion.div
              initial={reduce ? false : { opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
              className="max-w-xl"
            >
              <h2 className="text-3xl font-bold leading-[1.15] tracking-[-0.03em] text-white xl:text-[40px]">
                Quản trị đội ngũ{' '}
                <span className="bg-gradient-to-r from-teal-300 via-emerald-200 to-amber-200 bg-clip-text text-transparent">
                  tinh gọn, minh bạch
                </span>{' '}
                và thông minh hơn.
              </h2>
              <p className="mt-3.5 max-w-lg text-sm leading-relaxed text-zinc-400">
                Tất cả hồ sơ nhân sự, chấm công realtime, bảng lương, sơ đồ tổ chức và Trợ lý AI tra cứu quy chế trong một không gian thống nhất.
              </p>
            </motion.div>

            {/* Cụm Preview Cards nổi — tạo chiều sâu sản phẩm thật */}
            <div className="mt-8 grid max-w-xl grid-cols-1 gap-4 sm:grid-cols-12">
              {/* Card 1: Mini Live Workforce Analytics */}
              <motion.div
                initial={reduce ? false : { opacity: 0, y: 18 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: 0.1, ease: [0.22, 1, 0.36, 1] }}
                className="rounded-2xl border border-white/10 bg-white/[0.06] p-4 backdrop-blur-md sm:col-span-7"
              >
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-300">
                    <Users className="h-3.5 w-3.5 text-teal-400" />
                    Tổng quan nhân sự
                  </span>
                  <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10.5px] font-semibold text-emerald-300">
                    Live DB
                  </span>
                </div>
                <div className="mt-3 flex items-baseline gap-2.5">
                  <span className="text-3xl font-bold tabular-nums tracking-tight text-white">
                    98.4%
                  </span>
                  <span className="text-xs text-zinc-400">chuyên cần đúng giờ</span>
                </div>
                {/* Mini animated bar visual */}
                <div className="mt-4 flex h-12 items-end gap-2">
                  {[58, 76, 68, 92, 84, 96, 88].map((h, i) => (
                    <motion.div
                      key={i}
                      initial={reduce ? false : { height: 0 }}
                      animate={{ height: `${h}%` }}
                      transition={{ duration: 0.55, delay: 0.2 + i * 0.05, ease: [0.22, 1, 0.36, 1] }}
                      className={`flex-1 rounded-t-md ${
                        i === 5
                          ? 'bg-gradient-to-t from-teal-600 to-teal-300'
                          : 'bg-white/15'
                      }`}
                    />
                  ))}
                </div>
              </motion.div>

              {/* Card 2: Cute Kora AI Assistant Preview */}
              <motion.div
                initial={reduce ? false : { opacity: 0, y: 18 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: 0.2, ease: [0.22, 1, 0.36, 1] }}
                className="flex flex-col justify-between rounded-2xl border border-white/10 bg-white/[0.06] p-4 backdrop-blur-md sm:col-span-5"
              >
                <div className="flex items-center gap-2.5">
                  <motion.img
                    src="/agent-avatar.jpg"
                    alt="Kora AI"
                    animate={
                      reduce
                        ? undefined
                        : { y: [0, -3, 0], rotate: [-2, 2, -2] }
                    }
                    transition={{ duration: 3.2, repeat: Infinity, ease: 'easeInOut' }}
                    className="h-10 w-10 rounded-xl object-cover ring-2 ring-teal-400/40"
                  />
                  <div className="min-w-0">
                    <div className="flex items-center gap-1 text-xs font-semibold text-white">
                      <Sparkles className="h-3 w-3 text-amber-300" />
                      Kora AI
                    </div>
                    <div className="text-[10.5px] text-teal-300">RAG + Thống kê</div>
                  </div>
                </div>
                <div className="mt-3 rounded-xl bg-black/30 p-2.5 text-[11.5px] leading-relaxed text-zinc-200">
                  “Phòng Kỹ thuật có <strong className="text-white">17 NV</strong> · Phép năm còn <strong className="text-teal-300">12 ngày</strong>.”
                </div>
              </motion.div>
            </div>
          </div>

          {/* Bottom trust strip */}
          <div className="relative z-10 flex flex-wrap items-center justify-between gap-3 border-t border-white/10 pt-5 text-xs text-zinc-400">
            <div className="flex flex-wrap items-center gap-4">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-teal-400" />
                Phân quyền 4 cấp
              </span>
              <span className="inline-flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-teal-400" />
                Bảo mật JWT
              </span>
            </div>
            <span>© 2026 Kora People Operations</span>
          </div>
        </div>

        {/* ================= Cột phải: Form đăng nhập sắc nét ================= */}
        <div className="flex flex-col items-center justify-center bg-white px-6 py-10 sm:px-10 lg:col-span-5">
          <motion.div
            className="w-full max-w-[380px]"
            initial={reduce ? false : { opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={reduce ? { duration: 0 } : { duration: 0.32, ease: [0.22, 1, 0.36, 1] }}
          >
            {/* Mobile / Form header */}
            <div className="mb-8">
              <div className="mb-5 flex items-center gap-3">
                <img
                  src="/logo.jpg"
                  alt="Kora"
                  className="h-12 w-12 rounded-2xl object-cover shadow-lift ring-1 ring-zinc-200"
                />
                <div>
                  <span className="block text-xs font-semibold uppercase tracking-wider text-teal-700">
                    Kora Workspace
                  </span>
                  <h1 className="text-2xl font-bold tracking-[-0.025em] text-zinc-950">
                    Chào mừng trở lại
                  </h1>
                </div>
              </div>
              <p className="text-sm leading-relaxed text-zinc-500">
                Đăng nhập bằng tài khoản doanh nghiệp để tiếp tục quản trị nhân sự.
              </p>
            </div>

            {formError && (
              <Alert tone="error" className="mb-5">
                {formError}
              </Alert>
            )}

            <form onSubmit={handleSubmit} noValidate className="space-y-4">
              <div>
                <label htmlFor="login-email" className="ui-label">
                  Email công ty
                </label>
                <div className="relative">
                  <Mail className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
                  <input
                    id="login-email"
                    name="email"
                    type="email"
                    placeholder="ten@congty.vn"
                    autoComplete="email"
                    value={values.email}
                    onChange={handleChange}
                    aria-invalid={Boolean(fieldErrors.email)}
                    aria-describedby={fieldErrors.email ? 'login-email-error' : undefined}
                    disabled={submitting}
                    className={`h-11 w-full rounded-xl border bg-zinc-50/70 pl-10 pr-3.5 text-sm text-zinc-950 placeholder:text-zinc-400 transition-all focus:bg-white focus:outline-none focus:ring-4 ${
                      fieldErrors.email
                        ? 'border-rose-400 focus:border-rose-500 focus:ring-rose-500/15'
                        : 'border-zinc-200 hover:border-zinc-300 focus:border-zinc-900 focus:ring-zinc-900/10'
                    }`}
                  />
                </div>
                {fieldErrors.email && (
                  <div
                    id="login-email-error"
                    className="mt-1.5 text-xs font-medium text-rose-600"
                    role="alert"
                  >
                    {fieldErrors.email}
                  </div>
                )}
              </div>

              <div>
                <label htmlFor="login-password" className="ui-label">
                  Mật khẩu
                </label>
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
                  <input
                    id="login-password"
                    name="password"
                    type={showPassword ? 'text' : 'password'}
                    placeholder="Nhập mật khẩu"
                    autoComplete="current-password"
                    value={values.password}
                    onChange={handleChange}
                    aria-invalid={Boolean(fieldErrors.password)}
                    aria-describedby={fieldErrors.password ? 'login-password-error' : undefined}
                    disabled={submitting}
                    className={`h-11 w-full rounded-xl border bg-zinc-50/70 pl-10 pr-11 text-sm text-zinc-950 placeholder:text-zinc-400 transition-all focus:bg-white focus:outline-none focus:ring-4 ${
                      fieldErrors.password
                        ? 'border-rose-400 focus:border-rose-500 focus:ring-rose-500/15'
                        : 'border-zinc-200 hover:border-zinc-300 focus:border-zinc-900 focus:ring-zinc-900/10'
                    }`}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    className="absolute right-2 top-1/2 -translate-y-1/2 rounded-lg p-2 text-zinc-400 transition hover:bg-zinc-100 hover:text-zinc-700"
                    tabIndex={-1}
                    aria-label={showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
                  >
                    {showPassword ? <IconEyeOff size={17} /> : <IconEye size={17} />}
                  </button>
                </div>
                {fieldErrors.password && (
                  <div
                    id="login-password-error"
                    className="mt-1.5 text-xs font-medium text-rose-600"
                    role="alert"
                  >
                    {fieldErrors.password}
                  </div>
                )}
              </div>

              <div className="pt-2">
                <Button
                  type="submit"
                  variant="primary"
                  size="lg"
                  loading={submitting}
                  className="h-11 w-full rounded-xl text-sm font-semibold"
                >
                  {submitting ? (
                    'Đang đăng nhập…'
                  ) : (
                    <>
                      <span>Đăng nhập vào Kora</span>
                      <ArrowRight className="h-4 w-4" />
                    </>
                  )}
                </Button>
              </div>
            </form>

            <div className="mt-8 border-t border-zinc-100 pt-5 text-center text-xs leading-relaxed text-zinc-500">
              Chưa có tài khoản hoặc quên mật khẩu? Liên hệ phòng Nhân sự (HR) để được cấp quyền truy cập.
            </div>
          </motion.div>
        </div>
      </div>
    </div>
  );
}
