import {Suspense} from 'react';
import {ScriptPage} from './script-page';

export default function ProjectPage() {
  return (
    <Suspense>
      <ScriptPage />
    </Suspense>
  );
}
