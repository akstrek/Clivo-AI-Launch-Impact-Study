import { useEffect, useState } from 'react';
import { fetchHealth, API_CONFIGURED } from '@/lib/api';

const POLL_INTERVAL_MS = 30_000;

const StatusIndicator = () => {
  const [isLive, setIsLive] = useState(false);

  useEffect(() => {
    if (!API_CONFIGURED) {
      setIsLive(false);
      return;
    }

    let cancelled = false;

    const check = () => {
      fetchHealth()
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
