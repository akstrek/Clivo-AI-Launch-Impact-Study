import { useEffect, useState } from 'react';
import { fetchEvents } from '@/lib/api';

const POLL_INTERVAL_MS = 30_000;

// Results/signals/events are pre-rendered static JSON (see
// scripts/build_static_api.py), not a live backend -- there is no process to
// health-check. This instead confirms the static data actually deployed
// alongside the app bundle, which is the one way that data can still go
// missing (e.g. public/data-api/ excluded from a deploy).
const StatusIndicator = () => {
  const [isLive, setIsLive] = useState(false);

  useEffect(() => {
    let cancelled = false;

    const check = () => {
      fetchEvents()
        .then(() => { if (!cancelled) setIsLive(true); })
        .catch(() => { if (!cancelled) setIsLive(false); });
    };

    check();
    const id = setInterval(check, POLL_INTERVAL_MS);
    return () => { cancelled = true; clearInterval(id); };
  }, []);

  return (
    <div className="flex items-center gap-2 pointer-events-none">
      <div className={`w-1.5 h-1.5 rounded-full ${isLive ? 'bg-healthy animate-pulse' : 'bg-warning'}`} />
      <span className="font-mono text-[11px] text-muted-foreground uppercase tracking-wider">
        {isLive ? 'Live' : 'Offline'}
      </span>
    </div>
  );
};

export default StatusIndicator;
