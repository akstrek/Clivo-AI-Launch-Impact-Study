import { Search } from 'lucide-react';
import { Input } from '@/components/ui/input';

const SearchBar = () => {
  return (
    <div className="relative group w-80">
      <div className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground group-focus-within:text-accent transition-colors">
        <Search size={16} />
      </div>
      <Input
        placeholder="Search corpus, signals, launches..."
        className="pl-10 pr-10 h-9 bg-surface border-border focus-visible:ring-1 focus-visible:ring-accent focus-visible:border-accent text-[13px] font-sans"
      />
      <div className="absolute right-3 top-1/2 -translate-y-1/2 flex items-center gap-1">
        <kbd className="px-1.5 py-0.5 rounded border border-border bg-surface-2 text-[10px] text-muted-foreground font-mono">
          /
        </kbd>
      </div>
    </div>
  );
};

export default SearchBar;
