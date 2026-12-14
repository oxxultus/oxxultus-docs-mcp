import { z } from 'zod'

export function tableTools({ path, output, page, data, cell }) {
  const size = z.number().int().min(1).max(200000)
  const source = { ...output, path, source_sha256: z.string().optional() }
  const font = z.strictObject({
    family: z.string().trim().min(1).max(128).regex(/^[^\u0000-\u001f\u007f]+$/).optional(),
    color: z
      .string()
      .regex(/^#?[0-9a-fA-F]{6}$/)
      .optional(),
    bold: z.boolean().optional(),
    size: z.number().min(5).max(100).optional(),
  })
  return {
    fill_template: [
      'Replace {{field}} names in an editable template, including split runs. Optionally populate a rectangular table, starting at a target id e.g. slide1/table1/R2C1/p1 or Inventory!B3. Use labels for unique Korean labels from parse_form. Set table.grow=true to extend a simple table down/right with edge formatting. overwrite allows existing text only.',
      z.strictObject({
        ...source,
        fields: z.record(z.string(), cell).optional(),
        labels: z.record(z.string(), cell).optional(),
        overwrite_labels: z.boolean().optional(),
        table: z
          .strictObject({
            anchor: z.string(),
            data,
            skip_header: z.boolean().optional(),
            grow: z.boolean().optional(),
            overwrite: z.boolean().optional(),
          })
          .optional(),
      }),
    ],
    format_targets: [
      'Change the font of selected paragraphs or cells (DOCX, PPTX, XLSX, HWPX) without changing text. Use ids from inspect_document. For HWPX only, font.family sets the typeface across script groups without embedding it.',
      z.strictObject({
        ...source,
        styles: z
          .array(z.strictObject({ id: z.string(), font }))
          .min(1)
          .max(2000),
      }),
    ],
    parse_form: [
      'Find {{placeholders}} and candidate Korean label/right-value pairs in DOCX, PPTX, HWPX or XLSX. Items include edit ids. Only unique writable labels can be used with fill_template.labels. Review candidates first.',
      z.strictObject({ path, ...page }),
      true,
    ],
    expand_table: [
      'Extend a simple template down/right to fit rows × columns starting at anchor (first cell id). Clone edge formatting without copying values. No shifting, shrinking or merged cells. Excel uses worksheet cells, not structured tables.',
      z.strictObject({
        ...output,
        path,
        source_sha256: z.string().optional(),
        anchor: z.string(),
        rows: size,
        columns: size,
      }),
    ],
  }
}
