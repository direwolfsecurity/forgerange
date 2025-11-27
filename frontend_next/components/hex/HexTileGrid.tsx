import { cn } from "@/lib/utils";

export function HexTileGrid({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        `
        grid
        grid-cols-[repeat(auto-fill,minmax(13rem,1fr))]
        gap-8
        place-items-center
        `,
        className
      )}
    >
      {children}
    </div>
  );
}
