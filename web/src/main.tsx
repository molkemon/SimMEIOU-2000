import '@fontsource/ibm-plex-sans-condensed/latin-400.css'
import '@fontsource/ibm-plex-sans-condensed/latin-500.css'
import '@fontsource/ibm-plex-sans-condensed/latin-600.css'
import '@fontsource/ibm-plex-sans-condensed/latin-ext-400.css'
import '@fontsource/ibm-plex-sans-condensed/latin-ext-500.css'
import '@fontsource/ibm-plex-sans-condensed/latin-ext-600.css'
import '@fontsource/ibm-plex-mono/latin-400.css'
import '@fontsource-variable/alegreya/wght.css'
import '@fontsource-variable/alegreya/wght-italic.css'
import './styles.css'
import { QueryClientProvider } from '@tanstack/react-query'
import { createRoot } from 'react-dom/client'
import { initApi } from './api'
import { App } from './App'
import { client } from './state/data'
import { ui } from './state/store'

document.documentElement.dataset.theme = ui.get().theme
await initApi()
createRoot(document.getElementById('root')!).render(<QueryClientProvider client={client}><App /></QueryClientProvider>)
