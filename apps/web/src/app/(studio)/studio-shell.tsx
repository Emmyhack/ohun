'use client';
import {AppShell} from '@astryxdesign/core/AppShell';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {HStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {TopNav, TopNavHeading, TopNavItem} from '@astryxdesign/core/TopNav';
import {usePathname, useRouter} from 'next/navigation';
import type {ReactNode} from 'react';
import {authClient} from '@/lib/auth-client';
import {PRODUCT_NAME} from '@/lib/product';

export function StudioShell({account, isTestAudio, children}: {account: ReactNode; isTestAudio: boolean; children: ReactNode}) {
  const router = useRouter();
  const path = usePathname();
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
            description="Voices are switched off on this computer. Every clip is a short tone, not a voice."
            collapsible={false}
          />
        ) : undefined
      }
      topNav={
        <TopNav
          label="Main navigation"
          heading={<TopNavHeading heading={PRODUCT_NAME} headingHref="/projects" />}
          startContent={<TopNavItem label="Projects" href="/projects" isSelected={path.startsWith('/projects')} />}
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
