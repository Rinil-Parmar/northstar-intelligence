import type { ButtonHTMLAttributes, ReactNode } from "react";

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-md border bg-canvas ${className}`}>{children}</div>;
}

export function SectionHeader({ title, subtitle }: { title: string; subtitle: string }) {
  return (
    <div className="mb-5">
      <h1 className="font-display text-xl font-semibold tracking-tight text-ink">{title}</h1>
      <p className="mt-1 text-[13px] text-muted">{subtitle}</p>
    </div>
  );
}

export function Mono({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <span className={`font-mono tabular-nums ${className}`}>{children}</span>;
}

type Tone = "neutral" | "emerald" | "crimson" | "cobalt" | "amber";

const TONES: Record<Tone, string> = {
  neutral: "bg-panel text-muted border-hairline",
  emerald: "bg-emerald/10 text-emerald border-emerald/25",
  crimson: "bg-crimson/10 text-crimson-ink border-crimson/25",
  cobalt: "bg-cobalt/10 text-cobalt border-cobalt/25",
  amber: "bg-amber/10 text-amber border-amber/25",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${TONES[tone]}`}
    >
      {children}
    </span>
  );
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "ghost" | "crimson";
};

export function Button({ variant = "primary", className = "", ...props }: ButtonProps) {
  const base =
    "inline-flex items-center justify-center rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt focus-visible:ring-offset-1 disabled:opacity-40 disabled:pointer-events-none";
  const styles =
    variant === "crimson"
      ? "bg-crimson text-white hover:bg-crimson-ink"
      : variant === "ghost"
        ? "border bg-canvas text-ink hover:bg-panel"
        : "bg-ink text-white hover:bg-ink/90";
  return <button className={`${base} ${styles} ${className}`} {...props} />;
}
