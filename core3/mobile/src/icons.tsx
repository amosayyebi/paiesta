import type { SVGProps } from 'react';

const paths = {
  chat: 'M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l1.8-3.6A8.5 8.5 0 1 1 21 11.5Z',
  spaces: 'M4 4h7v7H4zM15 4h5v7h-5zM4 15h7v5H4zM15 15h5v5h-5z',
  user: 'M20 21v-2a7 7 0 0 0-7-7h-2a7 7 0 0 0-7 7v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z',
  arrow: 'm5 12 14 0m-6-6 6 6-6 6',
  up: 'M12 19V5m-6 6 6-6 6 6',
  chevron: 'm9 18 6-6-6-6',
  down: 'm6 9 6 6 6-6',
  plus: 'M12 5v14M5 12h14',
  close: 'm6 6 12 12M6 18 18 6',
  tune: 'M4 7h16M4 17h16M8 4v6m8 4v6',
  spark: 'M12 2l2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5L12 2Z',
  check: 'm5 12 4 4L19 6',
  shield: 'm12 3 8 3v6c0 4-4 7-8 9-4-2-8-5-8-9V6l8-3Zm-3 9 2 2 4-4',
  globe: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20ZM2 12h20M12 2c-5 5-5 15 0 20m0-20c5 5 5 15 0 20',
  copy: 'M9 9h11v12H9zM15 9V3H3v12h6',
  stop: 'M6 6h12v12H6z',
  refresh: 'M20 10a8 8 0 0 0-14-5L3 8m0-5v5h5m-4 6a8 8 0 0 0 14 5l3-3m0 5v-5h-5',
  logout: 'M10 4H4v16h6m3-13 5 5-5 5m-4-5h9',
  bulb: 'M9 18h6m-6 3h6M9 15a6 6 0 1 1 6 0v3H9Z',
  feather: 'M20 4c-8-2-15 4-15 12l-2 5 5-2c8 0 14-7 12-15ZM5 19 16 8',
  chart: 'M4 4v16h16M8 16l5-5 3 3 4-6',
  book: 'M3 5h6c2 0 3 1 3 3v13c0-2-1-3-3-3H3zM21 5h-6c-2 0-3 1-3 3v13c0-2 1-3 3-3h6z',
  eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7Zm10 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z',
} as const;

export type IconName = keyof typeof paths;
export function Icon({ name, ...props }: SVGProps<SVGSVGElement> & { name: IconName }) {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}><path d={paths[name]} /></svg>;
}
