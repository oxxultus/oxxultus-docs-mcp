import { z } from 'zod'

export function extractionTools({ path, output, page }) {
  const index = z.number().int().positive()
  const field = z.string().trim().min(1).max(128)
  const input = { path, workspace: path }
  const read = (description, args = {}) => [description, z.strictObject({ ...input, ...args }), true]
  const proposal = z.strictObject({
    field,
    page: index,
    value: z.string().min(1).max(2000),
    quote: z.string().min(1).max(4000),
  })
  return {
    create_extraction_workspace: [
      'Create a local .extraction.json file tied to a PDF hash and a list of expected field names. Stores no source path. Treat the file as sensitive.',
      z.strictObject({ path, ...output, fields: z.array(field).min(1).max(500) }),
    ],
    inspect_extraction_state: read(
      'Show missing fields, count and revision of a PDF extraction workspace.',
    ),
    read_extraction_workspace: read(
      'Read paged proposals with page and quote in a local extraction workspace.',
      page,
    ),
    read_extraction_chunk: read(
      'Read a page of selectable text from the matching PDF, using character offsets.',
      {
        page: index,
        start: z.number().int().nonnegative().optional(),
        length: index.max(20000).optional(),
      },
    ),
    submit_extraction_proposal: [
      'Save a named value, exact quote and source page to a .extraction.json copy. Replace an existing proposal only by explicit request.',
      z.strictObject({ ...input, ...output, proposal, replace: z.boolean().optional() }),
    ],
    verify_extraction_proposal: read(
      'Check the literal value in a quoted passage from the original PDF page. Does not establish meaning or accuracy.',
      { field },
    ),
    verify_extraction_batch: read(
      'Recheck exact quotes and values against source pages. Missing or mismatched fields fail.',
      { fields: z.array(field).min(1).max(500).optional() },
    ),
    review_extraction_workspace: read(
      'Review proposals alongside re-extracted context and missing fields. Read-only.',
      page,
    ),
  }
}
