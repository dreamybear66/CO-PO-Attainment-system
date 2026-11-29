// Line icons on a 16px grid, drawn in the current text colour.
const PATHS = {
  classes: <><rect x="2.5" y="3" width="11" height="10" rx="1.5" /><path d="M5.5 6h5M5.5 8.5h5M5.5 11h3" /></>,
  system: <><rect x="1.8" y="2.5" width="5" height="4" rx="1" /><rect x="9.2" y="2.5" width="5" height="4" rx="1" /><rect x="5.5" y="10" width="5" height="4" rx="1" /><path d="M4.3 6.5v1.8h7.4V6.5M8 8.3V10" /></>,
  menu: <path d="M2.5 4.5h11M2.5 8h11M2.5 11.5h11" />,
  chevronDown: <path d="M4.5 6.5 8 10l3.5-3.5" />,
  chevronRight: <path d="M6.5 4.5 10 8l-3.5 3.5" />,
  chevronLeft: <path d="M9.5 4.5 6 8l3.5 3.5" />,
  arrowLeft: <path d="M13 8H3.5M7 4.5 3.5 8 7 11.5" />,
  signOut: <><path d="M9.5 3H12a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H9.5" /><path d="M6.5 5 3.5 8l3 3M3.5 8h7" /></>,
  check: <path d="M3.5 8.5 6.5 11.5 12.5 4.5" />,
  lock: <><rect x="3.5" y="7" width="9" height="6.5" rx="1.2" /><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" /></>,
  unlock: <><rect x="3.5" y="7" width="9" height="6.5" rx="1.2" /><path d="M5.5 7V5a2.5 2.5 0 0 1 4.9-.6" /></>,
  upload: <><path d="M8 10.5V2.5M5 5.5l3-3 3 3" /><path d="M2.5 10v2.5a1 1 0 0 0 1 1h9a1 1 0 0 0 1-1V10" /></>,
  download: <><path d="M8 2.5v8M5 7.5l3 3 3-3" /><path d="M2.5 10v2.5a1 1 0 0 0 1 1h9a1 1 0 0 0 1-1V10" /></>,
  file: <><path d="M4 1.8h5.2L12.5 5v8.2a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V2.8a1 1 0 0 1 1-1Z" /><path d="M9 1.8V5.2h3.5M5.5 8.5h5M5.5 11h3.5" /></>,
  plus: <path d="M8 3v10M3 8h10" />,
  x: <path d="M4 4l8 8M12 4l-8 8" />,
  play: <path d="M5 3.5v9l7-4.5-7-4.5Z" />,
  pause: <path d="M5.5 3.5v9M10.5 3.5v9" />,
  warn: <><path d="M8 2.2 14.3 13H1.7L8 2.2Z" /><path d="M8 6.5v3M8 11.3v.2" /></>,
  info: <><circle cx="8" cy="8" r="6" /><path d="M8 7.2v4M8 5v.2" /></>,
  trash: <><path d="M2.8 4.5h10.4M6.2 4.5V3h3.6v1.5M4 4.5l.7 8.5a1 1 0 0 0 1 .9h4.6a1 1 0 0 0 1-.9l.7-8.5" /></>,
  search: <><circle cx="7" cy="7" r="4.2" /><path d="m10.2 10.2 3.3 3.3" /></>,
  zoomIn: <><circle cx="7" cy="7" r="4.5" /><path d="m10.4 10.4 3.1 3.1M5 7h4M7 5v4" /></>,
  zoomOut: <><circle cx="7" cy="7" r="4.5" /><path d="m10.4 10.4 3.1 3.1M5 7h4" /></>,
  refresh: <><path d="M13 3.5v3h-3" /><path d="M12.6 6.5A5 5 0 1 0 13 9" /></>,
  scan: <><path d="M2.5 5V3.5a1 1 0 0 1 1-1H5M11 2.5h1.5a1 1 0 0 1 1 1V5M13.5 11v1.5a1 1 0 0 1-1 1H11M5 13.5H3.5a1 1 0 0 1-1-1V11M2.5 8h11" /></>,
  user: <><circle cx="8" cy="5.5" r="2.8" /><path d="M2.8 13.8c.8-2.6 2.8-3.8 5.2-3.8s4.4 1.2 5.2 3.8" /></>,
  shield: <><path d="M8 1.8 13 3.8v4c0 3-2.2 5.3-5 6.4-2.8-1.1-5-3.4-5-6.4v-4L8 1.8Z" /><path d="M5.8 8 7.4 9.6 10.4 6.4" /></>,
}
export type IconName = keyof typeof PATHS

/** 16px unless `size` says otherwise; a stylesheet rule (e.g. the upload area's 40px) can enlarge it. */
export function Icon({ name, size }: { name: IconName; size?: number }) {
  return (
    <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"
         aria-hidden="true" width={size ?? 16} height={size ?? 16} style={size ? { width: size, height: size, flex: 'none' } : { flex: 'none' }}>
      {PATHS[name]}
    </svg>
  )
}
