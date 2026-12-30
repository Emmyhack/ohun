import {headers} from 'next/headers';
import {redirect} from 'next/navigation';
import {Suspense} from 'react';
import {auth} from '@/lib/auth';
import {env} from '@/lib/env';
import {StudioShell} from './studio-shell';

export default function StudioLayout({children}: LayoutProps<'/'>) {
  return (
    <StudioShell
      isTestAudio={env.fakeEngines}
      account={
        <Suspense fallback={null}>
          <AccountEmail />
        </Suspense>
      }>
      {children}
    </StudioShell>
  );
}

// Reads the session at request time, behind its own boundary, so the shell is never held up by it.
async function AccountEmail() {
  const session = await auth.api.getSession({headers: await headers()});
  if (!session) redirect('/sign-in');
  return session.user.email;
}
