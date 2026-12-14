import React from 'react'
import { createRoot } from 'react-dom/client'
import Dashboard from './Dashboard.jsx'
import CameraPage from './CameraPage.jsx'
import GuardsPage from './GuardsPage.jsx'
import './styles.css'

const path = window.location.pathname.replace(/\/+$/, '')
const Page = path === '/camera' ? CameraPage : path === '/guards' ? GuardsPage : Dashboard

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <Page />
  </React.StrictMode>,
)
