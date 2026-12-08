import { useState } from 'react';

// A native select with a chevron that turns over while the list is open.
// Browsers don't report "open", so it is tracked from the clicks and keys
// that open and close the list.
export default function Select({ className = '', onChange, onBlur, onKeyDown, onPointerDown, children, ...rest }) {
  const [open, setOpen] = useState(false);
  return (
    <span className={`select-wrap${open ? ' open' : ''} ${className}`}>
      <select
        {...rest}
        onPointerDown={(e) => { setOpen((o) => !o); onPointerDown && onPointerDown(e); }}
        onKeyDown={(e) => {
          if (e.key === 'Escape' || e.key === 'Tab') setOpen(false);
          else if (e.key === ' ' || e.key === 'Enter' || (e.altKey && e.key === 'ArrowDown')) setOpen(true);
          onKeyDown && onKeyDown(e);
        }}
        onChange={(e) => { setOpen(false); onChange && onChange(e); }}
        onBlur={(e) => { setOpen(false); onBlur && onBlur(e); }}
      >
        {children}
      </select>
      <svg className="chev" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 4.5 6 7.5 9 4.5" /></svg>
    </span>
  );
}
