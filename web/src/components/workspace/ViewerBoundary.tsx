// Keeps a 3D viewer failure inside the viewer card, so a running agent, its options and the clash list survive it.
import { Component, type ErrorInfo, type ReactNode } from 'react'
import { IconAlert } from './icons'

interface Props {
  children: ReactNode
  /** Changing this (for example the scene id) clears the error and tries again. */
  resetKey?: string
}

interface State {
  error: Error | null
  key?: string
}

export default class ViewerBoundary extends Component<Props, State> {
  state: State = { error: null, key: this.props.resetKey }

  static getDerivedStateFromError(error: Error): Partial<State> {
    return { error }
  }

  static getDerivedStateFromProps(props: Props, state: State): Partial<State> | null {
    return props.resetKey !== state.key ? { error: null, key: props.resetKey } : null
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('3D view failed:', error, info.componentStack)
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="ws-viewer-state" role="alert">
        <span className="ws-state-icon is-error"><IconAlert size={26} /></span>
        <p className="ws-empty-title">The 3D view hit a problem</p>
        <p className="ws-empty-sub">The rest of the workspace still works. {this.state.error.message}</p>
        <button type="button" className="btn btn-primary btn-sm" onClick={() => this.setState({ error: null })}>
          Reload the 3D view
        </button>
      </div>
    )
  }
}
