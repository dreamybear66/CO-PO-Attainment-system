// The six groups the schema endpoint puts each table in, with their names and colours.
export const GROUPS: { key: string; label: string }[] = [
  { key: 'structure', label: 'Classes and people' },
  { key: 'outcomes', label: 'Outcomes' },
  { key: 'marks', label: 'Marks' },
  { key: 'results', label: 'Results' },
  { key: 'innovation', label: 'Prediction and what-if' },
  { key: 'integrity', label: 'Integrity and audit' },
]
export const groupColor = (g: string) => (GROUPS.some((x) => x.key === g) ? `var(--g-${g})` : 'var(--faint)')
export const groupLabel = (g: string) => GROUPS.find((x) => x.key === g)?.label ?? g
