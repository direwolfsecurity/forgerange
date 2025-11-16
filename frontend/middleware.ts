import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export function middleware(req: NextRequest) {
  // For now: allow front-end pages to handle auth  
  // We'll enforce server-side auth once we move JWT → cookies

  return NextResponse.next();
}

export const config = {
  matcher: ["/admin/:path*"],
};
