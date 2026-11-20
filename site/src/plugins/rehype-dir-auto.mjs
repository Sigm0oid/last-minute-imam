// Adds dir="auto" to list items, paragraphs and headings so Arabic lines show
// right-to-left, and a "ar" class when a line starts with Arabic (bigger font).
const ARABIC = /[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]/;
const LATIN = /[A-Za-z]/;
const TAGS = new Set(['li', 'p', 'h2', 'h3']);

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

export default function rehypeDirAuto() {
  return (tree) => {
    const walk = (node) => {
      if (node.type === 'element' && TAGS.has(node.tagName)) {
        node.properties = node.properties || {};
        node.properties.dir = 'auto';
        if (startsWithArabic(textOf(node))) {
          const cls = node.properties.className || [];
          node.properties.className = [...(Array.isArray(cls) ? cls : [cls]), 'ar'];
        }
      }
      (node.children || []).forEach(walk);
    };
    walk(tree);
  };
}
