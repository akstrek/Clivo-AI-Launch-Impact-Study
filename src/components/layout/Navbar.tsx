import { Link, useLocation } from 'react-router-dom';
import SearchBar from './SearchBar';
import StatusIndicator from './StatusIndicator';

const Navbar = () => {
  const location = useLocation();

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
        <Link to="/" className="flex items-center gap-2 group">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" className="text-white group-hover:text-accent transition-colors">
            <path d="M12 2L14.5 9.5H22L16 14.5L18.5 22L12 17L5.5 22L8 14.5L2 9.5H9.5L12 2Z" fill="currentColor" />
          </svg>
          <span className="text-base font-semibold font-sans text-foreground">Clivo</span>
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
