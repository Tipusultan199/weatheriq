import { Component, type ReactNode } from 'react'
import { Link, Route, Routes, useLocation } from 'react-router-dom'
import { Layout } from './components/Layout'
import { ErrorBox } from './components/ui'
import { PAGES } from './pages'

/** A fault on one page must not blank the whole application. */
class Boundary extends Component<{ children: ReactNode; at: string }, { error: unknown; at: string }> {
  state = { error: null as unknown, at: this.props.at }
  static getDerivedStateFromError = (error: unknown) => ({ error })
  static getDerivedStateFromProps = (props: { at: string }, state: { at: string }) =>
    props.at === state.at ? null : { error: null, at: props.at }
  render() {
    return this.state.error ? (
      <ErrorBox error={this.state.error} retry={() => this.setState({ error: null })} />
    ) : (
      this.props.children
    )
  }
}

export function App() {
  const { pathname } = useLocation()
  return (
    <Routes>
      <Route element={<Layout />}>
        {PAGES.map((p) => (
          <Route
            key={p.path}
            path={p.path}
            element={
              <Boundary at={pathname}>
                <p.view />
              </Boundary>
            }
          />
        ))}
        <Route
          path="*"
          element={
            <div>
              <h1 className="text-[24px] font-semibold">Page not found</h1>
              <p className="mt-2 text-ink2">
                This address does not exist.{' '}
                <Link className="link" to="/">
                  Go to the Executive Overview
                </Link>
              </p>
            </div>
          }
        />
      </Route>
    </Routes>
  )
}
