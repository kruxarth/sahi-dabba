// Inline icons (stroke follows currentColor) and the bin drawing used on answer cards.
const P = {
  leaf: '<path d="M5 19c0-8 5-13 14-14-1 9-6 14-14 14Z"/><path d="M5 19 13 11"/>',
  recycle: '<path d="m7 8 3-5 3 5"/><path d="M10 3 7.5 7.4"/><path d="M17 11l2.6 4.5A2 2 0 0 1 17.9 18.5H14"/><path d="m16 16-2 2.5 2 2.5"/><path d="M7.5 18.5H5.1a2 2 0 0 1-1.7-3L6 11"/><path d="m3.8 13 2.2-2 2.8.8"/>',
  wrap: '<rect x="4" y="6" width="16" height="12" rx="3"/><path d="M4 10h16M9 6v12"/>',
  hazard: '<path d="M12 3 2.5 20h19L12 3Z"/><path d="M12 10v4.5M12 17.5v.01"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
  speaker: '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  camera: '<path d="M4 8.5A1.5 1.5 0 0 1 5.5 7h2.3l1.5-2h5.4l1.5 2h2.3A1.5 1.5 0 0 1 20 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5z"/><circle cx="12" cy="13" r="3.5"/>',
  photo: '<rect x="3.5" y="5" width="17" height="14" rx="2"/><circle cx="9" cy="10" r="1.7"/><path d="m4 17 5-4.5 4 3.5 3-2.5 4.5 3.5"/>',
  grid: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
  list: '<path d="M8 6h12M8 12h12M8 18h12"/><path d="M4 6h.01M4 12h.01M4 18h.01"/>',
  chart: '<path d="M4 20V10M10 20V4M16 20v-7M21 20H3"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  shield: '<path d="M12 3 5 6v5c0 4.5 3 8 7 10 4-2 7-5.5 7-10V6z"/><path d="m9 12 2 2 4-4"/>',
  wifi: '<path d="M2 3l20 18"/><path d="M8.5 16.5a5 5 0 0 1 7 0M5 13a10 10 0 0 1 5-2.8M12 20h.01M19 13a10 10 0 0 0-2.3-1.6"/>',
};

export const icon = (name) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${P[name] || ''}</svg>`;

// A household dustbin in the stream's colour.
export const binSvg = (c) => `<svg viewBox="0 0 64 72" aria-hidden="true">
  <rect x="9" y="11" width="46" height="9" rx="3.5" fill="${c}"/>
  <rect x="25" y="5" width="14" height="8" rx="3" fill="none" stroke="${c}" stroke-width="3.2"/>
  <path d="M13 23h38l-3.6 42.4A4 4 0 0 1 43.4 69H20.6a4 4 0 0 1-4-3.6Z" fill="${c}"/>
  <path d="M25 31v29M32 31v29M39 31v29" stroke="#fff" stroke-opacity=".38" stroke-width="3" stroke-linecap="round"/>
</svg>`;
