import '@astryxdesign/core/reset.css';
import '@astryxdesign/core/astryx.css';
import {StrictMode} from 'react';
import {createRoot} from 'react-dom/client';
import {Theme} from '@astryxdesign/core/theme';
import {themes} from './astryx-themes';
import JournalPage from './journal/JournalPage';

// MindTrace has one page: the journal at "/". Older links to /B-journal land there too,
// keeping any ?example=... or #... part.
if (window.location.pathname !== '/') {
  window.history.replaceState(null, '', `/${window.location.search}${window.location.hash}`);
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Theme theme={themes.butter} mode="light">
      <JournalPage />
    </Theme>
  </StrictMode>,
);
