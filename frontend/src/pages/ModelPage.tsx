import { FormEvent, useEffect, useState } from 'react'
import { api, type AiConfig } from '../api.ts'

const empty = {
  base_url: 'https://api.openai.com/v1',
  api_key: '',
  model_name: '',
  timeout_seconds: 30,
  max_tokens: 1200,
  temperature: 0.2,
  has_key: false,
}

export function ModelPage() {
  const [form, setForm] = useState(empty)
  const [message, setMessage] = useState('')

  useEffect(() => {
    api<AiConfig | null>('/ai-config')
      .then((config) => {
        if (config) {
          setForm({ ...empty, ...config, api_key: '' })
        }
      })
      .catch((caught: unknown) => setMessage(caught instanceof Error ? caught.message : '加载失败'))
  }, [])

  async function onSave(event: FormEvent) {
    event.preventDefault()
    setMessage('')
    try {
      const saved = await api<AiConfig>('/ai-config', {
        method: 'PUT',
        body: JSON.stringify(form),
      })
      setForm({ ...empty, ...saved, api_key: '' })
      setMessage(saved.has_key ? '已保存，密钥不会再次显示' : '已保存')
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '保存失败')
    }
  }

  async function onCheck() {
    setMessage('')
    try {
      await api('/ai-config/check', { method: 'POST' })
      setMessage('模型可以连通')
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : '连接失败')
    }
  }

  return (
    <section>
      <h1>模型配置</h1>
      <p>使用 OpenAI 兼容接口。密钥只在保存时提交，之后页面不再显示。</p>
      <form className="grid" onSubmit={onSave}>
        <label>
          Base URL
          <input
            value={form.base_url}
            onChange={(event) => setForm({ ...form, base_url: event.target.value })}
          />
        </label>
        <label>
          模型名称
          <input
            value={form.model_name}
            onChange={(event) => setForm({ ...form, model_name: event.target.value })}
          />
        </label>
        <label>
          API Key {form.has_key ? '（已保存，留空则不更换）' : ''}
          <input
            type="password"
            value={form.api_key}
            onChange={(event) => setForm({ ...form, api_key: event.target.value })}
          />
        </label>
        <button type="submit">保存</button>
        <button type="button" className="quiet" onClick={onCheck}>
          测试连接
        </button>
      </form>
      {message ? <p>{message}</p> : null}
    </section>
  )
}
