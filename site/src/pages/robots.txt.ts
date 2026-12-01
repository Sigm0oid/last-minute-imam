import type { APIRoute } from 'astro';
import { SITE } from '../../site.config.mjs';

// Generated (instead of public/robots.txt) so the Sitemap line follows SITE.url
// when the custom domain replaces the pages.dev URL.
export const GET: APIRoute = ({ site }) => {
  const sitemap = new URL('sitemap-index.xml', site ?? SITE.url).href;
  const body = ['User-agent: *', 'Allow: /', 'Disallow: /api/', '', `Sitemap: ${sitemap}`, ''].join(
    '\n',
  );
  return new Response(body, { headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
};
