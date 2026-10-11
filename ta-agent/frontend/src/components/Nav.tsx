import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api/client'

interface NavProps {
  email?: string
}

export default function Nav({ email }: NavProps) {
  const navigate = useNavigate()

  const handleLogout = async () => {
    try {
      await api.logout()
    } catch {
      // ignore
    }
    navigate('/login')
  }

  return (
    <nav className="app-nav" role="navigation" aria-label="Main navigation">
      <span className="brand">TA Agent</span>
      {email && (
        <>
          <Link to="/projects">Projects</Link>
          <Link to="/projects/new">New Project</Link>
          <span className="spacer" />
          <span style={{ fontSize: 13, color: '#94a3b8' }}>{email}</span>
          <button className="logout-btn" onClick={handleLogout}>
            Logout
          </button>
        </>
      )}
      {!email && (
        <>
          <span className="spacer" />
          <Link to="/login">Login</Link>
          <Link to="/register">Register</Link>
        </>
      )}
    </nav>
  )
}
