// Marks always have a text label. These colors also work as small text on white.
const palette = new Map([
  ['claude', '#c34d27'],
  ['codex', '#285ee2'],
  ['opencode', '#047966'],
  ['oh-my-opencode', '#7952ba'],
  ['kilo', '#986708'],
  ['pi', '#af3974'],
  ['omp', '#107795'],
  ['crush', '#374762'],
])

export function stackColor(id: string) {
  const known = palette.get(id)
  if (known) return known
  // Keep the hue stable when a result set is reordered or filtered.
  let hash = 2166136261
  for (const char of id) hash = Math.imul(hash ^ char.charCodeAt(0), 16777619) >>> 0
  return `hsl(${hash % 360}, 45%, 31%)`
}
