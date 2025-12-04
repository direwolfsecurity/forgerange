"use client";

import { cn } from "@/lib/utils";
import { ChevronLeft, ChevronRight } from "lucide-react";

type PaginationProps = {
  page: number;          // current page, 1-indexed
  pageSize: number;      // results per page
  total: number;         // total items
  onPageChange: (page: number) => void;
  className?: string;
};

export function Pagination({
  page,
  pageSize,
  total,
  onPageChange,
  className,
}: PaginationProps) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  const goTo = (p: number) => {
    if (p >= 1 && p <= totalPages) onPageChange(p);
  };

  const pages = getPageNumbers(page, totalPages);

  return (
    <div
      className={cn(
        `
        flex items-center justify-between mt-6
        text-fr-text-muted text-sm
        `,
        className
      )}
    >
      {/* Left side: total count */}
      <div>
        Showing{" "}
        <span className="text-fr-text">
          {Math.min(total, (page - 1) * pageSize + 1)}
        </span>{" "}
        –{" "}
        <span className="text-fr-text">
          {Math.min(total, page * pageSize)}
        </span>{" "}
        of{" "}
        <span className="text-fr-text">{total}</span>
      </div>

      {/* Right side: pager */}
      <div className="flex items-center gap-2">
        {/* Prev */}
        <button
          disabled={page === 1}
          onClick={() => goTo(page - 1)}
          className={cn(
            baseBtn,
            page === 1 && "opacity-40 cursor-not-allowed"
          )}
        >
          <ChevronLeft className="h-4 w-4" />
        </button>

        {/* Page numbers */}
        {pages.map((p, i) =>
          p === "…" ? (
            <span key={`ellipsis-${i}`} className="px-2 text-fr-text-muted">
              …
            </span>
          ) : (
            <button
              key={p}
              onClick={() => goTo(p)}
              className={cn(
                baseBtn,
                p === page &&
                  "bg-fr-gradient text-slate-950 shadow-fr-soft"
              )}
            >
              {p}
            </button>
          )
        )}

        {/* Next */}
        <button
          disabled={page === totalPages}
          onClick={() => goTo(page + 1)}
          className={cn(
            baseBtn,
            page === totalPages && "opacity-40 cursor-not-allowed"
          )}
        >
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}

/* Shared button style */
const baseBtn = `
  h-8 min-w-8 px-3 
  rounded-md
  bg-fr-bg-alt/60 
  border border-fr-border
  text-fr-text
  hover:bg-fr-bg-alt
  hover:border-fr-blue
  transition-all
  flex items-center justify-center
`;

/* ============================================================
   Fixed Version: Always Returns
   ============================================================ */

function getPageNumbers(
  current: number,
  total: number
): (number | "…")[] {
  const pages: (number | "…")[] = [];

  // If few pages → return all
  if (total <= 7) {
    for (let i = 1; i <= total; i++) pages.push(i);
    return pages;
  }

  const showLeft = current > 4;
  const showRight = current < total - 3;

  pages.push(1);

  if (showLeft) pages.push("…");

  const start = Math.max(2, current - 1);
  const end = Math.min(total - 1, current + 1);

  for (let p = start; p <= end; p++) pages.push(p);

  if (showRight) pages.push("…");

  pages.push(total);

  return pages; // <-- Always returns
}
