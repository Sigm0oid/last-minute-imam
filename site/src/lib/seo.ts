// JSON-LD builders (schema.org). Used by SiteJsonLd.astro and KhutbahJsonLd.astro.
import { SITE } from '../../site.config.mjs';

export type Crumb = { name: string; path: string };

/** Absolute URL on the site for a root-relative path or an already absolute URL. */
export function absUrl(pathOrUrl: string, site?: URL | string): string {
  return new URL(pathOrUrl, site ?? SITE.url).href;
}

const ids = (site?: URL | string) => ({
  website: absUrl('/#website', site),
  org: absUrl('/#organization', site),
});

export function organization(site?: URL | string) {
  return {
    '@type': 'Organization',
    '@id': ids(site).org,
    name: SITE.name,
    url: absUrl('/', site),
    logo: {
      '@type': 'ImageObject',
      url: absUrl(SITE.logo, site),
      width: 512,
      height: 512,
    },
    email: SITE.contactEmail,
  };
}

export function website(site?: URL | string) {
  const node: Record<string, unknown> = {
    '@type': 'WebSite',
    '@id': ids(site).website,
    name: SITE.name,
    description: SITE.tagline,
    url: absUrl('/', site),
    inLanguage: ['en', 'ar'],
    publisher: { '@id': ids(site).org },
  };
  // Only when a real search page exists (see SITE.searchUrlTemplate).
  if (SITE.searchUrlTemplate) {
    node.potentialAction = {
      '@type': 'SearchAction',
      target: { '@type': 'EntryPoint', urlTemplate: absUrl(SITE.searchUrlTemplate, site) },
      'query-input': 'required name=search_term_string',
    };
  }
  return node;
}

export function breadcrumbList(crumbs: Crumb[], site?: URL | string) {
  return {
    '@type': 'BreadcrumbList',
    itemListElement: crumbs.map((c, i) => ({
      '@type': 'ListItem',
      position: i + 1,
      name: c.name,
      item: absUrl(c.path, site),
    })),
  };
}

/** Fields of a khutbah entry's `data` (see src/content.config.ts) that the JSON-LD uses. */
export interface KhutbahData {
  title: string;
  topic: string;
  surah: string;
  ayat: string;
  mainAyat?: string[];
  summary?: string;
  speaker: string;
  channel: string;
  videoId: string;
  videoUrl: string;
  videoTitle?: string;
  date: Date;
  tags?: string[];
}

export interface KhutbahLdOptions {
  slug: string;
  version?: 'full' | 'short';
  /** Override the default Home > Khutbahs > title trail. */
  breadcrumbs?: Crumb[];
  image?: string;
  site?: URL | string;
}

export function khutbahPath(slug: string, version: 'full' | 'short' = 'full') {
  return version === 'short' ? `/khutbah/${slug}/short/` : `/khutbah/${slug}/`;
}

export function defaultKhutbahCrumbs(d: KhutbahData, slug: string, version: 'full' | 'short' = 'full'): Crumb[] {
  const crumbs: Crumb[] = [
    { name: 'Home', path: '/' },
    { name: 'Khutbahs', path: '/khutbahs/' },
    { name: d.title, path: khutbahPath(slug, 'full') },
  ];
  if (version === 'short') crumbs.push({ name: 'Short version', path: khutbahPath(slug, 'short') });
  return crumbs;
}

/** Article + BreadcrumbList graph for one khutbah page. */
export function khutbahGraph(d: KhutbahData, opts: KhutbahLdOptions) {
  const { slug, version = 'full', site } = opts;
  const url = absUrl(khutbahPath(slug, version), site);
  const published = d.date.toISOString();
  // The pipeline writes "Various" when it could not name one imam: credit the channel then.
  const named = Boolean(d.speaker.trim()) && !/^various$/i.test(d.speaker.trim());
  const speaker = named
    ? { '@type': 'Person', name: d.speaker }
    : { '@type': 'Organization', name: d.channel };

  const article = {
    '@type': 'Article',
    '@id': `${url}#article`,
    headline: d.title.length > 110 ? `${d.title.slice(0, 107)}...` : d.title,
    name: d.title,
    description: d.summary || d.title,
    url,
    mainEntityOfPage: url,
    image: absUrl(opts.image ?? SITE.ogImage, site),
    datePublished: published,
    dateModified: published,
    inLanguage: ['en', 'ar'],
    genre: version === 'short' ? "Jumu'ah khutbah script (short)" : "Jumu'ah khutbah script",
    keywords: [d.topic, d.surah, ...(d.tags ?? [])].filter(Boolean).join(', '),
    about: [
      { '@type': 'Thing', name: d.topic },
      // Khutbahs with no main surah (hadith or stories) don't claim a Quran passage.
      ...(d.surah.trim()
        ? [
            {
              '@type': 'CreativeWork',
              name: `Quran, Surah ${d.surah} ${d.ayat}`.trim(),
              ...(d.mainAyat && d.mainAyat.length ? { identifier: d.mainAyat } : {}),
              isPartOf: { '@type': 'Book', name: 'The Quran', inLanguage: 'ar' },
            },
          ]
        : []),
    ],
    // The script is written in our own words, so the site is the author; the speaker
    // whose khutbah it follows is credited as contributor and as creator of the source video.
    author: { '@id': ids(site).org },
    publisher: { '@id': ids(site).org },
    contributor: speaker,
    isBasedOn: {
      '@type': 'VideoObject',
      name: d.videoTitle || d.title,
      url: d.videoUrl,
      embedUrl: `https://www.youtube-nocookie.com/embed/${d.videoId}`,
      thumbnailUrl: `https://i.ytimg.com/vi/${d.videoId}/hqdefault.jpg`,
      creator: speaker,
      publisher: { '@type': 'Organization', name: d.channel },
    },
    isPartOf: { '@id': ids(site).website },
  };

  return [
    article,
    breadcrumbList(opts.breadcrumbs ?? defaultKhutbahCrumbs(d, slug, version), site),
  ];
}

/** Wrap nodes in a single @graph document. */
export function graph(nodes: unknown[]) {
  return { '@context': 'https://schema.org', '@graph': nodes };
}
