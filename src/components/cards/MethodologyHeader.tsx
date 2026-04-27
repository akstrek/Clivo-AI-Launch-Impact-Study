interface MethodologyHeaderProps {
  title: string;
  description: string;
  details: {
    label: string;
    value: string;
  }[];
}

const MethodologyHeader = ({ title, description, details }: MethodologyHeaderProps) => {
  return (
    <div className="bg-surface p-6 border-b border-border flex flex-col gap-6">
      <div className="max-w-2xl">
        <h1 className="text-[20px] font-bold font-mono text-accent uppercase tracking-tight mb-2">
          {title}
        </h1>
        <p className="text-[13px] text-foreground font-sans leading-relaxed">
          {description}
        </p>
      </div>

      <div className="flex gap-12">
        {details.map((detail) => (
          <div key={detail.label} className="flex flex-col gap-1">
            <span className="text-[10px] font-medium uppercase tracking-[0.05em] text-muted">
              {detail.label}
            </span>
            <span className="text-[13px] font-medium text-foreground">
              {detail.value}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
};

export default MethodologyHeader;
