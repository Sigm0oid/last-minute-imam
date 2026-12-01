// Edit these before launch.
export const SITE = {
  name: 'Last-Minute Imam',
  tagline: "Ready-to-read Jumu'ah khutbah scripts in simple English, every Thursday.",
  // Live Cloudflare Pages URL. Replace with the custom domain (e.g. https://lastminuteimam.org)
  // once it is connected; canonical URLs, the sitemap, robots.txt and JSON-LD all read from here.
  url: 'https://last-minute-imam.pages.dev',
  contactEmail: 'elrhibihamza@gmail.com',
  // SEO / social defaults (files live in site/public/).
  locale: 'en_GB', // og:locale uses language_TERRITORY; dates on the site are en-GB
  themeColor: '#0b5d4b',
  themeColorDark: '#121614', // matches the dark-mode background in global.css
  ogImage: '/og-default.png', // 1200x630
  logo: '/icon-512.png', // 512x512, used as the Organization logo in JSON-LD
  // Set to a path like '/search/?q={search_term_string}' only if a search page exists;
  // empty means no WebSite SearchAction is emitted.
  searchUrlTemplate: '',
  // Your Buttondown username (the free newsletter signup form posts here).
  buttondownUser: 'lastminuteimam',
  // Lemon Squeezy checkout links. Leave empty to hide a button.
  checkout: {
    supporterMonthly: '',
    supporterYearly: '',
    masjid: '',
    donate: '',
  },
};
