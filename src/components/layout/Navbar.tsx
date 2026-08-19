import { useId } from 'react';
import { Link, useLocation } from 'react-router-dom';
import SearchBar from './SearchBar';
import StatusIndicator from './StatusIndicator';

const STAR_PATH = 'M12 2L14.5 9.5H22L16 14.5L18.5 22L12 17L5.5 22L8 14.5L2 9.5H9.5L12 2Z';

const Navbar = () => {
  const location = useLocation();
  const clipId = useId();

  const navLinks = [
    { name: 'Dashboard', path: '/' },
    { name: 'DiD', path: '/did' },
    { name: 'CausalImpact', path: '/causal-impact' },
    { name: 'Synthetic Control', path: '/synthetic-control' },
    { name: 'Corpus', path: '/corpus' },
  ];

  return (
    <nav className="fixed top-0 left-0 right-0 h-14 bg-background border-b border-border z-50 px-4 flex items-center justify-between">
      <div className="flex items-center gap-6">
        <Link to="/" className="flex items-center gap-[3.8px] group">
          <svg width="36" height="36" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" className="overflow-visible">
            <defs>
              {/* Diagonal from bottom-left to top-right corner: the lower-right
                  triangle gets the accent splash, the rest of the star stays white. */}
              <clipPath id={clipId}>
                <polygon points="0,24 24,0 24,24" />
              </clipPath>
            </defs>
            {/* Tilted around the same bottom-left corner (0,24) the split starts from,
                so the star leans left while that corner stays the fixed pivot point. */}
            <g transform="rotate(-20 0 24)">
              <path d={STAR_PATH} fill="white" />
              <path d={STAR_PATH} fill="var(--color-accent)" clipPath={`url(#${clipId})`} />
            </g>
          </svg>
          <span className="text-[18.4px] font-bold text-foreground" style={{ fontFamily: "'Outfit', sans-serif" }}>Clivo</span>
        </Link>
      </div>

      <div className="flex-1 max-w-md mx-8">
        <SearchBar />
      </div>

      <div className="flex items-center gap-6">
        <div className="flex items-center gap-4">
          {navLinks.map((link) => (
            <Link
              key={link.path}
              to={link.path}
              className={`text-[13px] font-medium transition-all hover:text-accent relative py-4 ${
                location.pathname === link.path ? 'text-accent' : 'text-foreground'
              }`}
            >
              {link.name}
              {location.pathname === link.path && (
                <div className="absolute bottom-0 left-0 right-0 h-[2px] bg-accent" />
              )}
            </Link>
          ))}
        </div>
        <div className="h-4 w-[1px] bg-border mx-2" />
        <StatusIndicator />
      </div>
    </nav>
  );
};

export default Navbar;
