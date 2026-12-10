import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { login } from '../api'
import { ThemeSwitch } from '../theme'

export default function Login() {
  const navigate = useNavigate()
  const [email, setEmail]       = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError]       = useState('')
  const [loading, setLoading]   = useState(false)

  useEffect(() => {
    document.title = 'SmartCity AI Command Center'
  }, [])

  async function handleSubmit(e) {
    e.preventDefault()
    setError(''); setLoading(true)
    try {
      await login(email, password)
      navigate('/')
    } catch (err) {
      setError(err.message || 'Login failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-page">
      <div className="login-hero">
        <div>
          <div className="brand-mark" style={{ marginBottom: 24 }}>SC</div>
          <h2>SmartCity AI Command Center</h2>
          <p>Review citizen reports, assign field crews, and verify resolutions from one AI operations console.</p>
          <ul>
            <li>Live map of AI-analyzed pothole and waste reports</li>
            <li>Image similarity + GPS duplicate review</li>
            <li>Status pipeline from pending to resolved</li>
          </ul>
        </div>
        <p style={{ fontSize: 12, color: '#94A3B8' }}>SmartCity AI Command Center · municipal operations</p>
      </div>

      <div className="login-box-wrap">
        <div className="login-box">
          <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 12 }}>
            <ThemeSwitch />
          </div>
          <div className="login-logo">
            <h1>Sign in</h1>
            <p>Administrator access only</p>
          </div>

          <form onSubmit={handleSubmit}>
            <div className="form-group">
              <label htmlFor="admin-email">Email</label>
              <input id="admin-email" type="email" value={email}
                onChange={e => setEmail(e.target.value)}
                placeholder="name@agency.gov" required autoComplete="username" />
            </div>
            <div className="form-group">
              <label htmlFor="admin-password">Password</label>
              <div className="password-field">
                <input id="admin-password" type={showPassword ? 'text' : 'password'} value={password}
                  onChange={e => setPassword(e.target.value)}
                  placeholder="Password" required autoComplete="current-password" />
                <button type="button" onClick={() => setShowPassword(v => !v)}>
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              </div>
            </div>

            {error && <div className="error-text" style={{ marginBottom: 14 }}>{error}</div>}

            <button type="submit" className="btn btn-primary" style={{ width: '100%', justifyContent: 'center', height: 44 }}
              disabled={loading}>
              {loading ? 'Signing in…' : 'Continue'}
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
