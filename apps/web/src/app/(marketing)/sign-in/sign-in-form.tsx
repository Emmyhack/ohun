'use client';
import {Button} from '@astryxdesign/core/Button';
import {Divider} from '@astryxdesign/core/Divider';
import {Heading} from '@astryxdesign/core/Heading';
import {VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {useRouter} from 'next/navigation';
import {useEffect, useState} from 'react';
import {authClient} from '@/lib/auth-client';
import {PRODUCT_NAME} from '@/lib/product';

export function SignInForm({hasGoogle}: {hasGoogle: boolean}) {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const {data: session} = authClient.useSession();
  useEffect(() => {
    if (session) router.replace('/projects');
  }, [session, router]);

  const sendCode = async () => {
    setError(null);
    const {error} = await authClient.emailOtp.sendVerificationOtp({email: email.trim(), type: 'sign-in'});
    if (error) return setError("We couldn't send a code to that address. Check it and try again.");
    setSentTo(email.trim());
  };

  const signIn = async () => {
    setError(null);
    const {error} = await authClient.signIn.emailOtp({email: sentTo ?? '', otp: code.trim()});
    if (error) return setError("That code didn't work. Check it, or send a new one.");
    router.replace('/projects');
  };

  return (
    <VStack gap={6} padding={6} maxWidth={420} hAlign="stretch" as="main">
      <VStack gap={2}>
        <Text type="label" color="secondary">{PRODUCT_NAME}</Text>
        <Heading level={1}>Sign in</Heading>
      </VStack>
      {sentTo === null ? (
        <VStack gap={3}>
          <TextInput
            label="Email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={setEmail}
            onEnter={sendCode}
            hasAutoFocus
            status={error ? {type: 'error', message: error} : undefined}
          />
          <Button label="Send me a code" variant="primary" clickAction={sendCode} isDisabled={!email.includes('@')} />
        </VStack>
      ) : (
        <VStack gap={3}>
          <Text>We sent a 6-digit code to {sentTo}. It works once and expires in 5 minutes.</Text>
          <TextInput
            label="Code"
            inputMode="numeric"
            autoComplete="one-time-code"
            value={code}
            onChange={setCode}
            onEnter={signIn}
            hasAutoFocus
            status={error ? {type: 'error', message: error} : undefined}
          />
          <Button label="Sign in" variant="primary" clickAction={signIn} isDisabled={code.trim().length !== 6} />
          <Button label="Use a different email" variant="ghost" onClick={() => { setSentTo(null); setCode(''); setError(null); }} />
        </VStack>
      )}
      {hasGoogle && (
        <>
          <Divider label="or" />
          <Button
            label="Continue with Google"
            clickAction={async () => { await authClient.signIn.social({provider: 'google', callbackURL: '/projects'}); }}
          />
        </>
      )}
    </VStack>
  );
}
