// Words kept lowercase in title case unless they come first.
const MINOR_WORDS = new Set(["a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to", "vs", "with"]);

/**
 * Backend `sources` are paths relative to the ingest root, e.g.
 * "nutrition-and-hydration.pdf" (CLI ingest) or "fitness/plan_v2.docx"
 * (uploaded via the knowledge-base API). "nutrition-and-hydration.pdf" →
 * "Nutrition and Hydration".
 */
export function cleanSourceName(source: string): string {
  const file = source.split(/[\\/]/).filter(Boolean).at(-1) ?? source;
  const stem = file.replace(/\.[a-z0-9]{1,5}$/i, "");
  const words = stem.split(/[-_\s]+/).filter(Boolean);
  if (words.length === 0) return source;
  return words
    .map((word, i) => {
      const lower = word.toLowerCase();
      if (i > 0 && MINOR_WORDS.has(lower)) return lower;
      return lower.charAt(0).toUpperCase() + lower.slice(1);
    })
    .join(" ");
}

export interface SourceGroup {
  name: string;
  /** Every original value that maps to `name`. */
  originals: string[];
}

/** Unique sources by clean name, in first-seen order. */
export function groupSources(sources: readonly string[]): SourceGroup[] {
  const byName = new Map<string, SourceGroup>();
  for (const source of sources) {
    const trimmed = source.trim();
    if (!trimmed) continue;
    const name = cleanSourceName(trimmed);
    const group = byName.get(name);
    if (!group) byName.set(name, { name, originals: [trimmed] });
    else if (!group.originals.includes(trimmed)) group.originals.push(trimmed);
  }
  return [...byName.values()];
}
