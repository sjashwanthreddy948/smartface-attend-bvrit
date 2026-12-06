import React, { createContext, useContext, useEffect, useState } from 'react'
import { apiFetch } from '../lib/api'
import type { LoginResponse, User } from '../types/auth'

interface AuthContextValue {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<User>
  loginStudentDirect: (email: string) => Promise<User>
  loginStudentWithOtp: (email: string, otp: string) => Promise<User>
  logout: () => Promise<void>
  refreshUser: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  const refreshUser = async () => {
    try {
      const me = await apiFetch<User>('/auth/me')
      setUser(me)
    } catch {
      setUser(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refreshUser()
  }, [])

  const login = async (email: string, password: string): Promise<User> => {
    const res = await apiFetch<LoginResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    })
    localStorage.setItem('smartface_token', res.access_token)
    setUser(res.user)
    return res.user
  }

  const loginStudentDirect = async (email: string): Promise<User> => {
    const res = await apiFetch<LoginResponse>('/auth/student/login', {
      method: 'POST',
      body: JSON.stringify({ email }),
    })
    localStorage.setItem('smartface_token', res.access_token)
    setUser(res.user)
    return res.user
  }

  const loginStudentWithOtp = async (email: string, otp: string): Promise<User> => {
    const res = await apiFetch<LoginResponse>('/auth/student/verify-otp', {
      method: 'POST',
      body: JSON.stringify({ email, otp }),
    })
    localStorage.setItem('smartface_token', res.access_token)
    setUser(res.user)
    return res.user
  }

  const logout = async () => {
    try {
      await apiFetch('/auth/logout', { method: 'POST' })
    } finally {
      localStorage.removeItem('smartface_token')
      setUser(null)
    }
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, loginStudentDirect, loginStudentWithOtp, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return ctx
}
