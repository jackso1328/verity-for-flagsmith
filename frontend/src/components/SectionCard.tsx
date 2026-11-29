import type { ReactNode } from "react";

interface SectionCardProps {
  title: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
}

export function SectionCard({
  title,
  description,
  action,
  children,
}: SectionCardProps) {
  return (
    <section className="section-card">
      <div className="section-card-header">
        <div>
          <h2 className="section-card-title">{title}</h2>
          {description && <p className="section-card-desc">{description}</p>}
        </div>
        {action && <div>{action}</div>}
      </div>
      <div className="section-card-body">{children}</div>
    </section>
  );
}
