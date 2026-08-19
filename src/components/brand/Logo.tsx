/**
 * Clivo brand mark -- concept "1D: Interval as I" (see
 * Clivo-Logo-Design-Concept/README.md for the full spec this implements).
 * The mark is a point estimate inside its confidence interval, standing in
 * for the letter I in the CLIVO wordmark -- it replaces the I, it never sits
 * beside the word. High-fidelity geometry/weights/colors per the handoff;
 * this app is dark-only, so only the dark ink/accent variant is implemented
 * (the light-surface variant in the handoff has no consumer here).
 */

const INK = '#FEFFFC';
const ACCENT = '#C8F135';
const WHISKER_OPACITY = 0.45;

/** Standalone mark (favicon, loading state, avatar). Below 20px the 3px
 * whiskers disappear, so a thickened small-size variant swaps in -- both
 * geometries are the exact paths from the handoff's two SVG assets. */
export function LogoMark({ size = 24, className }: { size?: number; className?: string }) {
  const small = size < 20;
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      role="img"
      aria-label="Clivo"
      className={className}
    >
      {small ? (
        <>
          <path d="M20 15C27 26 27 38 20 49" stroke={INK} strokeOpacity={0.5} strokeWidth={6} strokeLinecap="round" />
          <path d="M44 15C37 26 37 38 44 49" stroke={INK} strokeOpacity={0.5} strokeWidth={6} strokeLinecap="round" />
          <path d="M32 6V58" stroke={ACCENT} strokeWidth={8} strokeLinecap="round" />
        </>
      ) : (
        <>
          <path d="M21 17C27 26 27 38 21 47" stroke={INK} strokeOpacity={WHISKER_OPACITY} strokeWidth={3} strokeLinecap="round" />
          <path d="M43 17C37 26 37 38 43 47" stroke={INK} strokeOpacity={WHISKER_OPACITY} strokeWidth={3} strokeLinecap="round" />
          <path d="M32 8V56" stroke={ACCENT} strokeWidth={5} strokeLinecap="round" />
        </>
      )}
    </svg>
  );
}

interface LogoProps {
  /** Wordmark font-size in px -- every other dimension (mark size, margins,
   * tracking) derives from this in em units, per the handoff's lockup table. */
  size?: number;
  className?: string;
}

/** Full lockup: CL + mark (as the I) + VO, JetBrains Mono 500, uppercase,
 * 0.12em tracking. Reference geometry is the handoff's 38px example (mark
 * 34x56, 6px side margins); scaled here to an arbitrary `size` by the same
 * ratios (34/38, 56/38, 6/38) rather than the rounded 0.895em/1.474em/0.158em
 * table values, to avoid compounding rounding at small sizes like the 14px
 * topbar default. */
export function Logo({ size = 14, className }: LogoProps) {
  const markWidth = (size * 34) / 38;
  const markHeight = (size * 56) / 38;
  const margin = (size * 6) / 38;

  return (
    <span
      role="img"
      aria-label="Clivo"
      className={className}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        fontFamily: 'var(--font-mono)',
        fontSize: size,
        fontWeight: 500,
        letterSpacing: '0.12em',
        lineHeight: 1,
        color: INK,
      }}
    >
      <span aria-hidden="true">CL</span>
      <svg
        width={markWidth}
        height={markHeight}
        viewBox="0 0 40 64"
        fill="none"
        aria-hidden="true"
        style={{ margin: `0 ${margin}px`, flexShrink: 0 }}
        preserveAspectRatio="xMidYMid meet"
      >
        <path d="M9 17C15 26 15 38 9 47" stroke={INK} strokeOpacity={WHISKER_OPACITY} strokeWidth={3} strokeLinecap="round" />
        <path d="M31 17C25 26 25 38 31 47" stroke={INK} strokeOpacity={WHISKER_OPACITY} strokeWidth={3} strokeLinecap="round" />
        <path d="M20 8V56" stroke={ACCENT} strokeWidth={5} strokeLinecap="round" />
      </svg>
      <span aria-hidden="true">VO</span>
    </span>
  );
}
