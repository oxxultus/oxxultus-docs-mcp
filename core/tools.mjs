import { z } from 'zod'
export function documentTools({ path, output, data, page }) {
  const source = { ...output, path, source_sha256: z.string().optional() }
  const index = z.number().int().min(1)
  const pages = z.array(index).min(1).max(1500)
  const box = z
    .array(z.number().min(0).max(1))
    .length(4)
    .describe('Normalized left, top, right, bottom. Origin is top left.')
  const frame = z.strictObject({ path, page: index.optional(), box: box.optional() })
  return {
    add_image: [
      'Embed a local image into a copy of DOCX, HWPX, XLSX or PPTX. Append in Word/Hangul, place at a cell in Excel, center on a given slide or add a new slide. The format library rewrites the package.',
      z.strictObject({
        ...source,
        image: path,
        width_mm: z.number().min(5).max(145).optional(),
        slide: index.optional(),
        title: z.string().optional(),
        sheet: z.string().optional(),
        cell: z
          .string()
          .regex(/^[A-Z]{1,3}[1-9][0-9]{0,6}$/)
          .optional(),
      }),
    ],
    add_chart: [
      'Add a native, editable column or line chart on a new slide or sheet in a PPTX or XLSX copy. First column contains labels, remaining columns numeric series. First row contains headers.',
      z.strictObject({
        ...source,
        source: data,
        kind: z.enum(['column', 'line']),
        title: z.string().max(100),
      }),
    ],
    compare_documents: [
      'Compare text by stable document element id or PDF/HWP page, not by visual style.',
      z.strictObject({ path, other: path, ...page }),
      true,
    ],
    validate_document: [
      'Verify package XML, count editable targets and list unfilled {{fields}}. For PDFs return document properties and fields.',
      z.strictObject({ path }),
      true,
    ],
    extract_tables: [
      'Read tables from Office documents, HWPX or ruled PDFs. Specify sheet/range for Excel or one-based pages for PDFs.',
      z.strictObject({
        path,
        ...page,
        sheet: z.string().optional(),
        range: z.string().optional(),
        pages: pages.optional(),
      }),
      true,
    ],
    render_page: [
      'Render a page or crop from a local document, PDF or image as PNG. Page numbers start at 1.',
      frame,
      true,
    ],
    ocr_page: [
      'Read a scanned page or selected rectangle locally using offline Korean and English OCR. Returns text and normalized line boxes. No cloud service.',
      frame,
      true,
    ],
  }
}
const nonempty = z.string().min(1).max(2048)
const sha = z.string().regex(/^[a-f0-9]{64}$/)
export function analysisTools({ path, output, page }) {
  const read = (desc, fields = {}) => [desc, z.strictObject({ path, ...fields }), true]
  const write = (desc, fields = {}) => [
    desc,
    z.strictObject({ path, ...output, source_sha256: sha.optional(), ...fields }),
  ]
  const pts = { pages: z.array(z.number().int().positive()).min(1).max(200).optional() }
  return {
    detect_format: read(
      'Identify document type by header and archive members. Reports extension mismatch.',
    ),
    parse_metadata: read('Read core Office, HWPX or PDF metadata and local file identity.'),
    parse_chunks: read(
      'Read structural text segments for indexing, with stable target IDs or page numbers and section paths.',
      { ...page },
    ),
    export_markdown: write(
      'Export a UTF-8 Markdown copy of document text grouped by slide, section, page or sheet. Tables are flattened. No remote calls.',
      { ...pts },
    ),
    mask_text: write(
      'Mask visible phone numbers, Korean registration numbers, emails and optional literals in editable document text. Not secure redaction: hidden content, images, metadata or revisions may retain the originals.',
      { terms: z.array(nonempty).max(100).optional() },
    ),
  }
}

export function baseTools({ path, output, page, cell, data, range }) {
  const section = z.strictObject({
    heading: z.string().optional(),
    paragraphs: z.array(z.string()).optional(),
    data: data.optional(),
  })
  const change = z.strictObject({
    id: z.string(),
    before: z.string().optional(),
    find: z.string().min(1).optional(),
    value: cell,
    replace_formula: z.boolean().optional(),
  })
  return {
    read_data: [
      'Read local spreadsheet, CSV, TSV, JSON, TXT, Markdown, PDF or legacy HWP. Return sheets and paged data. Use before composing a report from raw data.',
      z.strictObject({ ...range, ...page }),
      true,
    ],
    inspect_document: [
      'Find addressable text, table cells, paragraphs or shapes by text or id on DOCX, PPTX, XLSX, HWPX. Returns stable ids and revision. Empty cells are included. For PPTX use query ppt/ to list notes, masters and layouts separately. To edit them include before. Shared changes apply across slides.',
      z.strictObject({ path, query: z.string().optional(), ...page }),
      true,
    ],
    copy_template: [
      'Open a DOCX, HWPX, PPTX or XLSX template as a separate editable working copy. Use a new path with the same extension. Does not replace existing files.',
      z.strictObject({ path, output: path, source_sha256: z.string().regex(/^[a-f0-9]{64}$/).optional() }),
    ],
    create_document: [
      'Create an editable DOCX, PPTX, XLSX or HWPX directly from raw data, without any template. Use title + data OR sections with generated narrative and data. Each section makes a worksheet in Excel, one or more slides in PPTX. Re-save completed sections at the same working path with expected_sha256 to update a live preview.',
      z.strictObject({
        ...output,
        title: z.string().min(1),
        data: data.optional(),
        sections: z.array(section).min(1).max(150).optional(),
        accent: z.string().optional(),
      }),
    ],
    edit_document: [
      'Fill or edit a template without rebuilding it. Use exact ids from inspect_document, or Sheet!B4. Optional before verifies the old value. Optional find replaces a unique phrase in a paragraph. Use a new output on first edit. Preserve formulas unless explicitly authorized.',
      z.strictObject({
        ...output,
        path,
        source_sha256: z.string().optional(),
        changes: z.array(change).min(1).max(5000),
      }),
    ],
    export_pdf: [
      'Export Word, Excel, PPTX or Korean documents to a new PDF. HWP/HWPX pages are rasterized.',
      z.strictObject({ ...output, path }),
    ],
  }
}
