import { defineCollection, z } from 'astro:content';
import { glob } from 'astro/loaders';

// Markdown files are written by the Python pipeline into ../content.
const khutbah = z.object({
  title: z.string(),
  topic: z.string(),
  surah: z.string(),
  ayat: z.string(),
  mainAyat: z.array(z.string()).default([]),
  summary: z.string().default(''),
  speaker: z.string(),
  channel: z.string(),
  videoId: z.string(),
  videoUrl: z.string().url(),
  videoTitle: z.string().default(''),
  date: z.coerce.date(),
  draft: z.boolean().default(false),
  tags: z.array(z.string()).default([]),
  version: z.enum(['full', 'short']).default('full'),
});

export const collections = {
  khutbahs: defineCollection({
    loader: glob({ pattern: '*.md', base: '../content/khutbahs' }),
    schema: khutbah,
  }),
  short: defineCollection({
    loader: glob({ pattern: '*.md', base: '../content/short' }),
    schema: khutbah,
  }),
};
