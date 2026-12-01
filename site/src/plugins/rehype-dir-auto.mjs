// Adds dir="auto" to list items, paragraphs and headings so Arabic lines show
// right-to-left.
// - A paragraph or list item that is mostly Arabic gets the "ar" class
//   (big, tinted block).
// - In a mostly English paragraph, only the Arabic phrases are wrapped in
//   <span class="ar-inline" lang="ar" dir="rtl">, so the English text keeps the
//   normal style and only the Arabic is highlighted.
const A = '\\u0600-\\u06FF\\u0750-\\u077F\\u08A0-\\u08FF\\uFB50-\\uFDFF\\uFE70-\\uFEFF';
const ARABIC = new RegExp(`[${A}]`);
const ARABIC_G = new RegExp(`[${A}]`, 'g');
const LATIN = /[A-Za-z]/;
const LATIN_G = /[A-Za-z]/g;
// One Arabic phrase: Arabic characters, with spaces and Arabic punctuation allowed in between.
const ARABIC_RUN = new RegExp(`[${A}](?:[${A}\\s\\u200c\\u200d\\u200f]*[${A}])?`, 'g');
const TAGS = new Set(['li', 'p', 'h2', 'h3']);
const INLINE_TAGS = new Set(['li', 'p']);
const SKIP = new Set(['code', 'pre', 'a', 'script', 'style']);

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

function mostlyArabic(text) {
  const ar = (text.match(ARABIC_G) || []).length;
  const la = (text.match(LATIN_G) || []).length;
  return ar > 0 && ar >= la;
}

// Splits text nodes so each Arabic phrase (2+ Arabic characters) sits in its own span.
function wrapArabicRuns(node) {
  if (!node.children) return;
  const out = [];
  for (const child of node.children) {
    if (child.type === 'text' && ARABIC.test(child.value)) {
      let last = 0;
      for (const m of child.value.matchAll(ARABIC_RUN)) {
        if ((m[0].match(ARABIC_G) || []).length < 2) continue; // leave a lone ﷺ alone
        if (m.index > last) out.push({ type: 'text', value: child.value.slice(last, m.index) });
        out.push({
          type: 'element',
          tagName: 'span',
          properties: { className: ['ar-inline'], lang: 'ar', dir: 'rtl' },
          children: [{ type: 'text', value: m[0] }],
        });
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

export default function rehypeDirAuto() {
  return (tree) => {
    const walk = (node) => {
      if (node.type === 'element' && TAGS.has(node.tagName)) {
        node.properties = node.properties || {};
        node.properties.dir = 'auto';
        const text = textOf(node);
        if (startsWithArabic(text) && mostlyArabic(text)) {
          const cls = node.properties.className || [];
          node.properties.className = [...(Array.isArray(cls) ? cls : [cls]), 'ar'];
        } else if (INLINE_TAGS.has(node.tagName) && ARABIC.test(text)) {
          wrapArabicRuns(node);
        }
      }
      (node.children || []).forEach(walk);
    };
    walk(tree);
  };
}
