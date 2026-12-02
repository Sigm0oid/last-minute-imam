// Adds dir="auto" to list items, paragraphs and headings so Arabic lines show
// right-to-left.
// - A paragraph or list item that starts with Arabic and is (almost) only
//   Arabic gets the "ar" class (big block between two rules). A trailing surah
//   reference such as "– السجدة: 16-17" becomes <span class="ar-ref">, with the
//   numbers isolated as LTR so "16-17" never shows as "17-16".
// - Anything else that contains Arabic keeps the English style; each Arabic
//   phrase is wrapped in <span class="ar-inline" lang="ar" dir="rtl"> (tinted),
//   and honorifics such as رَضِيَ اللهُ عَنْهُ in <span class="ar-hon"> (no tint).
const A = '\\u0600-\\u06FF\\u0750-\\u077F\\u08A0-\\u08FF\\uFB50-\\uFDFF\\uFE70-\\uFEFF';
const ARABIC = new RegExp(`[${A}]`);
// Harakat, Quranic marks and tatweel: they decorate letters and should not
// count as letters when we compare how much of a line is Arabic.
const MARKS_G = /[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]/g;
const ARABIC_LETTER_G = new RegExp(`[${A}]`, 'g');
const LATIN = /[A-Za-z]/;
const LATIN_G = /[A-Za-z]/g;
// One Arabic phrase: Arabic characters, with spaces and Arabic punctuation allowed in between.
const ARABIC_RUN = new RegExp(`[${A}](?:[${A}\\s\\u200c\\u200d\\u200f]*[${A}])?`, 'g');
// "... – السجدة: 16-17" at the end of an Arabic line.
const AR_REF = new RegExp(`\\s+[–-]\\s+([${A}][${A}\\s]*:\\s*[0-9][0-9\\-–,\\s]*)$`);
const TAGS = new Set(['li', 'p', 'h2', 'h3']);
const INLINE_TAGS = new Set(['li', 'p']);
const SKIP = new Set(['code', 'pre', 'a', 'script', 'style']);
// A block may carry a little Latin (e.g. "(2:255)"), but no more than this
// share of its Arabic letters. Mixed lines such as "<Arabic> — the night is
// long..." stay English with an inline Arabic phrase.
const MAX_LATIN_IN_BLOCK = 0.15;

// Honorifics, compared without harakat (see bare()).
const HONORIFICS = new Set(
  [
    'ﷺ',
    'صلى الله عليه وسلم',
    'رضي الله عنه',
    'رضي الله عنها',
    'رضي الله عنهما',
    'رضي الله عنهم',
    'رحمه الله',
    'رحمها الله',
    'رحمهم الله',
    'عز وجل',
    'جل جلاله',
    'سبحانه وتعالى',
    'تبارك وتعالى',
    'عليه السلام',
    'عليها السلام',
    'عليهم السلام',
  ].map((s) => bare(s)),
);

function bare(s) {
  return s.replace(MARKS_G, '').replace(/[\u0671]/g, '\u0627').replace(/\s+/g, ' ').trim();
}

function textOf(node) {
  if (node.type === 'text') return node.value;
  return (node.children || []).map(textOf).join('');
}

function startsWithArabic(text) {
  for (const ch of text) {
    if (ARABIC.test(ch)) return true;
    if (LATIN.test(ch)) return false;
  }
  return false;
}

// True for a line that is Arabic with at most a tiny bit of Latin.
function isArabicBlock(text) {
  if (!startsWithArabic(text)) return false;
  const ar = (bare(text).match(ARABIC_LETTER_G) || []).length;
  const la = (text.match(LATIN_G) || []).length;
  return ar > 0 && la <= ar * MAX_LATIN_IN_BLOCK;
}

function span(className, value, extra = {}) {
  return {
    type: 'element',
    tagName: 'span',
    properties: { className: [className], ...extra },
    children: [{ type: 'text', value }],
  };
}

// Splits text nodes so each Arabic phrase (2+ Arabic characters) sits in its own span.
function wrapArabicRuns(node) {
  if (!node.children) return;
  const out = [];
  for (const child of node.children) {
    if (child.type === 'text' && ARABIC.test(child.value)) {
      let last = 0;
      for (const m of child.value.matchAll(ARABIC_RUN)) {
        const isHon = HONORIFICS.has(bare(m[0]));
        // Leave a lone letter alone; a lone ﷺ is an honorific.
        if (!isHon && (m[0].match(ARABIC_LETTER_G) || []).length < 2) continue;
        if (m.index > last) out.push({ type: 'text', value: child.value.slice(last, m.index) });
        out.push(span(isHon ? 'ar-hon' : 'ar-inline', m[0], { lang: 'ar', dir: 'rtl' }));
        last = m.index + m[0].length;
      }
      if (last < child.value.length) out.push({ type: 'text', value: child.value.slice(last) });
    } else {
      if (child.type === 'element' && !SKIP.has(child.tagName) && !TAGS.has(child.tagName)) {
        wrapArabicRuns(child);
      }
      out.push(child);
    }
  }
  node.children = out;
}

// Moves a trailing "– السجدة: 16-17" of an Arabic block into its own caption span.
function splitReference(node) {
  const kids = node.children || [];
  const tail = kids[kids.length - 1];
  if (!tail || tail.type !== 'text') return;
  const m = tail.value.match(AR_REF);
  if (!m) return;
  tail.value = tail.value.slice(0, m.index);
  const ref = m[1].trim();
  const parts = [];
  let last = 0;
  for (const n of ref.matchAll(/[0-9][0-9\-–,\s]*[0-9]|[0-9]/g)) {
    if (n.index > last) parts.push({ type: 'text', value: ref.slice(last, n.index) });
    parts.push({ type: 'element', tagName: 'bdi', properties: { dir: 'ltr' }, children: [{ type: 'text', value: n[0] }] });
    last = n.index + n[0].length;
  }
  if (last < ref.length) parts.push({ type: 'text', value: ref.slice(last) });
  kids.push({ type: 'element', tagName: 'span', properties: { className: ['ar-ref'] }, children: parts });
}

export default function rehypeDirAuto() {
  return (tree) => {
    const walk = (node) => {
      if (node.type === 'element' && TAGS.has(node.tagName)) {
        node.properties = node.properties || {};
        node.properties.dir = 'auto';
        const text = textOf(node);
        if (INLINE_TAGS.has(node.tagName) && isArabicBlock(text)) {
          const cls = node.properties.className || [];
          node.properties.className = [...(Array.isArray(cls) ? cls : [cls]), 'ar'];
          node.properties.lang = 'ar';
          splitReference(node);
          return; // The whole block is styled; do not tint or re-block its children.
        } else if (INLINE_TAGS.has(node.tagName) && ARABIC.test(text)) {
          wrapArabicRuns(node);
        }
      }
      (node.children || []).forEach(walk);
    };
    walk(tree);
  };
}
