// GET /api/pdf/<slug>?exp=<unix>&sig=<hex>[&v=short]
// Serves a supporter PDF from the private R2 bucket if the signed link is valid.
// The signature must match pipeline/signing.py:
//   key = "pdf/<slug>.pdf" | "pdf/<slug>.short.pdf"
//   sig = hex(HMAC-SHA256(PDF_SIGNING_SECRET, `${key}|${exp}`))

interface Env {
  PDFS: R2Bucket;
  PDF_SIGNING_SECRET: string;
}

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

export const onRequestGet: PagesFunction<Env> = async ({ params, request, env }) => {
  const slug = String(params.slug || '');
  if (!/^[a-z0-9-]+$/.test(slug)) return new Response('Not found', { status: 404 });

  const url = new URL(request.url);
  const version = url.searchParams.get('v') === 'short' ? 'short' : 'full';
  const exp = Number(url.searchParams.get('exp'));
  const sig = url.searchParams.get('sig') || '';

  if (!exp || exp < Date.now() / 1000) {
    return new Response('This link has expired. Check your latest supporters email.', { status: 410 });
  }

  const key = version === 'short' ? `pdf/${slug}.short.pdf` : `pdf/${slug}.pdf`;
  const expected = await hmacHex(env.PDF_SIGNING_SECRET, `${key}|${exp}`);
  if (!safeEqual(expected, sig)) return new Response('Invalid link.', { status: 403 });

  const obj = await env.PDFS.get(key);
  if (!obj) return new Response('Not found', { status: 404 });

  const filename = version === 'short' ? `${slug}-short.pdf` : `${slug}.pdf`;
  return new Response(obj.body, {
    headers: {
      'content-type': 'application/pdf',
      'content-disposition': `inline; filename="${filename}"`,
      'cache-control': 'private, max-age=3600',
    },
  });
};
