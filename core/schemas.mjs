import { z } from 'zod'
import { isLocalPath } from '../platform.mjs'
const path = z
  .string()
  .refine((p) => isLocalPath(p), 'Use a local absolute path')
  .describe('Absolute local file path')
const range = {
  path,
  sheet: z.string().optional(),
  range: z.string().optional().describe('XLSX range, e.g. A1:D12'),
  formulas: z.boolean().optional(),
}
const cell = z.union([z.string(), z.number(), z.boolean(), z.null()])
const data = z
  .union([
    z.array(z.array(cell)).min(1),
    z.array(z.record(z.string(), cell)).min(1),
    z.strictObject(range),
  ])
  .describe(
    'Table with a header row, records, or local XLSX/CSV/TSV/JSON source. Use cached Excel values unless formulas requested.',
  )
const page = {
  offset: z.number().int().nonnegative().optional(),
  limit: z.number().int().min(1).max(500).optional(),
}
const output = {
  output: path,
  expected_sha256: z
    .string()
    .regex(/^[0-9a-f]{64}$/)
    .optional()
    .describe(
      'Required only to replace a working output created in this session. Use latest returned SHA-256.',
    ),
}
export const common = { path, output, page, cell, data, range }
