import { describe, expect, it } from 'vitest';
import { formatShowingRange } from './formatters';

describe('formatShowingRange', () => {
  it('shows 0-0 when there are no results', () => {
    expect(formatShowingRange(0, 50, 0)).toBe('0-0');
  });

  it('shows the first page range', () => {
    expect(formatShowingRange(0, 50, 1008)).toBe('1-50');
  });

  it('caps the last page at the total', () => {
    expect(formatShowingRange(20, 50, 1008)).toBe('1001-1008');
  });

  it('shows a single result as 1-1', () => {
    expect(formatShowingRange(0, 50, 1)).toBe('1-1');
  });
});
