export interface NewsItem {
  id: number
  title: string
  summary: string | null
  source_name: string
  source_id: number
  category_slug: string | null
  category_name: string | null
  author: string | null
  published_at: string | null
  original_url: string | null
  image_url: string | null
  status: string
}

export interface NewsDetail extends NewsItem {
  content: string | null
  content_hash: string | null
  language: string
  collected_at: string | null
  created_at: string | null
  updated_at: string | null
}

export interface Category {
  id: number
  name: string
  slug: string
  description: string
}

export interface Source {
  id: number
  name: string
  source_type: string
  base_url: string
}

export interface User {
  id: number
  username: string
  email: string
  role: string
  is_active: boolean
}

export interface UserProfile extends User {
  created_at: string | null
  followers_count: number
  following_count: number
  is_following: boolean
}

export interface Comment {
  id: number
  news_id: number
  user_id: number
  username: string
  content: string
  status: string
  parent_id: number | null
  reply_to_user_id: number | null
  reply_to_username: string | null
  created_at: string | null
  user?: User
}

export interface PaginatedResponse<T> {
  items: T[]
  page: number
  page_size: number
  total: number
  total_pages: number
}

export interface AgentSession {
  id: number
  user_id: number
  title: string | null
  created_at: string
  last_interaction_at: string | null
}

export type RetrievalAction = 'retry' | 'refine_query' | 'contact_admin' | 'edit_query'

export interface ToolCallInfo {
  name: string
  arguments: Record<string, unknown>
  result_summary: string
  // Optional for history written before structured retrieval outcomes existed.
  status?: string
  searched?: boolean
  count?: number
  scope?: Record<string, unknown>
  message?: string
  action?: RetrievalAction | null
}

export interface AgentMessage {
  id: number
  session_id?: number
  role: string
  content: string
  citations?: Citation[] | null
  tool_calls?: ToolCallInfo[] | null
  used_tools?: string[]
  token_usage?: number | null
  created_at: string
}

export interface Citation {
  index: number
  title: string
  source: string
  published_at?: string | null
  url?: string | null
  origin: string
}

export interface Message {
  id: number
  sender_id: number
  receiver_id: number
  sender_username: string
  receiver_username: string
  content: string
  is_read: boolean
  created_at: string | null
}

export interface Conversation {
  partner_id: number
  partner_username: string
  last_message_id: number
  last_message_content: string
  last_message_at: string | null
  unread_count: number
}
