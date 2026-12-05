import '@fontsource-variable/inter'
import '@fontsource-variable/manrope'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { TooltipProvider } from '@/components/ui/tooltip'
import App from './App'
import './index.css'
import { SessionProvider } from './session'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <SessionProvider>
        <TooltipProvider delayDuration={300}>
          <App />
        </TooltipProvider>
      </SessionProvider>
    </BrowserRouter>
  </StrictMode>,
)
