import 'server-only';

function required(name: string): string {
  const v = process.env[name];
  if (!v) throw new Error(`${name} is not set`);
  return v;
}

export const env = {
  appUrl: process.env.APP_URL ?? 'http://localhost:3000',
  apiUrl: process.env.API_URL ?? 'http://localhost:8000',
  // One DATABASE_URL for the whole repo; the web app only ever touches the auth schema.
  databaseUrl: () => required('DATABASE_URL').replace('postgresql+asyncpg://', 'postgresql://'),
  authSecret: () => required('BETTER_AUTH_SECRET'),
  googleClientId: process.env.GOOGLE_CLIENT_ID ?? '',
  googleClientSecret: process.env.GOOGLE_CLIENT_SECRET ?? '',
  smtpUrl: process.env.SMTP_URL ?? '',
  fakeEngines: (process.env.FAKE_ENGINES ?? 'true').toLowerCase() === 'true',
  isProduction: process.env.NODE_ENV === 'production',
};
