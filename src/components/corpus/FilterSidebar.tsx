import { Checkbox } from '@/components/ui/checkbox';
import { Label } from '@/components/ui/label';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { Button } from '@/components/ui/button';
import { FacetCounts } from '@/types';

export interface CorpusFilters {
  launch_event: string | null;
  signal_source: string | null;
  time_window: string | null;
  sentiment: string | null;
}

// Exported so other corpus components (e.g. the overview panel's taxonomy
// legend) share this exact label/value mapping instead of re-declaring it.
export const LAUNCH_EVENTS = [
  { label: 'GPT-5',        value: 'gpt-5' },
  { label: 'Claude Opus 4',value: 'claude-opus-4' },
  { label: 'Gemini 3 Pro', value: 'gemini-3-pro' },
];

export const SIGNAL_SOURCES = [
  { label: 'GitHub',        value: 'github' },
  { label: 'Google Trends', value: 'trends' },
  { label: 'Hacker News',   value: 'hn' },
  { label: 'Web Coverage',  value: 'web' },
];

const TIME_WINDOWS = [
  { id: 'pre',    label: 'Pre-launch (4w)',   value: 'pre_launch' },
  { id: 'post4',  label: 'Post-launch (4w)',  value: 'post_launch_4w' },
  { id: 'post12', label: 'Post-launch (12w)', value: 'post_launch_12w' },
  { id: 'all',    label: 'All',               value: null },
];

interface Props {
  filters: CorpusFilters;
  onFiltersChange: (f: CorpusFilters) => void;
  onApply: () => void;
  /** Corpus-wide counts from the last search response (undefined before the
   * first search). When present, renders "(N)" next to each checkbox and
   * dims options with a zero count — a cheap way to show the 14-doc corpus's
   * shape without a dedicated endpoint. */
  facetCounts?: FacetCounts;
}

const FilterSidebar = ({ filters, onFiltersChange, onApply, facetCounts }: Props) => {
  const setLaunch = (value: string, checked: boolean) => {
    onFiltersChange({ ...filters, launch_event: checked ? value : null });
  };

  const setSource = (value: string, checked: boolean) => {
    onFiltersChange({ ...filters, signal_source: checked ? value : null });
  };

  const setTimeWindow = (value: string | null) => {
    onFiltersChange({ ...filters, time_window: value });
  };

  const currentTimeId = TIME_WINDOWS.find(t => t.value === filters.time_window)?.id ?? 'all';

  return (
    <div className="w-[280px] bg-surface border-r border-border h-full overflow-y-auto sticky top-14 flex flex-col p-6 gap-8">
      <div>
        <h3 className="text-card-label mb-4">Launch Event</h3>
        <div className="space-y-3">
          {LAUNCH_EVENTS.map((v) => {
            const count = facetCounts?.launch_event?.[v.value] ?? 0;
            const isZero = !!facetCounts && count === 0;
            return (
              <div key={v.value} className="flex items-center space-x-2">
                <Checkbox
                  id={`event-${v.value}`}
                  checked={filters.launch_event === v.value}
                  onCheckedChange={(c) => setLaunch(v.value, !!c)}
                  className="border-muted bg-surface-2 data-[state=checked]:bg-accent data-[state=checked]:text-background"
                />
                <Label
                  htmlFor={`event-${v.value}`}
                  className={`text-[12px] font-sans cursor-pointer ${isZero ? 'text-muted-foreground' : 'text-foreground'}`}
                >
                  {v.label}
                  {facetCounts && <span className="text-muted-2 font-mono text-[10px] ml-1">({count})</span>}
                </Label>
              </div>
            );
          })}
        </div>
      </div>

      <div>
        <h3 className="text-card-label mb-4">Signal Source</h3>
        <div className="space-y-3">
          {SIGNAL_SOURCES.map((v) => {
            const count = facetCounts?.signal_source?.[v.value] ?? 0;
            const isZero = !!facetCounts && count === 0;
            return (
              <div key={v.value} className="flex items-center space-x-2">
                <Checkbox
                  id={`source-${v.value}`}
                  checked={filters.signal_source === v.value}
                  onCheckedChange={(c) => setSource(v.value, !!c)}
                  className="border-muted bg-surface-2 data-[state=checked]:bg-accent data-[state=checked]:text-background"
                />
                <Label
                  htmlFor={`source-${v.value}`}
                  className={`text-[12px] font-sans cursor-pointer ${isZero ? 'text-muted-foreground' : 'text-foreground'}`}
                >
                  {v.label}
                  {facetCounts && <span className="text-muted-2 font-mono text-[10px] ml-1">({count})</span>}
                </Label>
              </div>
            );
          })}
        </div>
      </div>

      <div>
        <h3 className="text-card-label mb-4">Time Window</h3>
        <RadioGroup
          value={currentTimeId}
          onValueChange={(id) => {
            const found = TIME_WINDOWS.find(t => t.id === id);
            setTimeWindow(found?.value ?? null);
          }}
          className="space-y-3"
        >
          {TIME_WINDOWS.map((v) => (
            <div key={v.id} className="flex items-center space-x-2">
              <RadioGroupItem value={v.id} id={v.id} className="border-muted bg-surface-2 text-accent" />
              <Label htmlFor={v.id} className="text-[12px] font-sans text-foreground cursor-pointer">{v.label}</Label>
            </div>
          ))}
        </RadioGroup>
      </div>

      <div className="mt-4">
        <Button
          onClick={onApply}
          className="w-full bg-accent hover:bg-accent/90 text-background font-bold text-[13px] uppercase tracking-wider rounded-none h-10"
        >
          Apply Filters
        </Button>
      </div>
    </div>
  );
};

export default FilterSidebar;
