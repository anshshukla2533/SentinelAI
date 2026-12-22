import { describe, expect, it } from 'vitest';
import { duration, formatRate, parseDate, relativeTime, reportReasons } from './format';

describe('format', () => {
  it('reads times without a zone as UTC', () => {
    expect(parseDate('2026-01-02T03:04:05').toISOString()).toBe('2026-01-02T03:04:05.000Z');
    expect(parseDate('2026-01-02T03:04:05+05:30').toISOString()).toBe('2026-01-01T21:34:05.000Z');
  });

  it('describes missing and recent times', () => {
    expect(relativeTime(null)).toBe('never');
    expect(relativeTime('nonsense')).toBe('unknown');
    expect(relativeTime(new Date(Date.now() - 5 * 60000).toISOString())).toBe('5m ago');
  });

  it('formats durations and traffic', () => {
    expect(duration('2026-01-01T00:00:00Z', '2026-01-01T02:05:00Z')).toBe('2h 5m');
    expect(duration('2026-01-01T00:00:00Z', '2026-01-03T03:00:00Z')).toBe('2d 3h');
    expect(formatRate(999)).toBe('999 B/s');
    expect(formatRate(1500)).toBe('1.5 KB/s');
  });

  it('splits a risk summary into reasons', () => {
    expect(reportReasons('api risk is warning (65/100): CPU is high at 93% (limit 90%); Disk is rising')).toEqual([
      'CPU is high at 93% (limit 90%)',
      'Disk is rising',
    ]);
  });
});
