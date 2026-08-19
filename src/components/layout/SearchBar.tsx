import { KeyboardEvent, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search } from 'lucide-react';
import { Input } from '@/components/ui/input';

const SearchBar = () => {
  const [value, setValue] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  // The `/` kbd hint promises a global jump-to-search shortcut — honor it.
  useEffect(() => {
    const onKeyDown = (e: globalThis.KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isTyping = target && ['INPUT', 'TEXTAREA'].includes(target.tagName);
      if (e.key === '/' && !isTyping) {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const runSearch = () => {
    const q = value.trim();
    if (!q) return;
    navigate(`/corpus?q=${encodeURIComponent(q)}`);
    setValue('');
    inputRef.current?.blur();
  };

  const handleKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') runSearch();
    if (e.key === 'Escape') inputRef.current?.blur();
  };

  return (
    <div className="relative group w-80">
      <div className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground group-focus-within:text-accent transition-colors">
        <Search size={16} />
      </div>
      <Input
        ref={inputRef}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={handleKey}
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
