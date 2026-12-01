import { defineConfig } from 'astro/config';
import sitemap from '@astrojs/sitemap';
import rehypeDirAuto from './src/plugins/rehype-dir-auto.mjs';
import { SITE } from './site.config.mjs';

export default defineConfig({
  site: SITE.url,
  output: 'static',
  trailingSlash: 'ignore',
  integrations: [
    // Writes sitemap-index.xml + sitemap-0.xml into dist/ at build time.
    // Keep HTML pages only: drop the 404 page and endpoints such as rss.xml / robots.txt.
    sitemap({
      filter: (page) => {
        const path = new URL(page).pathname;
        return !/\/404\/?$/.test(path) && !/\.(xml|txt)\/?$/.test(path);
      },
    }),
  ],
  markdown: {
    rehypePlugins: [rehypeDirAuto],
  },
});
