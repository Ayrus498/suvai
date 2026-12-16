/** The Suvai Agent mark: a bowl with three curls of steam ("suvai" is Tamil for taste). Same drawing as src-tauri/icons/logo.svg (made by packaging/gen_logo.py). */
export function Logo({ size = 24, className }: { size?: number; className?: string }) {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width={size} height={size} className={className} role="img" aria-label="Suvai Agent" data-testid="logo">
      <rect width="1024" height="1024" rx="224" fill="#1C1A19"/><path d="M 372 470 C 318 420 426 376 372 318 C 344 286 366 252 384 226" fill="none" stroke="#FFE3B0" strokeWidth="46" strokeLinecap="round" strokeLinejoin="round"/><path d="M 512 452 C 452 392 572 336 512 270 C 482 236 504 196 524 164" fill="none" stroke="#FF6B45" strokeWidth="46" strokeLinecap="round" strokeLinejoin="round"/><path d="M 652 470 C 598 420 706 376 652 318 C 624 286 646 252 664 226" fill="none" stroke="#FFE3B0" strokeWidth="46" strokeLinecap="round" strokeLinejoin="round"/><rect x="392" y="806" width="240" height="56" rx="28" fill="#F5A524"/><path d="M 176 540 H 848 A 336 290 0 0 1 176 540 Z" fill="#F5A524"/><rect x="148" y="512" width="728" height="60" rx="30" fill="#FFC857"/>
    </svg>
  );
}
