import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';

export type ChartPoint = { time: number; values: (number | null)[] };

const HEIGHT = 190;
const PAD = { top: 10, right: 12, bottom: 24, left: 58 };
const STROKES = ['rgb(var(--series-1))', 'rgb(var(--series-2))'];

function niceMax(value: number) {
  if (value <= 0) return 1;
  const power = 10 ** Math.floor(Math.log10(value));
  return ([1, 2, 5, 10].find((step) => step * power >= value) ?? 10) * power;
}

function timeLabel(time: number, span: number) {
  return new Date(time).toLocaleString(undefined, span > 172800000
    ? { month: 'short', day: 'numeric' }
    : { hour: 'numeric', minute: '2-digit' });
}

/** Samples with a gap on both sides have no line, so they are drawn as dots. */
function lonePoints(points: ChartPoint[], index: number, maxGap: number) {
  const joins = (a?: ChartPoint, b?: ChartPoint) =>
    a !== undefined && b !== undefined && a.values[index] !== null && b.values[index] !== null && b.time - a.time <= maxGap;
  return points.filter((point, i) => point.values[index] !== null && !joins(points[i - 1], point) && !joins(point, points[i + 1]));
}

/** Lines break where telemetry is missing; a gap is information, so it is never bridged. */
function linePath(points: ChartPoint[], index: number, x: (time: number) => number, y: (value: number) => number, maxGap: number) {
  let path = '';
  let previous: number | null = null;
  for (const point of points) {
    const value = point.values[index];
    if (value === null) {
      previous = null;
      continue;
    }
    const joined = previous !== null && point.time - previous <= maxGap;
    path += `${joined ? 'L' : 'M'}${x(point.time).toFixed(1)},${y(value).toFixed(1)}`;
    previous = point.time;
  }
  return path;
}

export function LineChart({ title, series, points, start, end, bucketMs, format, percent, dimmed, plain }: {
  title: string;
  series: string[];
  points: ChartPoint[];
  start: number;
  end: number;
  bucketMs: number;
  format: (value: number) => string;
  /** Fix the scale to 0-100 so charts compare fairly. */
  percent?: boolean;
  dimmed?: boolean;
  /** Without a frame, for use inside a panel. */
  plain?: boolean;
}) {
  const frameRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  const [hovered, setHovered] = useState<number | null>(null);

  useEffect(() => {
    const frame = frameRef.current;
    if (!frame) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(240, entry.contentRect.width)));
    observer.observe(frame);
    return () => observer.disconnect();
  }, []);

  const numbers = points.flatMap((point) => point.values.filter((value): value is number => value !== null));
  const max = percent ? 100 : niceMax(Math.max(0, ...numbers));
  const span = Math.max(end - start, 1);
  const x = (time: number) => PAD.left + ((time - start) / span) * (width - PAD.left - PAD.right);
  const y = (value: number) => HEIGHT - PAD.bottom - (value / max) * (HEIGHT - PAD.top - PAD.bottom);
  const tickCount = width < 420 ? 3 : 5;
  const ticks = Array.from({ length: tickCount }, (_, index) => start + (span * index) / (tickCount - 1));
  const active = hovered === null ? null : points[Math.min(hovered, points.length - 1)] ?? null;
  const last = points[points.length - 1];
  const show = (value: number | null) => (value === null ? 'No data' : format(value));

  const onMove = (event: PointerEvent<SVGSVGElement>) => {
    const pointer = event.clientX - event.currentTarget.getBoundingClientRect().left;
    let best = 0;
    points.forEach((point, index) => {
      if (Math.abs(x(point.time) - pointer) < Math.abs(x(points[best].time) - pointer)) best = index;
    });
    setHovered(best);
  };

  const onKeyDown = (event: KeyboardEvent) => {
    const step = event.key === 'ArrowLeft' ? -1 : event.key === 'ArrowRight' ? 1 : 0;
    if (!step) return;
    event.preventDefault();
    setHovered((current) => Math.min(points.length - 1, Math.max(0, (current ?? points.length - 1) + step)));
  };

  return (
    <figure className={`${plain ? '' : 'panel p-4'} min-w-0 transition-opacity ${dimmed ? 'opacity-60' : ''}`}>
      <figcaption className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="font-semibold">{title}</span>
        <span className="flex gap-4 text-[0.8125rem] text-muted">
          {series.map((name, index) => (
            <span key={name} className="inline-flex items-center gap-1.5">
              <span className="h-0.5 w-4 rounded" style={{ background: STROKES[index] }} />
              {name}
            </span>
          ))}
        </span>
      </figcaption>
      <div ref={frameRef} className="relative">
        {numbers.length === 0 ? (
          <div className="flex items-center justify-center text-sm text-muted" style={{ height: HEIGHT }}>
            No samples in this time range.
          </div>
        ) : (
          <>
            <svg
              width={width}
              height={HEIGHT}
              className="block max-w-full touch-pan-y"
              role="img"
              tabIndex={0}
              aria-label={`${title}. Latest: ${series.map((name, index) => `${name} ${show(last.values[index])}`).join(', ')}. Use arrow keys to read values.`}
              onPointerMove={onMove}
              onPointerLeave={() => setHovered(null)}
              onKeyDown={onKeyDown}
              onBlur={() => setHovered(null)}
            >
              {[0, max / 2, max].map((value) => (
                <g key={value}>
                  <line x1={PAD.left} x2={width - PAD.right} y1={y(value)} y2={y(value)} stroke="rgb(var(--line))" />
                  <text x={PAD.left - 8} y={y(value) + 4} textAnchor="end" fontSize="12" fill="rgb(var(--muted))">{format(value)}</text>
                </g>
              ))}
              {ticks.map((time, index) => (
                <text key={time} x={x(time)} y={HEIGHT - 6} fontSize="12" fill="rgb(var(--muted))" textAnchor={index === 0 ? 'start' : index === ticks.length - 1 ? 'end' : 'middle'}>
                  {timeLabel(time, span)}
                </text>
              ))}
              {series.map((name, index) => (
                <path key={name} d={linePath(points, index, x, y, bucketMs * 1.6)} fill="none" stroke={STROKES[index]} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
              ))}
              {series.flatMap((name, index) => lonePoints(points, index, bucketMs * 1.6).map((point) => (
                <circle key={`${name}-${point.time}`} cx={x(point.time)} cy={y(point.values[index]!)} r="3" fill={STROKES[index]} />
              )))}
              {active ? (
                <g>
                  <line x1={x(active.time)} x2={x(active.time)} y1={PAD.top} y2={HEIGHT - PAD.bottom} stroke="rgb(var(--muted))" />
                  {active.values.map((value, index) => value === null ? null : (
                    <circle key={series[index]} cx={x(active.time)} cy={y(value)} r="4" fill={STROKES[index]} stroke="rgb(var(--panel))" strokeWidth="2" />
                  ))}
                </g>
              ) : null}
            </svg>
            {active ? (
              <div
                className="pointer-events-none absolute top-0 z-10 rounded-md border border-line bg-panel px-3 py-2 text-[0.8125rem] shadow-lg"
                style={x(active.time) > width / 2 ? { right: width - x(active.time) + 10 } : { left: x(active.time) + 10 }}
              >
                <div className="text-muted">{new Date(active.time).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}</div>
                {series.map((name, index) => (
                  <div key={name} className="mt-1 flex items-center gap-2 whitespace-nowrap">
                    <span className="h-0.5 w-3" style={{ background: STROKES[index] }} />
                    <strong>{show(active.values[index])}</strong>
                    <span className="text-muted">{name}</span>
                  </div>
                ))}
              </div>
            ) : null}
          </>
        )}
      </div>
      {numbers.length ? (
        <details className="mt-2 text-[0.8125rem]">
          <summary className="w-fit cursor-pointer text-muted hover:text-ink">View as table</summary>
          <div className="mt-2 max-h-56 overflow-auto rounded border border-line">
            <table className="data-table">
              <thead><tr><th>Time</th>{series.map((name) => <th key={name}>{name}</th>)}</tr></thead>
              <tbody>
                {[...points].reverse().map((point) => (
                  <tr key={point.time}>
                    <td>{new Date(point.time).toLocaleString()}</td>
                    {point.values.map((value, index) => <td key={series[index]}>{show(value)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ) : null}
    </figure>
  );
}
