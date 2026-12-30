import {getSessionCookie} from 'better-auth/cookies';
import {type NextRequest, NextResponse} from 'next/server';

// Optimistic check only: sends visitors with no session cookie to sign in before any rendering.
// The real check happens in the studio layout, and FastAPI checks every API call on its own.
export function proxy(request: NextRequest) {
  if (!getSessionCookie(request)) {
    return NextResponse.redirect(new URL('/sign-in', request.url));
  }
  return NextResponse.next();
}

export const config = {
  matcher: ['/projects/:path*', '/voices/:path*', '/settings/:path*'],
};
