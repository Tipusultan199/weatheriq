import { describe, expect, it } from 'vitest'
import { csv } from './csv'
import {
  axis,
  compact,
  date,
  fieldValue,
  fmt,
  listing,
  localDay,
  month,
  monthShort,
  pct,
  plural,
  points,
  usd,
} from './format'
import fixture from './parity.json'

describe('formats', () => {
  it.each(fixture.text.usd as [number, string, string][])('writes %d like the reports', (v, plain, signed) => {
    expect([usd(v), usd(v, true)]).toEqual([plain, signed])
  })
  it.each(fixture.text.pct as [number, string, string, string][])(
    'writes the share %d like the reports',
    (v, plain, signed, pts) => {
      expect([pct(v), pct(v, 1, true), points(v)].map((x) => x.replace(/^\+?0\.0/, '0.0'))).toEqual(
        [plain, signed, pts].map((x) => x.replace(/^[+-]?0\.0/, '0.0')),
      )
    },
  )
  it('shows a dash for missing values', () => {
    expect([usd(null), pct(undefined), fmt(null, 'num'), fmt('', 'text'), usd(Number.NaN)]).toEqual([
      '–',
      '–',
      '–',
      '–',
      '–',
    ])
  })
  it('writes dates and months', () => {
    expect([month('2026-11-01'), monthShort('2026-11-01'), date('2026-01-22')]).toEqual([
      'Nov 2026',
      'Nov ’26',
      'Jan 22, 2026',
    ])
  })
  it('uses the calendar day of the reader', () => {
    expect([localDay(new Date(2026, 0, 5, 23, 59)), localDay(new Date(2026, 11, 31))]).toEqual([
      '2026-01-05',
      '2026-12-31',
    ])
  })
  it('keeps axis labels short', () => {
    expect([compact(12_345_678, true), compact(-20_000), axis('pct')(0.125), axis('usd')(2_500_000)]).toEqual([
      '$12.3M',
      '-20K',
      '12.5%',
      '$2.5M',
    ])
  })
  it('uses the right plural and list form', () => {
    expect([
      plural(1, 'product'),
      plural(1200, 'product'),
      listing([]),
      listing(['A']),
      listing(['A', 'B', 'C']),
    ]).toEqual(['1 product', '1,200 products', 'none', 'A', 'A, B and C'])
  })
  it('shows field values with their unit', () => {
    expect([
      fieldValue('length_value', '100.0'),
      fieldValue('price_usd', '12.50'),
      fieldValue('warranty', null),
    ]).toEqual(['100 ft', '$12.50', 'Empty'])
  })
})

describe('CSV download', () => {
  const columns = [
    { key: 'a', label: 'Name' },
    { key: 'b', label: 'Value' },
  ]
  it('quotes commas and quotation marks', () => {
    expect(
      csv(columns, [
        { a: 'Tape, 3 in', b: 5 },
        { a: 'He said "yes"', b: null },
      ]),
    ).toBe('Name,Value\r\n"Tape, 3 in",5\r\n"He said ""yes""",')
  })
  it('stops text from running as a formula in Excel but keeps negative numbers', () => {
    expect(csv(columns, [{ a: '=1+1', b: -5 }])).toBe("Name,Value\r\n'=1+1,-5")
  })
})
