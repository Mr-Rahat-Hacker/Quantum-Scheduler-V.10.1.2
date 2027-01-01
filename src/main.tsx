import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import App from './App';

import { restoreBrowserSessions } from './api';

const root = createRoot(document.getElementById('root')!);
async function start() {
  root.render(<p>Checking session…</p>);
  try {
    await restoreBrowserSessions();
    root.render(<StrictMode><App /></StrictMode>);
  } catch {
    root.render(<button onClick={start}>Session check failed. Retry</button>);
  }
}
void start();
