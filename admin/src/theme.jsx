import { useState } from 'react'

const KEY = 'rd_theme'

export function getTheme() {
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'
}

export function applyTheme(theme) {
  const next = theme === 'dark' ? 'dark' : 'light'
  document.documentElement.dataset.theme = next
  document.documentElement.style.colorScheme = next
  localStorage.setItem(KEY, next)
  return next
}

export function ThemeSwitch() {
  const [theme, setTheme] = useState(getTheme)
  function choose(next) {
    setTheme(applyTheme(next))
  }
  return (
    <div className="theme-switch" role="group" aria-label="Color mode">
      <button type="button" aria-label="White" title="White" aria-pressed={theme === 'light'} onClick={() => choose('light')}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="4" fill="currentColor" />
          <path fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" d="M12 2.5v2.2M12 19.3v2.2M4.8 4.8l1.6 1.6M17.6 17.6l1.6 1.6M2.5 12h2.2M19.3 12h2.2M4.8 19.2l1.6-1.6M17.6 6.4l1.6-1.6" />
        </svg>
      </button>
      <button type="button" aria-label="Dark" title="Dark" aria-pressed={theme === 'dark'} onClick={() => choose('dark')}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path fill="currentColor" d="M15.5 3.2a8.2 8.2 0 1 0 5.3 12.6A7 7 0 0 1 15.5 3.2z" />
        </svg>
      </button>
    </div>
  )
}
