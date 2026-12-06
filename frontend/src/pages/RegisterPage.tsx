import { FormEvent, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api.ts'

export function RegisterPage() {
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    setError('')
    try {
      await api('/auth/register', {
        method: 'POST',
        body: JSON.stringify({
          email,
          display_name: displayName,
          password,
        }),
      })
      navigate('/login')
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : '注册失败')
    }
  }

  return (
    <section className="card narrow">
      <h1>注册</h1>
      <p>密码至少 8 位，并且同时包含字母和数字。</p>
      <form onSubmit={onSubmit}>
        <label>
          显示名
          <input value={displayName} onChange={(event) => setDisplayName(event.target.value)} />
        </label>
        <label>
          邮箱
          <input value={email} onChange={(event) => setEmail(event.target.value)} />
        </label>
        <label>
          密码
          <input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        {error ? <p className="error">{error}</p> : null}
        <button type="submit">注册</button>
      </form>
      <Link to="/login">返回登录</Link>
    </section>
  )
}
