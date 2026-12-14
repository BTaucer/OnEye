import Link from "next/link";
import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "danger" | "ghost" | "yellow";

const variants: Record<Variant, string> = {
  primary: "bg-teal text-navy hover:bg-teal-300",
  yellow: "bg-yellow text-navy hover:brightness-110",
  secondary: "bg-navy-600 text-ink border-2 border-teal hover:bg-navy-500",
  danger: "bg-navy text-danger border-2 border-danger hover:bg-navy-700",
  ghost: "bg-transparent text-teal-300 hover:bg-navy-700 underline underline-offset-4",
};

const base =
  "inline-flex min-h-12 min-w-12 items-center justify-center gap-2 rounded-xl px-5 py-2 text-base font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50";

type CommonProps = {
  variant?: Variant;
  fullWidth?: boolean;
  loading?: boolean;
  className?: string;
  children: ReactNode;
};

type ButtonProps = CommonProps & ButtonHTMLAttributes<HTMLButtonElement>;

/** Touch-friendly button (>=48px). Use `loading` to disable + show a busy state. */
export function Button({
  variant = "primary",
  fullWidth,
  loading,
  className,
  children,
  disabled,
  type = "button",
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`${base} ${variants[variant]} ${fullWidth ? "w-full" : ""} ${className ?? ""}`}
      {...rest}
    >
      {loading && (
        <span
          aria-hidden="true"
          className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent"
        />
      )}
      {children}
    </button>
  );
}

/** Same look as Button, rendered as a Next <Link>. */
export function ButtonLink({
  href,
  variant = "primary",
  fullWidth,
  className,
  children,
}: CommonProps & { href: string }) {
  return (
    <Link
      href={href}
      className={`${base} ${variants[variant]} ${fullWidth ? "w-full" : ""} ${className ?? ""}`}
    >
      {children}
    </Link>
  );
}
