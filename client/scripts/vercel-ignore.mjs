// Vercel Ignored Build Step: exit 0 = bỏ qua build, exit 1 = build.
// Chỉ build web khi thư mục client/ (cwd khi Vercel chạy lệnh này) có thay
// đổi kể từ bản deploy thành công gần nhất. Mọi trường hợp không chắc chắn
// (thiếu SHA trước, clone nông không có commit cũ) đều build cho chắc.
import { spawnSync } from 'node:child_process';

const previous = process.env.VERCEL_GIT_PREVIOUS_SHA;
if (!previous) {
  console.log('Không có VERCEL_GIT_PREVIOUS_SHA — build.');
  process.exit(1);
}

const diff = spawnSync('git', ['diff', '--quiet', previous, 'HEAD', '--', '.'], {
  stdio: 'inherit',
});

if (diff.status === 0) {
  console.log('client/ không đổi kể từ bản deploy trước — bỏ qua build web.');
  process.exit(0);
}

console.log('client/ có thay đổi (hoặc không so sánh được) — build.');
process.exit(1);
