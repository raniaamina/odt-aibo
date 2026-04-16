import { Routes, Route, Link } from 'react-router-dom'
import Home from './pages/Home.jsx'
import LiveTranslation from './pages/LiveTranslation.jsx'
import CompleteDocument from './pages/CompleteDocument.jsx'
import Settings from './pages/Settings.jsx'

export default function App() {
  return (
    <div>
      <nav style={{ padding: '1rem', borderBottom: '1px solid #eee', display: 'flex', gap: '1rem' }}>
        <Link to="/">Home</Link>
        <Link to="/settings">Settings</Link>
      </nav>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/live/:filename" element={<LiveTranslation />} />
        <Route path="/complete/:filename" element={<CompleteDocument />} />
        <Route path="/settings" element={<Settings />} />
      </Routes>
    </div>
  )
}
