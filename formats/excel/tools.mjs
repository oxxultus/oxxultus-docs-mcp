import { z } from 'zod'
export function excelTools({ path, output }) {
  const source = { ...output, path, source_sha256: z.string().optional() }
  return {
    add_formula: [
      'Add an aggregate Excel formula to an empty cell. The result is evaluated when opened, not guessed.',
      z.strictObject({
        ...source,
        sheet: z.string().optional(),
        cell: z.string().regex(/^[A-Z]{1,3}[1-9][0-9]{0,6}$/),
        range: z.string().regex(/^[A-Z]{1,3}[1-9][0-9]{0,6}:[A-Z]{1,3}[1-9][0-9]{0,6}$/),
        operation: z.enum(['SUM', 'AVERAGE', 'MIN', 'MAX', 'COUNT', 'COUNTA']),
      }),
    ],
  }
}
