/** SQLite returns UTC times without a zone. Browsers would read those as local time. */
export function parseDate(value: string) {
  return new Date(/(Z|[+-]\d\d:?\d\d)$/.test(value) ? value : `${value}Z`);
}

export function relativeTime(value?: string | null) {
  if (!value) return 'never';
  const seconds = Math.round((Date.now() - parseDate(value).getTime()) / 1000);
  if (Number.isNaN(seconds)) return 'unknown';
  if (seconds < 60) return seconds < 10 ? 'just now' : `${seconds}s ago`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  return hours < 24 ? `${hours}h ago` : `${Math.round(hours / 24)}d ago`;
}

export function fullTime(value?: string | null) {
  return value ? parseDate(value).toLocaleString() : 'Unknown';
}

export function duration(from: string, to?: string | null) {
  const end = to ? parseDate(to).getTime() : Date.now();
  const minutes = Math.max(0, Math.round((end - parseDate(from).getTime()) / 60000));
  if (minutes < 1) return 'under 1m';
  if (minutes < 60) return `${minutes}m`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
  return `${Math.floor(minutes / 1440)}d ${Math.floor((minutes % 1440) / 60)}h`;
}

export function formatPercent(value: number) {
  return `${Math.round(value)}%`;
}

export function formatRate(bytesPerSecond: number) {
  const units = ['B/s', 'KB/s', 'MB/s', 'GB/s'];
  let value = bytesPerSecond;
  let unit = 0;
  while (value >= 1000 && unit < units.length - 1) {
    value /= 1000;
    unit += 1;
  }
  return `${value >= 10 || unit === 0 ? Math.round(value) : value.toFixed(1)} ${units[unit]}`;
}

export function plural(count: number, noun: string) {
  return `${count} ${noun}${count === 1 ? '' : 's'}`;
}

export function errorMessage(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}

/** Summaries look like "api risk is warning (65/100): reason; reason". */
export function reportReasons(summary: string) {
  return summary.replace(/^.*?\/100\): /, '').split('; ');
}

export function downloadText(filename: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
