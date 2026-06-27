import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { PresenterView } from '@/components/PresenterView'
import { APP_TITLE } from '@/lib/app-config'

document.title = APP_TITLE

const isPresenterView =
  new URLSearchParams(window.location.search).get('view') === 'presenter'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {isPresenterView ? <PresenterView /> : <App />}
  </StrictMode>,
)
