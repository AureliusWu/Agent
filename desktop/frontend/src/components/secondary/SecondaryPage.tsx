import { Component, lazy, Suspense, type ReactNode } from 'react'
import { ArrowLeft } from 'lucide-react'
import type { BuildInfo } from '../../buildInfo'
import type { Conversation, PermissionMode, View } from '../../types'

const ProjectsPanel = lazy(() => import('../workspace/ProjectsPanel').then(module => ({ default: module.ProjectsPanel })))
const SearchPanel = lazy(() => import('../workspace/SearchPanel').then(module => ({ default: module.SearchPanel })))
const MemoryPanel = lazy(() => import('../memory/MemoryPanel').then(module => ({ default: module.MemoryPanel })))
const UsagePanel = lazy(() => import('../providers/UsagePanel').then(module => ({ default: module.UsagePanel })))
const FilesPanel = lazy(() => import('../workspace/FilesPanel').then(module => ({ default: module.FilesPanel })))
const ModelSettingsPanel = lazy(() => import('../settings/ModelSettingsPanel').then(module => ({ default: module.ModelSettingsPanel })))
const ExtensionsPanel = lazy(() => import('../settings/ExtensionsPanel').then(module => ({ default: module.ExtensionsPanel })))
const AuditPanel = lazy(() => import('../settings/AuditPanel').then(module => ({ default: module.AuditPanel })))
const AboutPanel = lazy(() => import('../settings/AboutPanel').then(module => ({ default: module.AboutPanel })))

interface Props {
  view: Exclude<View, 'chat'>
  conversations: Conversation[]
  active: Conversation | null
  workspace: string
  mode: PermissionMode
  searchQuery: string
  memoryFocus: { query: string; id: string }
  buildInfo: BuildInfo
  apiOnline: boolean
  apiAddress: string
  onNavigate: (view: View) => void
  onSelectConversation: (item: Conversation) => void
  onOpenProject: (workspace: string) => void
  onOpenLongTermMemory: (query: string, id: string) => void
}

function Panel(props: Props) {
  const { view, conversations, active, workspace, mode, memoryFocus } = props
  switch (view) {
    case 'search':
      return <SearchPanel conversations={conversations} workspace={workspace} initialQuery={props.searchQuery}
        onSelectConversation={props.onSelectConversation} onNavigate={props.onNavigate} onOpenLongTermMemory={props.onOpenLongTermMemory} />
    case 'projects':
      return <ProjectsPanel conversations={conversations} onOpen={props.onOpenProject} />
    case 'memory':
      return <MemoryPanel workspace={workspace} initialQuery={memoryFocus.query} focusMemoryId={memoryFocus.id} />
    case 'usage':
      return <UsagePanel />
    case 'files':
      return <FilesPanel active={active} workspace={workspace} mode={mode} />
    case 'models':
      return <ModelSettingsPanel />
    case 'extensions':
      return <ExtensionsPanel workspace={workspace} conversationId={active?.id ?? null} onChanged={() => undefined} />
    case 'audit':
      return <AuditPanel />
    case 'settings':
      return <AboutPanel buildInfo={props.buildInfo} apiOnline={props.apiOnline} apiAddress={props.apiAddress} workspace={workspace} />
  }
}

class PanelBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (this.state.failed) return <p role="alert">此页面暂时无法打开。你可以返回对话，或切换到其他页面。</p>
    return this.props.children
  }
}

export function SecondaryPage(props: Props) {
  return <section className="secondary-page">
    <button type="button" className="back-to-chat" onClick={() => props.onNavigate('chat')}><ArrowLeft size={16} />返回对话</button>
    <PanelBoundary key={props.view}>
      <Suspense fallback={<p role="status">正在打开页面…</p>}>
        <Panel {...props} />
      </Suspense>
    </PanelBoundary>
  </section>
}
