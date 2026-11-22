import client from './client'
import type { PaginatedResponse, NewsItem, NewsDetail, Category, Source } from '@/types'

export interface NewsListParams {
  page?: number
  page_size?: number
  category?: string
  source_id?: number
  keyword?: string
  sort?: string
  start_date?: string
  end_date?: string
}

export function getNewsList(params?: NewsListParams) {
  return client.get<PaginatedResponse<NewsItem>>('/v1/news', { params })
}

export function getNewsDetail(id: number) {
  return client.get<NewsDetail>(`/v1/news/${id}`)
}

export function getCategories() {
  return client.get<Category[]>('/v1/categories')
}

export function getSources() {
  return client.get<Source[]>('/v1/sources')
}

// ---- Recommendations ----

export function getRecommendedNews(limit: number = 10) {
  return client.get<NewsItem[]>('/v1/news/recommended', { params: { limit } })
}

export function recordNewsView(newsId: number) {
  return client.post<{ recorded: boolean }>(`/v1/news/${newsId}/view`)
}

// ---- Translation ----

export interface TranslateResponse {
  title: string
  content: string
  target_language: string
}

export function translateNews(newsId: number, targetLanguage: string) {
  return client.post<TranslateResponse>(`/v1/news/${newsId}/translate`, {
    target_language: targetLanguage,
  }, { timeout: 120000 })
}
