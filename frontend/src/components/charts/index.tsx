export function linePoints(values: number[], width: number, height: number) {
  const max = Math.max(...values, 1);
  const stepX = width / Math.max(values.length - 1, 1);
  return values
    .map((value, index) => {
      const x = index * stepX;
      const y = height - (value / max) * (height - 4) - 2;
      return `${x},${y}`;
    })
    .join(' ');
}

export function Sparkline({ values }: { values: number[] }) {
  return (
    <svg viewBox="0 0 100 28" className="mt-3 h-8 w-full">
      <polyline fill="none" stroke="rgba(255,255,255,0.35)" strokeWidth="1.4" points={linePoints(values, 100, 28)} />
    </svg>
  );
}

export type DonutSegment = {
  label: string;
  value: number;
  color: string;
};

export function DonutChart({
  total,
  label,
  segments = [],
}: {
  total: number;
  label?: string;
  segments?: DonutSegment[];
}) {
  const activeSegments = segments.filter((segment) => segment.value > 0);
  const segmentTotal = activeSegments.reduce((sum, segment) => sum + segment.value, 0);
  const stops = activeSegments
    .reduce<{ items: string[]; cursor: number }>(
      (accumulator, segment) => {
        const start = accumulator.cursor;
        const end = start + (segment.value / segmentTotal) * 100;
        return {
          cursor: end,
          items: [...accumulator.items, `${segment.color} ${start}% ${end}%`],
        };
      },
      { items: [], cursor: 0 },
    )
    .items;
  const background = stops.length
    ? `conic-gradient(from 90deg, ${stops.join(', ')})`
    : 'conic-gradient(from 90deg, rgba(148, 163, 184, 0.25) 0 100%)';

  return (
    <div className="flex flex-col items-center gap-4">
      <div className="relative h-44 w-44 rounded-full" style={{ background }}>
        <div className="absolute inset-4 flex flex-col items-center justify-center rounded-full bg-[#0b1224] text-center">
          <div className="text-4xl font-black">{total}</div>
          <div className="text-sm text-white/55">{label ?? 'Total'}</div>
        </div>
      </div>
      {activeSegments.length ? (
        <div className="flex flex-wrap justify-center gap-2 text-xs text-white/65">
          {activeSegments.map((segment) => (
            <span key={segment.label} className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1">
              <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: segment.color }} />
              {segment.label} ({segment.value})
            </span>
          ))}
        </div>
      ) : (
        <div className="text-xs text-white/45">No service status data yet.</div>
      )}
    </div>
  );
}
