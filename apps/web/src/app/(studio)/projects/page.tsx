import {env} from '@/lib/env';
import {ProjectsView} from './projects-view';

export default function ProjectsPage() {
  return <ProjectsView isTestAudio={env.fakeEngines} />;
}
