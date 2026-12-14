import { z } from 'zod'
const index = z.number().int().positive()
const nonempty = z.string().min(1).max(2048)
const sha = z.string().regex(/^[a-f0-9]{64}$/)
export function pdfTools({ path, output, page }) {
  const read = (desc, fields = {}) => [desc, z.strictObject({ path, ...fields }), true]
  const write = (desc, fields = {}) => [
    desc,
    z.strictObject({ path, ...output, source_sha256: sha.optional(), ...fields }),
  ]
  const slice = { page: index.optional(), count: index.max(40).optional() }
  const fields = z.record(z.string(), z.string())
  const pages = z.array(z.number().int().min(1)).min(1).max(1500)
  return {
    get_pdf_info: [
      'Read PDF metadata, page sizes and standard form field names.',
      z.strictObject({ path }),
      true,
    ],
    assemble_pdf: [
      'Merge, split, reorder and rotate PDFs. Specify ordered sources with optional 1-based page lists. For a split supply one source and the pages for this output.',
      z.strictObject({
        ...output,
        sources: z
          .array(
            z.strictObject({
              path,
              pages: pages.optional(),
              rotate: z.union([z.literal(90), z.literal(180), z.literal(270)]).optional(),
            }),
          )
          .min(1)
          .max(80),
        metadata: z
          .strictObject({
            title: z.string().optional(),
            author: z.string().optional(),
            subject: z.string().optional(),
          })
          .optional(),
      }),
    ],
    fill_pdf: [
      'Populate existing unsigned PDF AcroForm fields on a copy. Inspect field names with get_pdf_info first. Does not apply a signature.',
      z.strictObject({ path, ...output, fields: z.record(z.string(), z.string()) }),
    ],
    list_pdfs: read('List PDF files in one local directory. Never recursive.', page),
    read_pdf_layout: read(
      'Read PDF word bounds, text or images summary per page, flags, lines, and page geometry. Units are top-left points. Up to 40 pages.',
      { ...slice, words: z.boolean().optional() },
    ),
    search_pdf_text: read('Literal PDF text search with page-numbered snippets and offsets.', {
      query: nonempty,
      case_sensitive: z.boolean().optional(),
      ...slice,
    }),
    inspect_pdf_accessibility: read(
      'Inspect structural PDF accessibility signals. Does not certify compliance.',
    ),
    compare_pdfs: read(
      'Compare PDF page text, size and rasterized appearance. Optional crops are returned as normalized changed bounds.',
      { other: path, ...slice },
    ),
    get_pdf_identity: read(
      'Read local PDF SHA-256, path and byte count without opening its encrypted contents.',
    ),
    read_pdf_fields: read('List form field names, types, values and required flags.'),
    save_profile: write(
      'Save a local JSON profile of AcroForm values from a PDF. Treat as sensitive plain text.',
      { fields: fields.optional() },
    ),
    load_profile: read('Load values from a local JSON profile explicitly selected by the user.'),
    list_profiles: read('List saved form profiles in a local directory.', page),
    fill_with_profile: write(
      'Fill an unsigned PDF using an explicit profile file and optional overrides.',
      { profile: path, fields: fields.optional() },
    ),
    set_pdf_metadata: write(
      'Set title, subject, author and keywords on an unsigned PDF copy. Writes Info dictionary only.',
      {
        metadata: z.strictObject({
          title: z.string().optional(),
          subject: z.string().optional(),
          author: z.string().optional(),
          keywords: z.string().optional(),
        }),
      },
    ),
    split_pdf: write(
      'Write a single ZIP of PDF ranges or equal-sized intervals, only for unsigned PDFs.',
      {
        interval: index.optional(),
        groups: z.array(z.array(index).nonempty().max(1500)).nonempty().max(200).optional(),
      },
    ),
    verify_table_proposal: read(
      'Re-extract a ruled PDF table and check proposed values against source cells. Table, page, row and column are 1-based.',
      {
        page: index,
        table: index,
        source_sha256: sha,
        cells: z
          .array(z.strictObject({ row: index, column: index, value: z.string() }))
          .min(1)
          .max(500),
      },
    ),
  }
}
