import client from './client'
import type { AgentSession, AgentMessage, Citation } from '@/types'

export interface ChatRequest {
  message: string
}

export interface ToolCallInfo {
  name: string
  arguments: Record<string, any>
  result_summary: string
}

export interface ChatResponse {
  message_id: number
  content: string
  citations: Citation[]
  tool_calls: ToolCallInfo[]
  token_usage: number | null
}

export function createSession(title?: string) {
  return client.post<AgentSession>('/v1/agent/sessions', { title: title || null })
}

export function getSessions() {
  return client.get<AgentSession[]>('/v1/agent/sessions')
}

export function getMessages(sessionId: number) {
  return client.get<AgentMessage[]>(`/v1/agent/sessions/${sessionId}/messages`)
}

export function chat(sessionId: number, data: ChatRequest) {
  // Tool-assisted answers often exceed the normal 15-second REST timeout.
  // A timeout does not imply cancellation on the server; the UI requires a history check.
  return client.post<ChatResponse>(`/v1/agent/sessions/${sessionId}/chat`, data, { timeout: 180000 })
}

export function deleteSession(id: number) {
  return client.delete(`/v1/agent/sessions/${id}`)
}

