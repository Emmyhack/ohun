import 'server-only';
import {betterAuth} from 'better-auth';
import {nextCookies} from 'better-auth/next-js';
import {emailOTP, jwt} from 'better-auth/plugins';
import {Pool} from 'pg';
import {env} from './env';
import {sendSignInCode} from './mail';
import {PRODUCT_NAME} from './product';

// Better Auth owns the auth schema (llm.txt section 5). FastAPI owns app.
export const auth = betterAuth({
  appName: PRODUCT_NAME,
  baseURL: env.appUrl,
  secret: env.authSecret(),
  database: new Pool({connectionString: env.databaseUrl(), options: '-c search_path=auth'}),
  trustedOrigins: [env.appUrl],
  socialProviders: env.googleClientId
    ? {google: {clientId: env.googleClientId, clientSecret: env.googleClientSecret}}
    : {},
  plugins: [
    emailOTP({
      otpLength: 6,
      expiresIn: 300,
      sendVerificationOTP: async ({email, otp}) => sendSignInCode(email, otp),
    }),
    // Short-lived JWT for the browser to call FastAPI; FastAPI checks it against /api/auth/jwks.
    jwt({jwt: {issuer: env.appUrl, audience: env.appUrl, expirationTime: '5m'}}),
    nextCookies(),
  ],
});
