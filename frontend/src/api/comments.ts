import client from './client'
import type { Comment } from '@/types'

export interface CreateCommentData {
  content: string
  parent_id?: number | null
}

export function getComments(newsId: number) {
  return client.get<Comment[]>(`/v1/news/${newsId}/comments`)
}

export function createComment(newsId: number, data: CreateCommentData) {
  return client.post<Comment>(`/v1/news/${newsId}/comments`, data)
}

export function deleteComment(id: number) {
  return client.delete(`/v1/comments/${id}`)
}
