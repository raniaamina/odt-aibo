import { Routes, Route, NavLink } from 'react-router-dom'
import Home from './pages/Home.jsx'
import LiveTranslation from './pages/LiveTranslation.jsx'
import CompleteDocument from './pages/CompleteDocument.jsx'
import Settings from './pages/Settings.jsx'

export default function App() {
  return (
    <div>
      <nav className="navbar">
        <NavLink to="/" className="navbar-brand">odt-aibo</NavLink>
        <NavLink to="/" end className={({ isActive }) => isActive ? 'active' : undefined}>Home</NavLink>
        <NavLink to="/settings" className={({ isActive }) => isActive ? 'active' : undefined}>Settings</NavLink>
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
