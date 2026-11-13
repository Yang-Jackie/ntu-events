const PATHS = {
  search: (
    <>
      <circle cx="10.5" cy="10.5" r="6" />
      <path d="m15 15 5 5" />
    </>
  ),
  sliders: (
    <>
      <path d="M4 7h9m4 0h3M4 17h3m4 0h9" />
      <circle cx="15" cy="7" r="2" />
      <circle cx="9" cy="17" r="2" />
    </>
  ),
  back: <path d="m14.5 6-6 6 6 6" />,
  list: (
    <path d="M9 6.5h11M9 12h11M9 17.5h11M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01" />
  ),
  close: <path d="m7 7 10 10M17 7 7 17" />,
  pin: (
    <>
      <path d="M18.5 10.2c0 4.6-6.5 10.3-6.5 10.3s-6.5-5.7-6.5-10.3a6.5 6.5 0 0 1 13 0Z" />
      <circle cx="12" cy="10" r="2.2" />
    </>
  ),
  unplaced: (
    <>
      <path d="M18.5 10.2c0 4.6-6.5 10.3-6.5 10.3s-6.5-5.7-6.5-10.3a6.5 6.5 0 0 1 13 0Z" />
      <path d="M10.2 8.6a1.9 1.9 0 1 1 2.6 1.8c-.5.2-.8.6-.8 1.1v.4M12 13.9v.1" />
    </>
  ),
  online: (
    <>
      <rect x="3.5" y="5" width="17" height="11.5" rx="1.5" />
      <path d="M9 20h6m-3-3.5V20" />
    </>
  ),
  external: (
    <>
      <path d="M14 5h5v5m0-5-8 8" />
      <path d="M18 14v4a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h4" />
    </>
  ),
  calendar: (
    <>
      <rect x="4" y="5.5" width="16" height="14" rx="2" />
      <path d="M8 3.5v4m8-4v4M4 10h16" />
    </>
  ),
  people: (
    <>
      <circle cx="9" cy="9" r="3" />
      <path d="M3.5 19c.6-3 2.8-4.5 5.5-4.5s4.9 1.5 5.5 4.5M16 6.5a2.6 2.6 0 0 1 0 5.2M17.5 14.6c1.6.5 2.6 1.9 3 4.4" />
    </>
  ),
  ticket: (
    <>
      <path d="M4 8V6.5A1.5 1.5 0 0 1 5.5 5h13A1.5 1.5 0 0 1 20 6.5V8a2 2 0 0 0 0 4v1.5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 13.5V12a2 2 0 0 0 0-4Z" />
      <path d="M14 5v10" strokeDasharray="1.5 2" />
    </>
  ),
  flask: (
    <>
      <path d="M9.5 3.5h5M10.5 3.5v5l-5 9.2A1.5 1.5 0 0 0 6.8 20h10.4a1.5 1.5 0 0 0 1.3-2.3l-5-9.2v-5" />
      <path d="M8 14h8" />
    </>
  ),
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {PATHS[name]}
    </svg>
  );
}
