// POST /api/lemonsqueezy
// Lemon Squeezy webhook -> tag the buyer in Buttondown:
//   "supporter" or "masjid" while the subscription is live, "donor" for one-off donations.
// Point the Lemon Squeezy webhook at https://<your-domain>/api/lemonsqueezy with events:
//   order_created, subscription_created, subscription_updated, subscription_resumed,
//   subscription_unpaused, subscription_expired

interface Env {
  LEMONSQUEEZY_WEBHOOK_SECRET: string;
  BUTTONDOWN_API_KEY: string;
}

const BUTTONDOWN = 'https://api.buttondown.com/v1';

async function hmacHex(secret: string, message: string): Promise<string> {
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey(
    'raw', enc.encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign'],
  );
  const sig = await crypto.subtle.sign('HMAC', key, enc.encode(message));
  return [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

function safeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

async function updateTags(apiKey: string, email: string, add: string[], remove: string[]) {
  if (!add.length && !remove.length) return;
  const headers = { Authorization: `Token ${apiKey}`, 'Content-Type': 'application/json' };
  const url = `${BUTTONDOWN}/subscribers/${encodeURIComponent(email)}`;

  const current = await fetch(url, { headers });
  if (current.status === 404) {
    if (!add.length) return;
    const created = await fetch(`${BUTTONDOWN}/subscribers`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ email_address: email, tags: add }),
    });
    if (!created.ok) throw new Error(`Buttondown create ${created.status}: ${await created.text()}`);
    return;
  }
  if (!current.ok) throw new Error(`Buttondown get ${current.status}: ${await current.text()}`);

  const sub = (await current.json()) as { tags?: string[] };
  const tags = new Set(sub.tags || []);
  add.forEach((t) => tags.add(t));
  remove.forEach((t) => tags.delete(t));
  const patched = await fetch(url, {
    method: 'PATCH',
    headers,
    body: JSON.stringify({ tags: [...tags] }),
  });
  if (!patched.ok) throw new Error(`Buttondown update ${patched.status}: ${await patched.text()}`);
}

export const onRequestPost: PagesFunction<Env> = async ({ request, env }) => {
  const raw = await request.text();
  const signature = request.headers.get('X-Signature') || '';
  const expected = await hmacHex(env.LEMONSQUEEZY_WEBHOOK_SECRET, raw);
  if (!safeEqual(expected, signature)) return new Response('Bad signature', { status: 401 });

  const event = JSON.parse(raw);
  const name: string = event?.meta?.event_name || '';
  const attrs = event?.data?.attributes || {};
  const email = String(attrs.user_email || '').trim().toLowerCase();
  if (!email) return new Response('ok');

  const product = [
    attrs.product_name, attrs.variant_name, attrs.first_order_item?.product_name,
    attrs.first_order_item?.variant_name,
  ].filter(Boolean).join(' ').toLowerCase();
  const tier = product.includes('masjid') ? 'masjid' : 'supporter';

  let add: string[] = [];
  let remove: string[] = [];
  switch (name) {
    case 'subscription_created':
    case 'subscription_updated':
    case 'subscription_resumed':
    case 'subscription_unpaused':
      // "cancelled" still has access until the period ends, so keep the tag.
      if (['active', 'on_trial', 'past_due', 'cancelled'].includes(attrs.status)) add = [tier];
      else if (['expired', 'unpaid', 'paused'].includes(attrs.status)) remove = [tier];
      break;
    case 'subscription_expired':
      remove = [tier];
      break;
    case 'order_created':
      if (product.includes('donat') || product.includes('sadaqah')) add = ['donor'];
      break;
  }

  try {
    await updateTags(env.BUTTONDOWN_API_KEY, email, add, remove);
  } catch (err) {
    // A 5xx makes Lemon Squeezy retry the webhook later.
    return new Response(String(err), { status: 502 });
  }
  return new Response('ok');
};
