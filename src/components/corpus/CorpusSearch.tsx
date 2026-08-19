import { Search } from 'lucide-react';
import { Input } from '@/components/ui/input';
import { KeyboardEvent } from 'react';

interface Props {
  value: string;
  onChange: (v: string) => void;
  onSearch: () => void;
}

const CorpusSearch = ({ value, onChange, onSearch }: Props) => {
  const handleKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') onSearch();
  };

  return (
    <div className="relative group w-full">
      <div className="absolute left-4 top-1/2 -translate-y-1/2 text-muted-foreground group-focus-within:text-accent transition-colors">
        <Search size={20} />
      </div>
      <Input
        value={value}
        onChange={e => onChange(e.target.value)}
        onKeyDown={handleKey}
        placeholder="Search corpus (e.g. 'GPT-5 pricing reaction', 'GitHub sentiment delay')..."
        className="pl-12 pr-4 h-14 bg-surface border-border focus-visible:ring-1 focus-visible:ring-accent focus-visible:border-accent text-[15px] font-sans placeholder:text-muted-foreground rounded-none border-b-2"
      />
    </div>
  );
};

export default CorpusSearch;
