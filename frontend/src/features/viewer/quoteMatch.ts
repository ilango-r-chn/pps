/**
 * Find a cited quote in a PDF page's text items (pdf.js splits text into fragments — sometimes mid-word,
 * e.g. "S" + "uccessful", around drop caps and kerning). Matching ignores whitespace, case, punctuation,
 * hyphenation and ligatures (NFKC) by comparing letters and digits only, and maps each matched
 * character back to the item it came from so those items can be highlighted.
 * If the whole quote isn't found, it falls back to the longest run of leading or trailing words (≥ 4).
 */
const keep = (s: string) =>
  s.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");

export interface QuoteMatch {
  items: Set<number>;
  exact: boolean;
}

export function matchQuote(itemTexts: string[], quote: string | null | undefined): QuoteMatch | null {
  if (!quote || !quote.trim()) return null;
  let text = "";
  const owner: number[] = [];
  itemTexts.forEach((t, i) => {
    const k = keep(t);
    for (let c = 0; c < k.length; c++) owner.push(i);
    text += k;
  });
  const words = quote.normalize("NFKC").split(/\s+/).map(keep).filter(Boolean);
  if (!words.length) return null;

  const find = (w: string[]): [number, number] | null => {
    const needle = w.join("");
    if (needle.length < 8) return null;          // too short to be a reliable match
    const at = text.indexOf(needle);
    return at >= 0 ? [at, at + needle.length] : null;
  };
  let range = find(words);
  const exact = !!range;
  for (let n = words.length - 1; !range && n >= Math.min(4, words.length); n--) {
    range = find(words.slice(0, n)) ?? find(words.slice(words.length - n));
  }
  if (!range) return null;
  const items = new Set<number>();
  for (let c = range[0]; c < range[1]; c++) items.add(owner[c]);
  return { items, exact };
}

export function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}
