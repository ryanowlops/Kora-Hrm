import { useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion, useAnimate, useReducedMotion } from 'motion/react';
import { ArrowRight, ShieldCheck } from 'lucide-react';
import { useAuth } from '../../../app/AuthContext.jsx';
import { prefetchRoute } from '../../../app/pages.js';
import api from '../../../api/axiosClient';
import { login } from '../services';
import { Alert, Button } from '../../../components/ui';
import { IconEye, IconEyeOff } from '../../../components/icons.jsx';
import LoginShowcase from '../components/LoginShowcase.jsx';

const EASE = [0.22, 1, 0.36, 1];
const REMEMBER_EMAIL_KEY = 'kora_remembered_email';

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

const INPUT_BASE =
  'h-11 w-full rounded-xl border bg-white text-sm text-[#171918] placeholder:text-[#A3A6A4] transition-[border-color,box-shadow] duration-150 focus:outline-none focus:ring-4 disabled:bg-[#F7F7F5]';
const INPUT_OK =
  'border-[#DAD7CE] hover:border-[#BDB8AC] focus:border-[#0D6E66] focus:ring-[#0D6E66]/10';
const INPUT_ERR = 'border-rose-400 focus:border-rose-500 focus:ring-rose-500/12';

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

function formatTodayVi() {
  const s = new Intl.DateTimeFormat('vi-VN', {
    weekday: 'long',
    day: '2-digit',
    month: 'long',
    year: 'numeric',
  }).format(new Date());
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function readRememberedEmail() {
  try {
    return window.localStorage.getItem(REMEMBER_EMAIL_KEY) || '';
  } catch {
    return '';
  }
}

function FieldError({ id, message, reduce }) {
  return (
    <AnimatePresence initial={false}>
      {message && (
        <motion.div
          key={id}
          id={id}
          role="alert"
          initial={reduce ? false : { opacity: 0, y: -4 }}
          animate={{ opacity: 1, y: 0 }}
          exit={reduce ? undefined : { opacity: 0, y: -4 }}
          transition={{ duration: 0.18, ease: EASE }}
          className="mt-1.5 text-xs font-medium text-rose-600"
        >
          {message}
        </motion.div>
      )}
    </AnimatePresence>
  );
}

export default function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const reduce = useReducedMotion();
  const [formScope, animateForm] = useAnimate();
  const { user: authUser, loading: authLoading, refreshUser } = useAuth();

  const [values, setValues] = useState(() => ({ email: readRememberedEmail(), password: '' }));
  const [rememberEmail, setRememberEmail] = useState(() => Boolean(readRememberedEmail()));
  const [fieldErrors, setFieldErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showForgot, setShowForgot] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [serverReady, setServerReady] = useState(null);
  const [shakeTick, setShakeTick] = useState(0);

  const todayLabel = useMemo(() => formatTodayVi(), []);

  useEffect(() => {
    if (!authLoading && authUser) navigate('/', { replace: true });
  }, [authLoading, authUser, navigate]);

  useEffect(() => {
    let active = true;
    api
      .get('/health')
      .then(() => active && setServerReady(true))
      .catch(() => active && setServerReady(false));
    prefetchRoute('/');
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (shakeTick > 0 && !reduce && formScope.current) {
      animateForm(formScope.current, { x: [0, -8, 8, -5, 5, -2, 0] }, { duration: 0.36, ease: 'easeInOut' });
    }
  }, [shakeTick, reduce, formScope, animateForm]);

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
      setShakeTick((n) => n + 1);
      return;
    }

    const email = values.email.trim();
    setSubmitting(true);
    try {
      await login(email, values.password);
      try {
        if (rememberEmail) window.localStorage.setItem(REMEMBER_EMAIL_KEY, email);
        else window.localStorage.removeItem(REMEMBER_EMAIL_KEY);
      } catch {
        // Private mode / storage bị chặn: bỏ qua, không chặn đăng nhập.
      }
      await refreshUser();
      navigate(location.state?.from?.pathname || '/', { replace: true });
    } catch (err) {
      const serverFieldErrors = err?.fieldErrors || {};
      if (Object.keys(serverFieldErrors).length > 0) setFieldErrors(serverFieldErrors);
      setFormError(ERROR_MESSAGES[err?.code] || err?.message || 'Đăng nhập thất bại. Vui lòng thử lại.');
      setShakeTick((n) => n + 1);
    } finally {
      setSubmitting(false);
    }
  };

  const status =
    serverReady === true
      ? { dot: 'bg-emerald-500', ring: 'bg-emerald-500/25', label: 'Hệ thống hoạt động' }
      : serverReady === false
        ? { dot: 'bg-amber-500', ring: 'bg-amber-500/25', label: 'Mất kết nối máy chủ' }
        : { dot: 'bg-zinc-300', ring: 'bg-zinc-300/40', label: 'Đang kiểm tra…' };

  const rise = (delay) =>
    reduce
      ? {}
      : {
          initial: { opacity: 0, y: 10 },
          animate: { opacity: 1, y: 0 },
          transition: { duration: 0.4, delay, ease: EASE },
        };

  return (
    <div className="grid min-h-screen grid-cols-1 bg-white font-sans text-[#171918] antialiased lg:grid-cols-12">
      {/* ================= Cột trái: form ================= */}
      <section className="flex min-h-screen flex-col px-6 py-6 sm:px-10 lg:col-span-5 lg:px-12 xl:px-16">
        <header className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <img
              src="/logo.jpg"
              alt="Kora"
              className="h-9 w-9 rounded-xl object-cover ring-1 ring-black/10"
            />
            <div className="leading-tight">
              <div className="text-[15px] font-bold tracking-[-0.02em]">Kora HRM</div>
              <div className="text-[11px] text-[#7A7D7B]">People Operations</div>
            </div>
          </div>
          <div className="flex items-center gap-2 text-xs text-[#6B6E6C]" aria-live="polite">
            <span className="relative flex h-2 w-2">
              {serverReady === true && !reduce && (
                <span className={`absolute inline-flex h-full w-full animate-ping rounded-full ${status.ring}`} />
              )}
              <span className={`relative inline-flex h-2 w-2 rounded-full ${status.dot}`} />
            </span>
            {status.label}
          </div>
        </header>

        <main className="mx-auto flex w-full max-w-[384px] flex-1 flex-col justify-center py-10">
          <motion.p
            {...rise(0.05)}
            className="text-[11.5px] font-semibold uppercase tracking-[0.12em] text-[#0D6E66]"
          >
            Cổng nhân sự nội bộ
          </motion.p>
          <motion.h1 {...rise(0.1)} className="mt-2 text-[30px] font-semibold leading-tight tracking-[-0.035em]">
            Đăng nhập vào Kora
          </motion.h1>
          <motion.p {...rise(0.15)} className="mt-2 text-[14.5px] leading-relaxed text-[#5B5F5D]">
            Sử dụng email công ty để tiếp tục.
          </motion.p>

          <AnimatePresence initial={false}>
            {formError && (
              <motion.div
                key="form-error"
                initial={reduce ? false : { opacity: 0, y: -4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={reduce ? undefined : { opacity: 0, y: -4 }}
                transition={{ duration: 0.18, ease: EASE }}
                className="mt-6"
              >
                <Alert tone="error">{formError}</Alert>
              </motion.div>
            )}
          </AnimatePresence>

          <motion.div {...rise(0.2)} ref={formScope}>
            <form onSubmit={handleSubmit} noValidate className="mt-7 space-y-5">
              <div>
                <label htmlFor="login-email" className="mb-1.5 block text-[13px] font-medium text-[#2A2D2B]">
                  Email công ty
                </label>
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
                  className={`${INPUT_BASE} px-3.5 ${fieldErrors.email ? INPUT_ERR : INPUT_OK}`}
                />
                <FieldError id="login-email-error" message={fieldErrors.email} reduce={reduce} />
              </div>

              <div>
                <div className="mb-1.5 flex items-center justify-between">
                  <label htmlFor="login-password" className="text-[13px] font-medium text-[#2A2D2B]">
                    Mật khẩu
                  </label>
                  <button
                    type="button"
                    onClick={() => setShowForgot((v) => !v)}
                    className="rounded text-[12.5px] font-medium text-[#0D6E66] hover:text-[#0A544E] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0D6E66]/30"
                  >
                    Quên mật khẩu?
                  </button>
                </div>
                <div className="relative">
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
                    className={`${INPUT_BASE} pl-3.5 pr-11 ${fieldErrors.password ? INPUT_ERR : INPUT_OK}`}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute right-2 top-1/2 -translate-y-1/2 rounded-lg p-1.5 text-[#8A8D8B] transition-colors hover:bg-[#F4F2EC] hover:text-[#171918]"
                    tabIndex={-1}
                    aria-label={showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
                  >
                    {showPassword ? <IconEyeOff size={17} /> : <IconEye size={17} />}
                  </button>
                </div>
                <FieldError id="login-password-error" message={fieldErrors.password} reduce={reduce} />
                <AnimatePresence initial={false}>
                  {showForgot && (
                    <motion.p
                      key="forgot"
                      initial={reduce ? false : { opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: 'auto' }}
                      exit={reduce ? undefined : { opacity: 0, height: 0 }}
                      transition={{ duration: 0.2, ease: EASE }}
                      className="overflow-hidden"
                    >
                      <span className="mt-2 block rounded-lg bg-[#F4F2EC] px-3 py-2 text-xs leading-relaxed text-[#4A4E4C]">
                        Vì lý do bảo mật, mật khẩu chỉ được đặt lại bởi phòng Nhân sự (HR) hoặc quản trị viên hệ thống.
                      </span>
                    </motion.p>
                  )}
                </AnimatePresence>
              </div>

              <label className="flex cursor-pointer select-none items-center gap-2.5 text-[13px] text-[#4A4E4C]">
                <input
                  type="checkbox"
                  checked={rememberEmail}
                  onChange={(e) => setRememberEmail(e.target.checked)}
                  disabled={submitting}
                  className="h-4 w-4 rounded border-[#DAD7CE] accent-[#0D6E66]"
                />
                Ghi nhớ email trên thiết bị này
              </label>

              <Button
                type="submit"
                variant="primary"
                size="lg"
                loading={submitting}
                className="group h-11 w-full rounded-xl !bg-[#0D6E66] text-[14px] font-semibold !text-white shadow-[0_1px_2px_rgba(13,110,102,0.25),inset_0_1px_0_rgba(255,255,255,0.12)] hover:!bg-[#0A5A53]"
              >
                {submitting ? (
                  'Đang xác thực…'
                ) : (
                  <>
                    <span>Đăng nhập</span>
                    <ArrowRight className="h-4 w-4 transition-transform duration-200 group-hover:translate-x-1" />
                  </>
                )}
              </Button>
            </form>
          </motion.div>

          <motion.div
            {...rise(0.28)}
            className="mt-8 flex items-start gap-3 rounded-xl border border-[#ECEAE3] bg-[#FAFAF7] px-4 py-3"
          >
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#0D6E66]" />
            <p className="text-xs leading-relaxed text-[#5B5F5D]">
              Phiên đăng nhập được bảo vệ bằng JWT. Quyền truy cập dữ liệu được phân theo vai trò: Nhân viên, Quản lý, HR và Quản trị.
            </p>
          </motion.div>
        </main>

        <footer className="flex items-center justify-between gap-4 text-xs text-[#8A8D8B]">
          <span>© 2026 Kora People Operations</span>
          <span>Phiên bản Enterprise</span>
        </footer>
      </section>

      {/* ================= Cột phải: xem trước sản phẩm ================= */}
      <aside className="hidden h-screen p-3.5 lg:sticky lg:top-0 lg:col-span-7 lg:flex xl:p-4">
        <LoginShowcase todayLabel={todayLabel} />
      </aside>
    </div>
  );
}
