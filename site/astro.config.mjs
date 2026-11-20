import { defineConfig } from 'astro/config';
import rehypeDirAuto from './src/plugins/rehype-dir-auto.mjs';
import { SITE } from './site.config.mjs';

export default defineConfig({
  site: SITE.url,
  output: 'static',
  trailingSlash: 'ignore',
  markdown: {
    rehypePlugins: [rehypeDirAuto],
  },
});
