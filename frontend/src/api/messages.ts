import client from './client'
import type { Message, Conversation } from '@/types'

export function sendMessage(receiverId: number, content: string) {
  return client.post<Message>('/v1/messages', {
    receiver_id: receiverId,
    content,
  })
}

export function getConversations() {
  return client.get<Conversation[]>('/v1/messages')
}

export function getConversation(userId: number, limit = 50, offset = 0) {
  return client.get<Message[]>(`/v1/messages/${userId}`, {
    params: { limit, offset },
  })
}

export function getUnreadCount() {
  return client.get<{ count: number }>('/v1/messages/unread/count')
}
