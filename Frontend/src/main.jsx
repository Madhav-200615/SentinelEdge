import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './app/App.jsx'
import { VideoJobProvider } from './state/VideoJobContext.jsx'
import './styles/index.css'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <VideoJobProvider>
        <App />
      </VideoJobProvider>
    </BrowserRouter>
  </React.StrictMode>,
)
