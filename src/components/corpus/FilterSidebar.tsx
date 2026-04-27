import { Checkbox } from '@/components/ui/checkbox';
import { Label } from '@/components/ui/label';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { Button } from '@/components/ui/button';

const FilterSidebar = () => {
  return (
    <div className="w-[280px] bg-surface border-r border-border h-full overflow-y-auto sticky top-14 flex flex-col p-6 gap-8">
      <div>
        <h3 className="text-card-label mb-4">Launch Event</h3>
        <div className="space-y-3">
          {['GPT-5', 'Claude Opus 4', 'Gemini 3 Pro', 'All'].map((v) => (
            <div key={v} className="flex items-center space-x-2">
              <Checkbox id={`event-${v}`} className="border-muted bg-surface-2 data-[state=checked]:bg-accent data-[state=checked]:text-background" />
              <Label htmlFor={`event-${v}`} className="text-[12px] font-sans text-foreground cursor-pointer">{v}</Label>
            </div>
          ))}
        </div>
      </div>

      <div>
        <h3 className="text-card-label mb-4">Signal Source</h3>
        <div className="space-y-3">
          {['GitHub', 'Google Trends', 'Hacker News', 'Web Coverage'].map((v) => (
            <div key={v} className="flex items-center space-x-2">
              <Checkbox id={`source-${v}`} className="border-muted bg-surface-2 data-[state=checked]:bg-accent data-[state=checked]:text-background" />
              <Label htmlFor={`source-${v}`} className="text-[12px] font-sans text-foreground cursor-pointer">{v}</Label>
            </div>
          ))}
        </div>
      </div>

      <div>
        <h3 className="text-card-label mb-4">Time Window</h3>
        <RadioGroup defaultValue="all" className="space-y-3">
          {[
            { id: 'pre', label: 'Pre-launch (4w)' },
            { id: 'launch', label: 'Launch week' },
            { id: 'post4', label: 'Post-launch (4w)' },
            { id: 'post12', label: 'Post-launch (12w)' },
            { id: 'all', label: 'All' },
          ].map((v) => (
            <div key={v.id} className="flex items-center space-x-2">
              <RadioGroupItem value={v.id} id={v.id} className="border-muted bg-surface-2 text-accent" />
              <Label htmlFor={v.id} className="text-[12px] font-sans text-foreground cursor-pointer">{v.label}</Label>
            </div>
          ))}
        </RadioGroup>
      </div>

      <div className="mt-4">
        <Button className="w-full bg-accent hover:bg-accent/90 text-background font-bold text-[13px] uppercase tracking-wider rounded-none h-10">
          Apply Filters
        </Button>
      </div>
    </div>
  );
};

export default FilterSidebar;
