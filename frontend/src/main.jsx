import React from 'react'
import { createRoot } from 'react-dom/client'
import Dashboard from './Dashboard.jsx'
import CameraPage from './CameraPage.jsx'
import './styles.css'

const isCamera = window.location.pathname.replace(/\/+$/, '') === '/camera'

createRoot(document.getElementById('root')).render(
  <React.StrictMode>{isCamera ? <CameraPage /> : <Dashboard />}</React.StrictMode>,
)
