'use client';

import { useState, useId, type ReactNode } from 'react';
import { HelpCircle } from 'lucide-react';

export interface HelpTooltipProps {
  title: string;
  description: string;
  example?: string;
  position?: 'top' | 'bottom' | 'left' | 'right';
  children?: ReactNode;
  className?: string;
}

const POSITION_CLASSES: Record<'top' | 'bottom' | 'left' | 'right', string> = {
  top: 'bottom-full left-1/2 -translate-x-1/2 mb-2',
  bottom: 'top-full left-1/2 -translate-x-1/2 mt-2',
  left: 'right-full top-1/2 -translate-y-1/2 mr-2',
  right: 'left-full top-1/2 -translate-y-1/2 ml-2',
};

export function HelpTooltip({
  title,
  description,
  example,
  position = 'bottom',
  children,
  className = '',
}: HelpTooltipProps) {
  const [open, setOpen] = useState(false);
  const tooltipId = useId();
  const stretch = /\b(w-full|flex-1)\b/.test(className);

  return (
    <span
      className={`relative ${stretch ? 'flex items-stretch' : 'inline-flex items-center'} ${className}`}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
      onKeyDown={(e) => {
        if (e.key === 'Escape') setOpen(false);
      }}
    >
      {children ? (
        <span
          aria-describedby={open ? tooltipId : undefined}
          className={stretch ? 'flex w-full min-w-0 items-stretch' : 'inline-flex items-center'}
        >
          {children}
        </span>
      ) : (
        <span
          tabIndex={0}
          role="note"
          aria-label={`Help: ${title}`}
          aria-describedby={open ? tooltipId : undefined}
          className="inline-flex items-center justify-center text-slate-400 hover:text-cyan-300 cursor-help focus:outline-none focus:text-cyan-300"
        >
          <HelpCircle className="h-3.5 w-3.5" />
        </span>
      )}

      {open && (
        <span
          id={tooltipId}
          role="tooltip"
          className={`pointer-events-none fixed sm:absolute z-50 w-72 rounded-lg border border-slate-700 bg-slate-900/95 p-2.5 text-left shadow-2xl backdrop-blur transition-opacity duration-150 ${POSITION_CLASSES[position]}`}
        >
          <span className="block text-[11px] font-semibold text-cyan-300 mb-0.5">
            {title}
          </span>
          <span className="block text-[11px] leading-snug text-slate-200">
            {description}
          </span>
          {example && (
            <span className="mt-1.5 block rounded border border-slate-800 bg-slate-950 px-2 py-1 font-mono text-[10px] text-emerald-300 whitespace-pre-wrap">
              Ex: {example}
            </span>
          )}
        </span>
      )}
    </span>
  );
}
