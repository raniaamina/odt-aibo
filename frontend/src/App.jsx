import { Routes, Route, NavLink } from 'react-router-dom'
import Home from './pages/Home.jsx'
import LiveTranslation from './pages/LiveTranslation.jsx'
import CompleteDocument from './pages/CompleteDocument.jsx'
import Settings from './pages/Settings.jsx'
import logo from './assets/odt-aibo.svg'

export default function App() {
  return (
    <div>
      <nav className="navbar">
        <NavLink to="/" className="navbar-brand">
          <img src={logo} alt="odt-aibo" className="navbar-logo" />
        </NavLink>
        <NavLink to="/" end className={({ isActive }) => isActive ? 'active' : undefined}>Home</NavLink>
        <NavLink to="/settings" className={({ isActive }) => isActive ? 'active' : undefined}>Settings</NavLink>
      </nav>
      <datalist id="odt-lang-presets">
        <option value="en">English (en)</option>
        <option value="id">Indonesian (id)</option>
        <option value="ja">Japanese (ja)</option>
        <option value="zh">Chinese (zh)</option>
        <option value="ko">Korean (ko)</option>
        <option value="fr">French (fr)</option>
        <option value="de">German (de)</option>
        <option value="es">Spanish (es)</option>
        <option value="ar">Arabic (ar)</option>
        <option value="nl">Dutch (nl)</option>
      </datalist>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/live/:filename" element={<LiveTranslation />} />
        <Route path="/complete/:filename" element={<CompleteDocument />} />
        <Route path="/settings" element={<Settings />} />
      </Routes>
    </div>
  )
}
