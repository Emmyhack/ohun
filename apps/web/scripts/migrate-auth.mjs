// Creates or updates the auth schema that Better Auth owns. Run: npm run migrate:auth
// The plugin list must match src/lib/auth.ts, because plugins decide the tables.
import {betterAuth} from 'better-auth';
import {getMigrations} from 'better-auth/db/migration';
import {emailOTP, jwt} from 'better-auth/plugins';
import pg from 'pg';

const url = (process.env.DATABASE_URL ?? '').replace('postgresql+asyncpg://', 'postgresql://');
if (!url) throw new Error('DATABASE_URL is not set');
const admin = new pg.Client({connectionString: url});
await admin.connect();
await admin.query('create schema if not exists auth');
await admin.end();

const pool = new pg.Pool({connectionString: url, options: '-c search_path=auth'});
const options = {
  secret: process.env.BETTER_AUTH_SECRET ?? 'migration-only',
  database: pool,
  plugins: [emailOTP({sendVerificationOTP: async () => {}}), jwt()],
};
betterAuth(options);
const {toBeCreated, toBeAdded, runMigrations} = await getMigrations(options);
await runMigrations();
console.log(`auth schema: ${toBeCreated.length} tables created, ${toBeAdded.length} tables changed`);
await pool.end();
