import clsx from "clsx";
import type { ComponentProps, ReactNode } from "react";

/** Text input (style guide p.3: visible labels, 1px borders, 7px corners, 3px focus outline). */
export function Input({ className, ...rest }: ComponentProps<"input">) {
  return <input className={clsx("input", className)} {...rest} />;
}

/** Native select: keyboard-accessible and consistent with the reference screens' filters. */
export function Select({ className, ...rest }: ComponentProps<"select">) {
  return <select className={clsx("select", className)} {...rest} />;
}

export function Textarea({ className, ...rest }: ComponentProps<"textarea">) {
  return <textarea className={clsx("textarea", className)} {...rest} />;
}

export function Checkbox({ label, ...rest }: ComponentProps<"input"> & { label: ReactNode }) {
  return (
    <label className="checkbox">
      <input type="checkbox" {...rest} /> {label}
    </label>
  );
}
