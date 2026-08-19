import { Link, useLocation } from 'react-router-dom';
import { Logo } from '@/components/brand/Logo';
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
    { name: 'Launchpad', path: '/launchpad' },
  ];

  return (
    <nav className="fixed top-0 left-0 right-0 h-14 bg-background border-b border-border z-50 px-4 flex items-center justify-between">
      <div className="flex items-center gap-6">
        <Link to="/" className="flex items-center group">
          <Logo size={20} />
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
