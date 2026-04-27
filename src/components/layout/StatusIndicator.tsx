const StatusIndicator = () => {
  // Mock status: logic can be added later
  const isLive = true;

  return (
    <div className="flex items-center gap-2 pointer-events-none">
      <div className={`w-1.5 h-1.5 rounded-full ${isLive ? 'bg-healthy animate-pulse' : 'bg-warning'}`} />
      <span className="font-mono text-[11px] text-muted-foreground uppercase tracking-wider">
        {isLive ? 'Live' : 'Syncing'}
      </span>
    </div>
  );
};

export default StatusIndicator;
