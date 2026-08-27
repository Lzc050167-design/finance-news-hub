import client from './client'

// ---- User management ----

export function adminListUsers(params: {
  page?: number
  page_size?: number
  keyword?: string
  role_filter?: string
  status_filter?: string
}) {
  return client.get('/v1/admin/users', { params })
}

export function adminBanUser(userId: number) {
  return client.put(`/v1/admin/users/${userId}/ban`)
}

export function adminUnbanUser(userId: number) {
  return client.put(`/v1/admin/users/${userId}/unban`)
}

// ---- News management ----

export function adminListNews(params: {
  page?: number
  page_size?: number
  keyword?: string
  status_filter?: string
}) {
  return client.get('/v1/admin/news', { params })
}

export function adminUpdateNewsStatus(newsId: number, status: string) {
  return client.put(`/v1/admin/news/${newsId}/status`, null, {
    params: { status }
  })
}
