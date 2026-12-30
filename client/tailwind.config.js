/** Tailwind CSS — Web HRM AI design system v4 (bám shadcn-admin × Untitled UI).
 * Bảng màu + font + shadow + animation dùng chung toàn hệ thống.
 * Mọi trang KHÔNG tự chế màu ngoài bảng này (trừ màu trạng thái ngữ nghĩa).
 * Đồng bộ với src/styles/tokens.css — sửa màu phải sửa cả hai nơi.
 * v4: KHÔNG gradient, KHÔNG shadow nổi — thẻ chỉ border gray-200 + shadow-card siêu nhẹ.
 */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        // Thang xám Untitled UI (ghi đè thang gray mặc định của Tailwind)
        gray: {
          25: '#FCFCFD', 50: '#F9FAFB', 100: '#F2F4F7', 200: '#EAECF0',
          300: '#D0D5DD', 400: '#98A2B3', 500: '#667085', 600: '#475467',
          700: '#344054', 800: '#1D2939', 900: '#101828', 950: '#0C111D',
        },
        // Màu thương hiệu chính — Deep Forest Teal (đồng bộ toàn hệ thống Kora)
        brand: {
          50: '#F0FDFA', 100: '#CCFBF1', 200: '#99F6E4', 300: '#5EEAD4',
          400: '#2DD4BF', 500: '#14B8A6', 600: '#0F766E', 700: '#115E59',
          800: '#134E4A', 900: '#042F2E', 950: '#022C22',
        },
        // Navy — v4 CHỈ còn dùng cho chữ/phụ, KHÔNG dùng làm nền sidebar/hero nữa.
        // Giữ token để không vỡ class cũ; không xoá.
        navy: {
          700: '#27272A', 800: '#18181B', 900: '#09090B', 950: '#09090B',
        },
        ink: '#18181B',
        // Amber cảnh báo / chờ duyệt (dùng tiết kiệm, đúng ngữ nghĩa)
        signal: '#D97706',
        // Màu nhấn phụ (teal) cho AI / trạng thái tích cực
        accent: {
          50: '#F0FDFA', 100: '#CCFBF1', 300: '#5EEAD4', 400: '#2DD4BF',
          500: '#14B8A6', 600: '#0F766E', 700: '#115E59',
        },
        // Semantic tokens mapped to CSS variables (Light + Dark)
        canvas: 'var(--bg-canvas)',
        surface: 'var(--bg-surface)',
        subtle: 'var(--bg-subtle)',
      },
      fontFamily: {
        sans: ['"Inter Variable"', 'Inter', 'system-ui', '-apple-system', '"Segoe UI"', 'Roboto', 'sans-serif'],
        // v4: Inter cho MỌI thứ (bỏ Be Vietnam Pro) — font-display ánh xạ về Inter
        display: ['"Inter Variable"', 'Inter', 'system-ui', '-apple-system', '"Segoe UI"', 'Roboto', 'sans-serif'],
      },
      boxShadow: {
        // Thẻ doanh nghiệp: chiều sâu tinh tế, sạch sẽ
        card: '0 1px 2px rgba(15,23,42,.04), 0 4px 12px -2px rgba(15,23,42,.04)',
        lift: '0 10px 24px -6px rgba(15,23,42,.10), 0 4px 8px -4px rgba(15,23,42,.06)',
        pop: '0 20px 38px -10px rgba(15,23,42,.18)',
        glow: '0 4px 14px -2px rgba(15,118,110,.22)',
      },
      borderRadius: {
        xl2: '1.25rem',
      },
      keyframes: {
        'fade-up': {
          '0%': { opacity: '0', transform: 'translateY(10px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'fade-in': {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        'scale-in': {
          '0%': { opacity: '0', transform: 'scale(.96) translateY(6px)' },
          '100%': { opacity: '1', transform: 'scale(1) translateY(0)' },
        },
        'slide-in': {
          '0%': { opacity: '0', transform: 'translateX(16px)' },
          '100%': { opacity: '1', transform: 'translateX(0)' },
        },
        shimmer: {
          '0%': { backgroundPosition: '-400px 0' },
          '100%': { backgroundPosition: '400px 0' },
        },
        'pulse-soft': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '.45' },
        },
      },
      animation: {
        'fade-up': 'fade-up .18s cubic-bezier(.22,1,.36,1) both',
        'fade-in': 'fade-in .16s ease both',
        'scale-in': 'scale-in .18s cubic-bezier(.22,1,.36,1) both',
        'slide-in': 'slide-in .2s cubic-bezier(.22,1,.36,1) both',
        shimmer: 'shimmer 1.4s linear infinite',
        'pulse-soft': 'pulse-soft 1.6s ease-in-out infinite',
      },
      transitionTimingFunction: {
        spring: 'cubic-bezier(.21,.9,.35,1)',
      },
    },
  },
  plugins: [],
};
