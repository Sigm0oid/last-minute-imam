import { getCollection, type CollectionEntry } from 'astro:content';

export type Khutbah = CollectionEntry<'khutbahs'>;

// Published full-length khutbahs, newest first. Drafts show only in `npm run dev`.
export async function published(): Promise<Khutbah[]> {
  const all = await getCollection('khutbahs', ({ data }) => import.meta.env.DEV || !data.draft);
  // Same-day entries get a stable order (by id) so prev/next never flip between builds.
  return all.sort(
    (a, b) => b.data.date.valueOf() - a.data.date.valueOf() || a.id.localeCompare(b.id),
  );
}

// Front matter dates like "2026-12-01" parse as UTC midnight, so format in UTC
// to avoid showing the previous day on machines west of Greenwich.
export function formatDate(d: Date) {
  return d.toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  });
}

export function isoDate(d: Date) {
  return d.toISOString().slice(0, 10);
}

// "Nouman Ali Khan" -> "nouman-ali-khan", "An-Nur" -> "an-nur".
export function slugify(s: string) {
  return s
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
}

// Card titles drop the "Khutbah: " prefix and the "(Surah 1-3)" suffix,
// because the card already shows the surah and ayat.
export function shortTitle(title: string) {
  return title.replace(/^Khutbah:\s*/i, '').replace(/\s*\([^)]*\)\s*$/, '');
}

// The Friday (Jumu'ah) this khutbah is for: the same day if it is a Friday,
// otherwise the next Friday. Scripts are published earlier in the week.
export function fridayOf(d: Date) {
  const day = d.getUTCDay(); // 0 = Sunday, 5 = Friday
  const add = (5 - day + 7) % 7;
  const f = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() + add));
  return f;
}

export interface WeekGroup {
  friday: Date;
  label: string;
  items: Khutbah[];
}

// Groups a newest-first list by the Friday it is meant for, newest week first.
export function groupByWeek(list: Khutbah[]): WeekGroup[] {
  const map = new Map<string, WeekGroup>();
  for (const e of list) {
    const friday = fridayOf(e.data.date);
    const key = isoDate(friday);
    if (!map.has(key)) {
      map.set(key, { friday, label: `Jumu'ah ${formatDate(friday)}`, items: [] });
    }
    map.get(key)!.items.push(e);
  }
  return [...map.values()].sort((a, b) => b.friday.valueOf() - a.friday.valueOf());
}

// Delivery time, not reading time: a khateeb speaks about 130 words a minute,
// slower for the Arabic, so this is a slight overestimate on purpose.
export function readMinutes(body: string | undefined) {
  if (!body) return 0;
  const text = body
    .replace(/^---[\s\S]*?---/, '')
    .replace(/^\s*[-*]\s+/gm, ' ')
    .replace(/[#*_>`–]/g, ' ');
  const words = text.split(/\s+/).filter(Boolean).length;
  return Math.max(1, Math.round(words / 130));
}

// "Al-Baqarah 204-209", the reference shown on cards.
export function ayahRef(e: { data: { surah: string; ayat: string } }) {
  return [e.data.surah, e.data.ayat].filter(Boolean).join(' ');
}

export interface Facet {
  name: string;
  slug: string;
  items: Khutbah[];
}

function facet(list: Khutbah[], pick: (e: Khutbah) => string): Facet[] {
  const map = new Map<string, Facet>();
  for (const e of list) {
    const name = pick(e).trim();
    if (!name) continue;
    const slug = slugify(name);
    if (!slug) continue;
    if (!map.has(slug)) map.set(slug, { name, slug, items: [] });
    map.get(slug)!.items.push(e);
  }
  return [...map.values()].sort((a, b) => a.name.localeCompare(b.name));
}

export const bySpeaker = (list: Khutbah[]) => facet(list, (e) => e.data.speaker);
export const byChannel = (list: Khutbah[]) => facet(list, (e) => e.data.channel);
export const bySurah = (list: Khutbah[]) => facet(list, (e) => e.data.surah);
