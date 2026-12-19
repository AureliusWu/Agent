import { memo } from 'react'
import { ArrowDown } from 'lucide-react'
import { useConversationScroll } from '../../hooks/useConversationScroll'
import keyLogo from '../../assets/kokoro-key.svg'
import type { CommandDefinition, ContextStats, ConversationQueueItem, Message, OrchestrationMode, PendingAction, PermissionMode, ReasoningEffort, RecoverableTask, RuntimeEvent, TokenUsage, VerificationReport, View } from '../../types'
import { Composer } from './Composer'
import { ConversationContextBar } from './ConversationContextBar'
import type { WorkspaceChoice } from './ConversationContextBar'
import { MessageItem } from './MessageItem'
import { TaskExecutionBlock } from '../tasks/TaskExecutionBlock'
import type { StopState } from '../../hooks/useAgentChat'
import type { ReasoningProvider } from '../../shared/reasoningSlider'

export interface MainConversationAreaProps {
  messages: Message[]
  pending: PendingAction[]
  runtimeEvents: RuntimeEvent[]
  input: string
  busy: boolean
  stopState: StopState
  error: string
  mode: PermissionMode
  reasoningEffort: ReasoningEffort
  reasoningProvider?: ReasoningProvider
  preferredModel: string
  defaultModel: string
  modelOptions: string[]
  hasConversation: boolean
  workspace?: string
  workspaceOptions?: WorkspaceChoice[]
  orchestrationMode?: OrchestrationMode
  onChooseWorkspace?: () => void
  onWorkspaceChange?: (value: string) => void
  onOrchestrationMode?: (value: OrchestrationMode) => void
  queuedItems: ConversationQueueItem[]
  commands: CommandDefinition[]
  verification: VerificationReport | null
  usage: TokenUsage | null
  context: ContextStats | null
  recoverable: RecoverableTask | null
  selectedCheckpoint: number | null
  workspaceDrift: boolean
  uncertainOperation: boolean
  reviewStatus?: 'checking' | 'unavailable' | 'missing' | null
  conversationId: number | null
  onInput: (value: string) => void
  onMode: (mode: PermissionMode) => void | Promise<void>
  onReasoningEffort: (value: ReasoningEffort) => void
  onPreferredModel: (value: string) => void
  onSend: () => void
  onSteer: () => void
  onPromoteQueued: (itemId: string) => void | Promise<void>
  onCancelQueued: (itemId: string) => void | Promise<void>
  onStop: () => void
  onResume: (options?: { allowWorkspaceDrift?: boolean; retryUncertain?: boolean; checkpointSequence?: number }) => void
  onAbandon: () => void
  onCheckpoint: (sequence: number) => void
  onNavigate: (view: View) => void
  onUploadFile: (file: File) => void | Promise<void>
  onApprove: (action: PendingAction, scope?: 'once' | 'task' | 'session') => void
  onReject: () => void
  onClearError: () => void
}

// The chat hook replaces only the active message on each stream event.
const MessageHistory = memo(function MessageHistory({ messages }: { messages: Message[] }) {
  return messages.map((message, index) => <MessageItem key={message.id || `${message.role}-${index}`} message={message} />)
})

export function MainConversationArea(props: MainConversationAreaProps) {
  const empty = !props.messages.length && !props.busy && !props.pending.length && !props.runtimeEvents.length && !props.recoverable && !props.reviewStatus
  const scroll = useConversationScroll(props.conversationId, empty)
  return <section className={`main-conversation-area${empty ? ' is-empty' : ''}`} aria-label="司忆会话">
    <div className="conversation-scroll" ref={scroll.viewport} role="region" aria-label="对话记录" tabIndex={0}>
      <div className="conversation-feed" ref={scroll.feed}>
        <MessageHistory key={props.conversationId} messages={props.messages} />
        {props.busy && <div className="thinking-line" role="status"><span /><span /><span /><p>夏目心正在处理当前任务</p></div>}
        <TaskExecutionBlock pending={props.pending} runtimeEvents={props.runtimeEvents} verification={props.verification} recoverable={props.recoverable} selectedCheckpoint={props.selectedCheckpoint} workspaceDrift={props.workspaceDrift} uncertainOperation={props.uncertainOperation} reviewStatus={props.reviewStatus} onResume={props.onResume} onAbandon={props.onAbandon} onCheckpoint={props.onCheckpoint} onApprove={props.onApprove} onReject={props.onReject} />
      </div>
    </div>
    <div className="conversation-compose-region">
      {scroll.paused && <button type="button" className="jump-to-latest" onClick={scroll.jump}>
        <ArrowDown size={15} aria-hidden="true" />回到最新消息
      </button>}
      {empty && <div className="conversation-brand"><img src={keyLogo} alt="" /><h1>司忆</h1></div>}
      <ConversationContextBar workspace={props.workspace} workspaceOptions={props.workspaceOptions} orchestrationMode={props.orchestrationMode} onChooseWorkspace={props.onChooseWorkspace} onWorkspaceChange={props.onWorkspaceChange} onOrchestrationMode={props.onOrchestrationMode} />
      <Composer input={props.input} busy={props.busy} stopState={props.stopState} error={props.error} usage={props.usage} context={props.context} mode={props.mode} reasoningEffort={props.reasoningEffort} reasoningProvider={props.reasoningProvider} preferredModel={props.preferredModel} defaultModel={props.defaultModel} modelOptions={props.modelOptions} hasConversation={props.hasConversation} queuedItems={props.queuedItems} commands={props.commands} onInput={props.onInput} onMode={props.onMode} onReasoningEffort={props.onReasoningEffort} onPreferredModel={props.onPreferredModel} onSend={props.onSend} onSteer={props.onSteer} onPromoteQueued={props.onPromoteQueued} onCancelQueued={props.onCancelQueued} onStop={props.onStop} onNavigate={props.onNavigate} onUploadFile={props.onUploadFile} onClearError={props.onClearError} />
    </div>
  </section>
}
