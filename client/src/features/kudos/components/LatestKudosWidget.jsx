import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Badge, Card, CardHeader, Skeleton } from '../../../components/ui';
import { getKudos } from '../services';
import { badgeMeta } from '../pages/KudosPage.jsx';
import { formatDateTime, initials } from '../../../lib/format';

export default function LatestKudosWidget({ embedded = false }) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['engagement', 'kudos-latest'],
    queryFn: () => getKudos({ limit: 4 }),
    staleTime: 60_000,
    retry: 1,
  });

  if (isError) {
    return embedded ? (
      <p className="px-4 py-6 text-center text-xs text-zinc-400">Không tải được dữ liệu vinh danh.</p>
    ) : null;
  }

  const items = data?.items || [];

  const body = isLoading ? (
    <div className="space-y-2.5 px-4 py-3" aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <Skeleton key={i} className="h-9 w-full rounded-lg" />
      ))}
    </div>
  ) : items.length > 0 ? (
    <ul className="nice-scroll max-h-[212px] divide-y divide-zinc-100 overflow-y-auto">
      {items.map((kudo) => {
        const meta = badgeMeta(kudo.badge);
        return (
          <li key={kudo.id} className="flex items-start gap-2.5 px-4 py-2.5">
            <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-teal-50 text-[11px] font-semibold text-teal-800 ring-1 ring-inset ring-teal-200/70">
              {initials(kudo.to_name || '?')}
            </span>
            <span className="min-w-0 flex-1">
              <span className="flex flex-wrap items-center gap-1.5">
                <span className="truncate text-xs font-semibold text-zinc-900">
                  {kudo.to_name}
                </span>
                <Badge tone={meta.tone} dot>
                  {kudo.badge_label || meta.label}
                </Badge>
              </span>
              <span className="mt-0.5 block truncate text-[12px] text-zinc-600">
                {kudo.message}
              </span>
              <span className="mt-0.5 block text-[11px] text-zinc-400">
                {kudo.from_name ? `Từ ${kudo.from_name} · ` : ''}
                {kudo.created_at ? formatDateTime(kudo.created_at) : ''}
              </span>
            </span>
          </li>
        );
      })}
    </ul>
  ) : (
    <p className="px-4 py-6 text-center text-xs text-zinc-400">
      Chưa có kudos nào. Hãy gửi lời ghi nhận đầu tiên cho đồng nghiệp.
    </p>
  );

  if (embedded) return body;

  return (
    <section className="mt-4">
      <Card>
        <CardHeader
          title="Vinh danh mới nhất"
          subtitle="Lời ghi nhận đồng nghiệp gửi nhau gần đây"
          actions={
            <Link
              to="/kudos"
              className="text-xs font-medium text-teal-700 transition-colors hover:text-teal-800"
            >
              Xem tường vinh danh →
            </Link>
          }
        />
        {body}
      </Card>
    </section>
  );
}
