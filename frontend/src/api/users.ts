import client from './client'
import type { UserProfile } from '@/types'

export function getUserProfile(userId: number) {
  return client.get<UserProfile>(`/v1/users/${userId}`)
}

export function followUser(userId: number) {
  return client.post(`/v1/users/${userId}/follow`)
}

export function unfollowUser(userId: number) {
  return client.delete(`/v1/users/${userId}/follow`)
}

export function getFollowers(userId: number, limit = 50, offset = 0) {
  return client.get(`/v1/users/${userId}/followers`, {
    params: { limit, offset },
  })
}

export function getFollowing(userId: number, limit = 50, offset = 0) {
  return client.get(`/v1/users/${userId}/following`, {
    params: { limit, offset },
  })
}
