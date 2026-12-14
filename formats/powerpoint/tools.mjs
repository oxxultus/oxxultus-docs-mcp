import { z } from 'zod'
const id = z.string().regex(/^slide[1-9]\d*\/shape[1-9]\d*$/)
const index = z.number().int().positive()
const mm = z.number().min(-5000).max(5000)
const length = z.number().positive().max(5000)
const sha = z.string().regex(/^[a-f0-9]{64}$/)
const props = {
  x: mm.optional(),
  y: mm.optional(),
  width: length.optional(),
  height: length.optional(),
  align: z.enum(['left', 'center', 'right', 'top', 'middle', 'bottom']).optional(),
  text: z.string().max(20000).optional(),
  rotate: z.number().min(-360).max(360).optional(),
}
const change = z.discriminatedUnion('op', [
  z.strictObject({
    op: z.literal('add'),
    slide: index,
    kind: z.enum(['text', 'rectangle', 'ellipse']),
    x: mm,
    y: mm,
    width: length,
    height: length,
    text: props.text,
  }),
  z.strictObject({ op: z.literal('set'), id, ...props }),
  z.strictObject({ op: z.literal('copy'), id, ...props }),
  z.strictObject({ op: z.literal('delete'), id }),
  z.strictObject({ op: z.literal('fit'), id, min_pt: z.number().min(5).max(96).optional() }),
])
export function powerpointTools({ path, output }) {
  const read = (desc, fields = {}) => [desc, z.strictObject({ path, ...fields }), true]
  const write = (desc, fields = {}) => [
    desc,
    z.strictObject({ path, ...output, source_sha256: sha.optional(), ...fields }),
  ]
  return {
    inspect_slides: read(
      'List PPTX shape IDs, positions in mm, possible overflow, overlap and out-of-bounds warnings. Text size is estimated. Optional slide is one-based.',
      { slide: index.optional() },
    ),
    edit_slides: write(
      'Edit PPTX structure. order uses 1-based original slide numbers, repeats copy, omission requires allow_delete. Changes use resulting slide order, mm from top left. fit clamps position and may reduce text size. Use edit_document for styled text.',
      {
        order: z.array(index).min(1).max(300).optional(),
        allow_delete: z.boolean().optional(),
        changes: z.array(change).min(1).max(250).optional(),
      },
    ),
  }
}
