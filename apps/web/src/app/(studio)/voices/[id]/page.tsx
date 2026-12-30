import {Suspense} from 'react';
import {VoiceSetup} from './voice-setup';

export default function VoicePage() {
  return (
    <Suspense>
      <VoiceSetup />
    </Suspense>
  );
}
