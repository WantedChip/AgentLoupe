import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import './index.css';
import { isStandaloneMode, hydrateStandaloneStore } from './lib/standaloneBundle';

// Automatically hydrate standalone run bundle before rendering if running offline
if (isStandaloneMode()) {
  hydrateStandaloneStore();
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
