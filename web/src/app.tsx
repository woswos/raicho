import { useEffect, useRef, useState } from 'preact/hooks';

import { apiRequest } from './api.js';
import type { PreferencesDocument, SessionDocument, Theme } from './api_generated.js';
import { describeApplication } from './application_view.js';
import { describeBackend } from './backend_view.js';
import { signOutError } from './failures.js';
import { LoginView } from './login_view.js';
import { MailView } from './mail_view.js';
import type { ApplicationStatus } from './status.js';
import { createStatusPoller } from './status_poller.js';

type Session = 'checking' | 'signed_out' | 'signed_in';

const THEMES: { value: Theme; label: string }[] = [
  { value: 'system', label: 'System theme' },
  { value: 'light', label: 'Light theme' },
  { value: 'dark', label: 'Dark theme' },
];

function applyTheme(theme: Theme) {
  if (theme === 'system') delete document.documentElement.dataset['theme'];
  else document.documentElement.dataset['theme'] = theme;
}

function Logo({ theme }: { theme: Theme }) {
  const image = (source: string) => <img class="logo" src={source} alt="Raicho" width={152} height={38} />;
  if (theme === 'light') return image('/assets/brand/logos/horizontal.svg');
  if (theme === 'dark') return image('/assets/brand/logos/horizontal-dark.svg');
  return (
    <picture>
      <source srcset="/assets/brand/logos/horizontal-dark.svg" media="(prefers-color-scheme: dark)" />
      {image('/assets/brand/logos/horizontal.svg')}
    </picture>
  );
}

export function App() {
  const [session, setSession] = useState<Session>('checking');
  const [theme, setTheme] = useState<Theme>('system');
  // Choices wait for the saved theme, so a failed save never rolls back to a guess.
  const [themeLoaded, setThemeLoaded] = useState(false);
  const [status, setStatus] = useState<ApplicationStatus | undefined>();
  const [statusError, setStatusError] = useState<string | undefined>();
  const [signingOut, setSigningOut] = useState(false);
  const [signOutMessage, setSignOutMessage] = useState<string | undefined>();
  // A theme response applies only while no later choice has been made.
  const themeChange = useRef(0);
  // A failed save rolls back to this, never to a choice that was not saved.
  const savedTheme = useRef<Theme>('system');
  // A sign-out that finishes after a later login must not end that login.
  const sessionGeneration = useRef(0);

  useEffect(() => {
    const poller = createStatusPoller({
      onLoading() {},
      onStatus(current) {
        setStatus(current);
        setStatusError(undefined);
      },
      onError: setStatusError,
    });
    void poller.refresh();
    return () => poller.stop();
  }, []);

  useEffect(() => {
    void apiRequest<SessionDocument>('/api/session').then((result) =>
      setSession(result.ok ? 'signed_in' : 'signed_out'),
    );
  }, []);

  useEffect(() => {
    if (session !== 'signed_in') return;
    setThemeLoaded(false);
    const request = themeChange.current;
    void apiRequest<PreferencesDocument>('/api/preferences').then((result) => {
      setThemeLoaded(true);
      if (request !== themeChange.current || !result.ok || !result.document) return;
      savedTheme.current = result.document.theme;
      setTheme(result.document.theme);
    });
  }, [session]);

  useEffect(() => applyTheme(theme), [theme]);

  async function chooseTheme(next: Theme) {
    const request = ++themeChange.current;
    setTheme(next);
    const result = await apiRequest<PreferencesDocument>('/api/preferences', { method: 'PUT', body: { theme: next } });
    if (result.ok) savedTheme.current = next;
    else if (request === themeChange.current) setTheme(savedTheme.current);
  }

  async function signOut() {
    if (signingOut) return;
    setSigningOut(true);
    setSignOutMessage(undefined);
    const generation = sessionGeneration.current;
    const message = signOutError(await apiRequest('/api/session', { method: 'DELETE' }));
    setSigningOut(false);
    if (generation !== sessionGeneration.current) return;
    if (message) setSignOutMessage(message);
    else setSession('signed_out');
  }

  const backend = status ? describeBackend(status.backend) : undefined;
  const application = status ? describeApplication(status) : undefined;
  const connection = statusError ?? (backend ? `Thunderbird: ${backend.label}` : 'Checking Thunderbird…');
  return (
    <div class="app-shell">
      <a class="skip-link" href="#main">
        Skip to content
      </a>
      <header class="site-header">
        <Logo theme={theme} />
        <div class="header-actions">
          <span class="status-pill" data-state={statusError ? 'error' : backend?.state} title={backend?.description}>
            {connection}
          </span>
          {session === 'signed_in' && (
            <>
              <label class="visually-hidden" for="theme">
                Theme
              </label>
              <select
                id="theme"
                value={theme}
                disabled={!themeLoaded}
                onChange={(event) => void chooseTheme(event.currentTarget.value as Theme)}
              >
                {THEMES.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
              <button type="button" class="secondary" disabled={signingOut} onClick={() => void signOut()}>
                {signingOut ? 'Signing out…' : 'Sign out'}
              </button>
            </>
          )}
        </div>
        {session === 'signed_in' && signOutMessage && (
          <p class="form-error header-error" role="alert">
            {signOutMessage}
          </p>
        )}
      </header>
      {session === 'checking' && (
        <main id="main" class="placeholder">
          <p>Checking your session…</p>
        </main>
      )}
      {session === 'signed_out' && (
        <LoginView
          onSignedIn={() => {
            sessionGeneration.current += 1;
            setSignOutMessage(undefined);
            setSession('signed_in');
          }}
        />
      )}
      {session === 'signed_in' && (
        <MailView
          connected={status === undefined ? undefined : status.backend.status === 'connected'}
          onSignedOut={() => setSession('signed_out')}
        />
      )}
      {application && (
        <footer class="site-footer">
          <span>{application.version}</span>
          <span>{application.database}</span>
        </footer>
      )}
    </div>
  );
}
