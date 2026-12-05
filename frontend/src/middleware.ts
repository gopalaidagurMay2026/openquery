// Clerk middleware disabled for development (no real keys configured)
// Re-enable when CLERK_DOMAIN and CLERK_SECRET_KEY are set in .env

// import { clerkMiddleware, createRouteMatcher } from '@clerk/nextjs/server';

// const isPublicRoute = createRouteMatcher([
//   '/',
//   '/sign-in(.*)',
//   '/sign-up(.*)',
//   '/api/health(.*)',
// ]);

// export default clerkMiddleware(async (auth, request) => {
//   if (!isPublicRoute(request)) {
//     await auth.protect();
//   }
// });

export default function middleware() {}

export const config = {
  matcher: [],
};
