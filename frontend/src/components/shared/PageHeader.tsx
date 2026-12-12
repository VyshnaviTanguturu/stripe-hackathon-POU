import { cn } from "@/lib/cn";

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  className?: string;
  actions?: React.ReactNode;
}

export function PageHeader({
  title,
  subtitle,
  className,
  actions,
}: PageHeaderProps) {
  return (
    <div className={cn("mb-6", className)}>
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-t-primary">{title}</h1>
        {actions && <div className="flex items-center gap-2">{actions}</div>}
      </div>
      {subtitle && (
        <p className="mt-1 text-sm text-t-muted">{subtitle}</p>
      )}
    </div>
  );
}
