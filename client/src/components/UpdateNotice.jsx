import { useEffect, useRef, useState } from 'react';

// Thông báo bản web mới theo kiểu "nhẹ": build nhúng __BUILD_ID__ (commit),
// mỗi 15 phút (và khi quay lại tab) so với /version.json của bản đang phục vụ.
// Khác nhau -> toast nhỏ góc màn hình, KHÔNG tự tải lại (tránh mất form đang
// nhập dở). Bấm "Để sau" thì ghi nhớ buildId đó, không nhắc lại nữa.
const DISMISSED_KEY = 'kora-dismissed-build';
const POLL_MS = 60 * 60 * 1000;

export default function UpdateNotice() {
  const [newBuild, setNewBuild] = useState(null);
  const checking = useRef(false);

  useEffect(() => {
    if (__BUILD_ID__ === 'dev') return undefined;

    let cancelled = false;
    const check = async () => {
      if (checking.current || document.visibilityState === 'hidden') return;
      checking.current = true;
      try {
        const res = await fetch('/version.json', { cache: 'no-store' });
        if (!res.ok) return;
        const data = await res.json();
        if (cancelled || !data?.buildId || data.buildId === __BUILD_ID__) return;
        if (window.localStorage.getItem(DISMISSED_KEY) === data.buildId) return;
        setNewBuild(data.buildId);
      } catch {
        // Mất mạng / chưa có version.json: im lặng, lần poll sau thử lại.
      } finally {
        checking.current = false;
      }
    };

    const timer = window.setInterval(check, POLL_MS);
    const onVisible = () => {
      if (document.visibilityState === 'visible') check();
    };
    document.addEventListener('visibilitychange', onVisible);
    // Kiểm tra lần đầu sau 30s để không tranh tài nguyên lúc app vừa mở.
    const first = window.setTimeout(check, 30 * 1000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      window.clearTimeout(first);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, []);

  if (!newBuild) return null;

  const dismiss = () => {
    window.localStorage.setItem(DISMISSED_KEY, newBuild);
    setNewBuild(null);
  };

  return (
    <div
      role="status"
      className="fixed bottom-4 left-4 z-[110] flex w-[min(92vw,340px)] items-center gap-3 rounded-2xl bg-[#18181B] px-4 py-3 text-white shadow-xl"
    >
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold">Có bản cập nhật mới</p>
        <p className="text-xs text-white/70">Tải lại để dùng bản mới nhất.</p>
      </div>
      <button
        type="button"
        onClick={() => window.location.reload()}
        className="shrink-0 rounded-full bg-[#0F766E] px-3 py-1.5 text-sm font-medium text-white hover:bg-[#0B5F58]"
      >
        Tải lại
      </button>
      <button
        type="button"
        onClick={dismiss}
        className="shrink-0 rounded-full px-2 py-1.5 text-sm text-white/70 hover:text-white"
      >
        Để sau
      </button>
    </div>
  );
}
