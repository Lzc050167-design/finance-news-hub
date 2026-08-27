import client from './client'
import type { User } from '@/types'

export interface LoginData {
  username: string
  password: string
}

export interface RegisterData {
  username: string
  email: string
  password: string
}

export interface LoginResponse {
  access_token: string
  token_type: string
}

export function login(data: LoginData) {
  return client.post<LoginResponse>('/v1/auth/login', data)
}

export function register(data: RegisterData) {
  return client.post<User>('/v1/auth/register', data)
}

export function getMe() {
  return client.get<User>('/v1/auth/me')
}
