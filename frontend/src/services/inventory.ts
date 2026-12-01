// Display grouping only; risk scoring keeps its existing independent mappings.
export function purdueLevel(zone: string | null | undefined): string {
  const text = (zone ?? '').trim().toLowerCase();
  if (!text || text.includes('unassigned')) return 'Unclassified';
  const level = text.match(/\b(?:l|level\s*)(3\.5|[0-5])\b/);
  if (level) {
    if (level[1] === '0' || level[1] === '1') return 'Level 1 / 0';
    if (level[1] === '4' || level[1] === '5') return 'Level 4';
    return `Level ${level[1]}`;
  }
  if (/\b(i?dmz)\b/.test(text)) return 'Level 3.5';
  if (/enterprise|corporate|internet/.test(text)) return 'Level 4';
  if (/supervisory|site operations|scada/.test(text)) return 'Level 3';
  if (/control|safety/.test(text)) return 'Level 2';
  if (/field|physical process/.test(text)) return 'Level 1 / 0';
  return 'Unclassified';
}
