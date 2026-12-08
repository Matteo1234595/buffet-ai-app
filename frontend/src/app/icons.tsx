/** Icons drawn for this project (24×24 grid, 1.75 stroke). Decorative: always aria-hidden. */

const PATHS = {
  logo: "M5 19V5h9M5 12h7M15 5l4 7-4 7",
  building:
    "M4 20h16M6 20V6a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v14M14 10h3a1 1 0 0 1 1 1v9M9 9h2M9 13h2M9 17h2",
  companies: "M3 20h18M5 20V10l5 3V10l5 3V6h4v14M9 17h1M14 17h1",
  documents: "M7 3h7l4 4v14H7zM14 3v4h4M10 12h5M10 16h5",
  analysis: "M4 20V4M4 20h16M8 16v-5M12 16V8M16 16v-3M20 16V6",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4",
  sun: "M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  moon: "M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z",
  logout: "M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h10",
  menu: "M4 7h16M4 12h16M4 17h16",
  close: "M6 6l12 12M18 6L6 18",
  arrow: "M5 12h14M13 6l6 6-6 6",
  line: "M4 6h16M4 12h10M4 18h13",
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  return (
    <svg
      className="icon"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
