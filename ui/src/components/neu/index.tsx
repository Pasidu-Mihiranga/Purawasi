/**
 * Soft UI primitives (plan §11.2). Everything composes from these so no
 * component hand-writes raw shadow strings.
 */
import { forwardRef } from "react";
import type { ButtonHTMLAttributes, HTMLAttributes, InputHTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

export function Surface({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("bg-base", className)} {...props} />;
}

export function NeuCard({
  className,
  children,
  ...props
}: HTMLAttributes<HTMLDivElement> & { children: ReactNode }) {
  return (
    <div
      className={cn(
        "bg-base rounded-neu shadow-neu p-8 transition-all duration-300 ease-out",
        "hover:-translate-y-0.5 hover:shadow-neu-hover",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}

type NeuButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary";
};

export const NeuButton = forwardRef<HTMLButtonElement, NeuButtonProps>(
  ({ className, variant = "secondary", children, ...props }, ref) => (
    <button
      ref={ref}
      className={cn(
        "rounded-2xl px-6 py-3 font-display font-semibold transition-all duration-300 ease-out",
        "shadow-neu hover:-translate-y-px hover:shadow-neu-hover active:translate-y-0.5 active:shadow-neu-inset-sm",
        "disabled:opacity-50 disabled:pointer-events-none min-h-12",
        variant === "primary" ? "bg-accent text-white" : "bg-base text-foreground",
        className,
      )}
      {...props}
    >
      {children}
    </button>
  ),
);
NeuButton.displayName = "NeuButton";

export const NeuInput = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => (
    <input
      ref={ref}
      className={cn(
        "w-full rounded-2xl bg-base px-5 py-3 text-foreground placeholder:text-placeholder",
        "shadow-neu-inset focus:shadow-neu-inset-deep transition-all duration-300 outline-none",
        className,
      )}
      {...props}
    />
  ),
);
NeuInput.displayName = "NeuInput";

export function IconWell({
  className,
  children,
  ...props
}: HTMLAttributes<HTMLDivElement> & { children: ReactNode }) {
  return (
    <div
      className={cn(
        "grid place-items-center rounded-2xl bg-base shadow-neu-inset-deep h-12 w-12 text-accent",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}
