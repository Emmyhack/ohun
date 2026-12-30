import 'server-only';
import nodemailer from 'nodemailer';
import {env} from './env';
import {PRODUCT_NAME} from './product';

export async function sendSignInCode(email: string, code: string): Promise<void> {
  if (!env.smtpUrl) {
    if (env.isProduction) throw new Error('SMTP_URL is not set');
    // Development without a mail server: the code goes to this terminal only, never to logs in production.
    console.info(`[dev] sign-in code for ${email}: ${code}`);
    return;
  }
  const transport = nodemailer.createTransport(env.smtpUrl);
  await transport.sendMail({
    to: email,
    from: process.env.MAIL_FROM ?? `${PRODUCT_NAME} <no-reply@localhost>`,
    subject: `Your ${PRODUCT_NAME} sign-in code`,
    text: `Your sign-in code is ${code}. It works once and expires in 5 minutes.\n\nIf you didn't ask for it, you can ignore this email.`,
  });
}
