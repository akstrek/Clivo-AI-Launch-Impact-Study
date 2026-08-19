import React from 'react';
import { Popover } from '@base-ui/react/popover';
import { cn } from '@/lib/utils';

export interface GlossaryTermProps {
  /** The technical term, shown as the popover's title (e.g. "R²", "parallel trends"). */
  term: string;
  /** Plain-language explanation shown in the popover body. */
  definition: string;
  /** Inline trigger text/element the term wraps — rendered as an inline `<span>`, not a
   *  block-level button, so it can sit inside a sentence without breaking line-height/flow. */
  children: React.ReactNode;
  className?: string;
}

const GlossaryTerm: React.FC<GlossaryTermProps> = ({ term, definition, children, className }) => {
  return (
    <Popover.Root>
      <Popover.Trigger
        openOnHover
        delay={150}
        nativeButton={false}
        render={<span />}
        className={cn(
          'inline cursor-help border-b border-dotted border-muted-foreground text-inherit hover:text-accent hover:border-accent',
          className
        )}
      >
        {children}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner sideOffset={6} className="z-50">
          <Popover.Popup className="max-w-[280px] bg-surface-2 border border-border-strong p-3 shadow-md">
            <Popover.Title className="block text-[10px] font-mono font-bold uppercase tracking-wider text-accent mb-1">
              {term}
            </Popover.Title>
            <Popover.Description className="block text-[12px] text-foreground font-sans leading-relaxed">
              {definition}
            </Popover.Description>
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  );
};

export default GlossaryTerm;
