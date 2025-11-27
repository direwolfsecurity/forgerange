"use client";

import * as React from "react";
import {
  Sheet,
  SheetTrigger,
  SheetClose,
  SheetContent,
  SheetHeader,
  SheetFooter,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet";

export const Drawer = Sheet;
export const DrawerTrigger = SheetTrigger;
export const DrawerClose = SheetClose;

/* Bottom drawer content */
export const DrawerContent = React.forwardRef<
  React.ElementRef<typeof SheetContent>,
  React.ComponentPropsWithoutRef<typeof SheetContent>
>(({ className, ...props }, ref) => (
  <SheetContent
    ref={ref}
    side="bottom"
    className={className}
    {...props}
  />
));
DrawerContent.displayName = "DrawerContent";

/* Re-export header/footer/title */
export { SheetHeader as DrawerHeader };
export { SheetFooter as DrawerFooter };
export { SheetTitle as DrawerTitle };
export { SheetDescription as DrawerDescription };
