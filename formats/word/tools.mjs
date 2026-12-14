import { z } from 'zod'

export function wordTools({ path, output }) {
  return {
    insert_word_paragraphs: [
      'Insert paragraphs before or after an inspected DOCX body or table paragraph. Copy paragraph and first-run formatting only. Re-inspect IDs after saving.',
      z.strictObject({
        path,
        ...output,
        source_sha256: z.string().regex(/^[a-f0-9]{64}$/),
        id: z.string().min(1),
        position: z.enum(['before', 'after']),
        paragraphs: z
          .array(
            z
              .string()
              .max(20000)
              .regex(/^[^\r\n]*$/),
          )
          .min(1)
          .max(200),
      }),
    ],
  }
}
