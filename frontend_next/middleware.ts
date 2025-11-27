// frontend_next/middleware.ts
import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;

  // Protect /admin routes only
  if (pathname.startsWith("/admin")) {
    // MUST match FastAPI cookie name
    const cookie = request.cookies.get("session");

    if (!cookie) {
      const loginUrl = new URL("/login", request.url);
      return NextResponse.redirect(loginUrl);
    }
  }

  return NextResponse.next();
}

// Apply middleware only to /admin/** routes
export const config = {
  matcher: ["/admin/:path*"],
};
