import { getCollection } from 'astro:content';

// Published full-length khutbahs, newest first. Drafts show only in `npm run dev`.
export async function published() {
  const all = await getCollection('khutbahs', ({ data }) => import.meta.env.DEV || !data.draft);
  return all.sort((a, b) => b.data.date.valueOf() - a.data.date.valueOf());
}

export function formatDate(d: Date) {
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
}
