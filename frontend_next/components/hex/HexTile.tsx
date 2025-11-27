"use client";

import Image from "next/image";
import { cn } from "@/lib/utils";

type HexTileProps = {
  title: string;
  subtitle?: string;
  badge?: string;
  difficulty?: "easy" | "medium" | "hard" | "legendary";
  iconSrc?: string;
  className?: string;
  onClick?: () => void;
};

export function HexTile({
  title,
  subtitle,
  badge,
  difficulty,
  iconSrc,
  className,
  onClick,
}: HexTileProps) {
  /* Difficulty colors from ForgeRange brand */
  const difficultyColor =
    difficulty === "easy"
      ? "text-fr-success"
      : difficulty === "hard"
      ? "text-fr-error"
      : difficulty === "legendary"
      ? "text-purple-400"
      : "text-fr-warning";

  return (
    <button
      onClick={onClick}
      className={cn(
        `
        relative hex
        bg-fr-card/90
        border border-fr-border
        shadow-fr-soft
        backdrop-blur-md
        transition-all

        hover:-translate-y-1 
        hover:shadow-fr-glow 
        hover:border-fr-blue
        active:scale-[0.97]

        w-52 h-52 
        p-4
        flex flex-col justify-between
        `,
        className
      )}
    >
      {/* Gradient edge */}
      <div
        className="
          pointer-events-none absolute inset-0 hex 
          border border-fr-border 
        "
      />

      {/* Top Row: badge + difficulty */}
      <div className="flex justify-between items-center text-xs text-fr-text-muted">
        {badge && (
          <span className="uppercase tracking-wide text-fr-text-muted">
            {badge}
          </span>
        )}

        {difficulty && (
          <span className={cn("font-bold uppercase", difficultyColor)}>
            {difficulty}
          </span>
        )}
      </div>

      {/* Center icon or image */}
      <div className="flex flex-1 items-center justify-center">
        {iconSrc ? (
          <Image
            src={iconSrc}
            alt={title}
            width={60}
            height={60}
            className="opacity-80"
          />
        ) : (
          <div className="hex h-14 w-14 bg-fr-gradient opacity-70" />
        )}
      </div>

      {/* Titles */}
      <div>
        <h3 className="text-fr-text font-semibold text-sm line-clamp-2">
          {title}
        </h3>
        {subtitle && (
          <p className="text-xs text-fr-text-muted line-clamp-2 mt-0.5">
            {subtitle}
          </p>
        )}
      </div>
    </button>
  );
}
