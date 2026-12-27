import type { ComponentProps } from "react";

export function IconButton({
  title,
  ...props
}: ComponentProps<"button"> & { title: string }) {
  return (
    <button
      type="button"
      className="icon"
      title={title}
      aria-label={title}
      {...props}
    />
  );
}
