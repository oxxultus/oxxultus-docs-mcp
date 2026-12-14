import { z } from 'zod'

export function pdfFormsTools({ path, output }) {
  const page = z.number().int().positive()
  const unit = z.number().min(0).max(1)
  const box = z
    .tuple([unit, unit, unit, unit])
    .describe('Displayed page after rotation, normalized [left, top, right, bottom] from top left.')
  const position = { page, box }
  const write = {
    path,
    ...output,
    source_sha256: z
      .string()
      .regex(/^[a-f0-9]{64}$/)
      .optional(),
  }
  const text = {
    ...position,
    text: z.string().min(1).max(2000),
    font_size: z.number().min(4).max(144).optional(),
  }
  const mark = z.union([
    z.strictObject(text),
    z.strictObject({ ...position, checkmark: z.literal(true) }),
  ])
  const signature = {
    ...position,
    name: z
      .string()
      .trim()
      .min(1)
      .max(128)
      .regex(/^[^.\x00-\x1f]+$/),
  }
  const scan = z.strictObject({ path, pages: z.array(page).min(1).max(50).optional() })
  return {
    detect_form_boxes: [
      'Find PDF widgets, vector boxes, lines and potential signature zones. Verify candidates visually before filling.',
      scan,
      true,
    ],
    detect_signature_zones: [
      'Find signature widgets and candidates near signature labels. No OCR.',
      scan,
      true,
    ],
    fill_flat_form: [
      'Overlay Korean or English text and checkmarks on a PDF copy. Leaves interactive field values unchanged.',
      z.strictObject({ ...write, entries: z.array(mark).min(1).max(250) }),
    ],
    apply_text: [
      'Place text inside a displayed PDF rectangle on a copy. Font size in points is a maximum.',
      z.strictObject({ ...write, ...text }),
    ],
    apply_checkmark: [
      'Draw a checkmark in a displayed PDF rectangle on a copy.',
      z.strictObject({ ...write, ...position }),
    ],
    apply_signature: [
      'Place a local PNG/JPEG signature image only after explicit user confirmation for this document and placement. Visual only, no digital signature.',
      z.strictObject({ ...write, ...position, signature_path: path, confirmed: z.literal(true) }),
    ],
    add_signature_field: [
      'Add an empty interactive PDF signature field. Does not sign.',
      z.strictObject({ ...write, ...signature }),
    ],
    prepare_signing_packet: [
      'Prepare one unsigned PDF copy with named signature fields. Does not send or sign.',
      z.strictObject({ ...write, fields: z.array(z.strictObject(signature)).min(1).max(100) }),
    ],
    validate_required_fields: [
      'Check required AcroForm values including unchecked buttons and empty signature fields. Does not authenticate signatures.',
      z.strictObject({ path }),
      true,
    ],
    extract_to_csv: [
      'Export AcroForm names and values as one UTF-8 CSV record with spreadsheet formula protection.',
      z.strictObject(write),
    ],
    bulk_fill_from_csv: [
      'Create a ZIP of PDF copies from UTF-8 CSV rows. Headers must match editable AcroForm names. Use PDF export values for buttons.',
      z.strictObject({ ...write, csv_path: path }),
    ],
  }
}
