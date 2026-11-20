import rss from '@astrojs/rss';
import type { APIContext } from 'astro';
import { published } from '../lib/khutbahs';
import { SITE } from '../../site.config.mjs';

export async function GET(context: APIContext) {
  const items = await published();
  return rss({
    title: SITE.name,
    description: SITE.tagline,
    site: context.site ?? SITE.url,
    items: items.map((e) => ({
      title: e.data.title,
      pubDate: e.data.date,
      description: e.data.summary,
      link: `/khutbah/${e.id}/`,
    })),
  });
}
