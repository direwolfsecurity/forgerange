import * as React from "react";
import { cn } from "@/lib/utils";

/* ============================================================
   TABLE ROOT
   ============================================================ */
const Table = React.forwardRef<
  HTMLTableElement,
  React.HTMLAttributes<HTMLTableElement>
>(({ className, ...props }, ref) => (
  <div className="relative w-full overflow-auto">
    <table
      ref={ref}
      className={cn(
        `
        w-full caption-bottom text-sm 
        border-collapse 
        text-fr-text
        `,
        className
      )}
      {...props}
    />
  </div>
));
Table.displayName = "Table";

/* ============================================================
   TABLE HEADER
   ============================================================ */
const TableHeader = React.forwardRef<
  HTMLTableSectionElement,
  React.HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => (
  <thead
    ref={ref}
    className={cn(
      `
      bg-fr-bg-alt/60 
      border-b border-fr-border/60
      `,
      className
    )}
    {...props}
  />
));
TableHeader.displayName = "TableHeader";

/* ============================================================
   TABLE BODY
   ============================================================ */
const TableBody = React.forwardRef<
  HTMLTableSectionElement,
  React.HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => (
  <tbody ref={ref} className={cn(className)} {...props} />
));
TableBody.displayName = "TableBody";

/* ============================================================
   TABLE FOOTER
   ============================================================ */
const TableFooter = React.forwardRef<
  HTMLTableSectionElement,
  React.HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => (
  <tfoot
    ref={ref}
    className={cn(
      `
      bg-fr-bg-alt
      font-medium 
      border-t border-fr-border/60
      text-fr-text
      `,
      className
    )}
    {...props}
  />
));
TableFooter.displayName = "TableFooter";

/* ============================================================
   TABLE ROW
   ============================================================ */
const TableRow = React.forwardRef<
  HTMLTableRowElement,
  React.HTMLAttributes<HTMLTableRowElement>
>(({ className, ...props }, ref) => (
  <tr
    ref={ref}
    className={cn(
      `
      transition-colors

      hover:bg-fr-bg-alt/40

      data-[state=selected]:bg-fr-blue/10
      border-b border-fr-border/40
      `,
      className
    )}
    {...props}
  />
));
TableRow.displayName = "TableRow";

/* ============================================================
   TABLE HEAD CELL
   ============================================================ */
const TableHead = React.forwardRef<
  HTMLTableCellElement,
  React.ThHTMLAttributes<HTMLTableCellElement>
>(({ className, ...props }, ref) => (
  <th
    ref={ref}
    className={cn(
      `
      h-10 px-4 text-left 
      font-medium 
      text-fr-text-muted 
      uppercase tracking-wide text-[11px]
      select-none
      `,
      className
    )}
    {...props}
  />
));
TableHead.displayName = "TableHead";

/* ============================================================
   TABLE CELL (td)
   ============================================================ */
const TableCell = React.forwardRef<
  HTMLTableCellElement,
  React.TdHTMLAttributes<HTMLTableCellElement>
>(({ className, ...props }, ref) => (
  <td
    ref={ref}
    className={cn(
      `
      px-4 py-2 
      text-fr-text
      whitespace-nowrap
      `,
      className
    )}
    {...props}
  />
));
TableCell.displayName = "TableCell";

/* ============================================================
   TABLE CAPTION
   ============================================================ */
const TableCaption = React.forwardRef<
  HTMLTableCaptionElement,
  React.HTMLAttributes<HTMLTableCaptionElement>
>(({ className, ...props }, ref) => (
  <caption
    ref={ref}
    className={cn(
      `
      mt-4 text-sm text-fr-text-muted
      `,
      className
    )}
    {...props}
  />
));
TableCaption.displayName = "TableCaption";

export {
  Table,
  TableHeader,
  TableBody,
  TableFooter,
  TableRow,
  TableHead,
  TableCell,
  TableCaption,
};
