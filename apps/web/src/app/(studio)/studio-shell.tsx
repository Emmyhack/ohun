'use client';
import {AppShell} from '@astryxdesign/core/AppShell';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {HStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {TopNav, TopNavHeading, TopNavItem} from '@astryxdesign/core/TopNav';
import {usePathname, useRouter} from 'next/navigation';
import {type ReactNode, Suspense} from 'react';
import {authClient} from '@/lib/auth-client';
import {PRODUCT_NAME} from '@/lib/product';

export function StudioShell({account, isTestAudio, children}: {account: ReactNode; isTestAudio: boolean; children: ReactNode}) {
  const router = useRouter();
  return (
    <AppShell
      height="auto"
      contentPadding={6}
      banner={
        isTestAudio ? (
          <Banner
            status="warning"
            container="section"
            title="Test audio"
            description="Speech is switched off on this computer, so every clip is a short tone. Recording a voice and the consent check are real."
            collapsible={false}
          />
        ) : undefined
      }
      topNav={
        <TopNav
          label="Main navigation"
          heading={<TopNavHeading heading={PRODUCT_NAME} headingHref="/projects" />}
          startContent={
            <Suspense fallback={<NavItems path="" />}>
              <CurrentNavItems />
            </Suspense>
          }
          endContent={
            <HStack gap={3} vAlign="center">
              <Text type="supporting" color="secondary">{account}</Text>
              <Button
                label="Sign out"
                variant="ghost"
                size="sm"
                clickAction={async () => { await authClient.signOut(); router.replace('/sign-in'); }}
              />
            </HStack>
          }
        />
      }>
      {children}
    </AppShell>
  );
}

// The URL is only known at request time, so the selected tab streams in (Next 16 Cache Components).
function CurrentNavItems() {
  return <NavItems path={usePathname()} />;
}

function NavItems({path}: {path: string}) {
  return (
    <>
      <TopNavItem label="Projects" href="/projects" isSelected={path.startsWith('/projects')} />
      <TopNavItem label="Voices" href="/voices" isSelected={path.startsWith('/voices')} />
      <TopNavItem label="Settings" href="/settings" isSelected={path.startsWith('/settings')} />
    </>
  );
}
