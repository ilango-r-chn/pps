import clsx from "clsx";
import type { ButtonHTMLAttributes } from "react";

type Variant = "secondary" | "primary" | "ghost" | "link" | "danger";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: "md" | "sm";
}

export function Button({ variant = "secondary", size = "md", className, type = "button", ...rest }: ButtonProps) {
  return (
    <button
      type={type}
      className={clsx("btn", variant !== "secondary" && `btn-${variant}`, size === "sm" && "btn-sm", className)}
      {...rest}
    />
  );
}
