"use client";

import { cn } from "@/lib/utils";
import { Button, type ButtonProps } from "@/components/ui/button";

type NeonVariant =
  | "blue"
  | "orange"
  | "green"
  | "yellow"
  | "red"
  | "brand";

interface NeonButtonProps extends ButtonProps {
  neon?: NeonVariant;
  solid?: boolean;
  hex?: boolean;
}

export function NeonButton({
  neon = "brand",
  solid = false,
  hex = false,
  className,
  ...props
}: NeonButtonProps) {
  const colorClass = `fr-btn-${neon}`;
  const base = solid ? "fr-btn fr-btn-solid" : "fr-btn";
  const hexShape = hex ? "fr-btn-hex" : "";

  return (
    <Button
      {...props}
      className={cn(base, colorClass, hexShape, className)}
    />
  );
}
