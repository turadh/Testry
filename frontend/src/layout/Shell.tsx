import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { clearToken } from '../api.ts'

export function Shell() {
  const navigate = useNavigate()

  return (
    <div className="shell">
      <aside>
        <div className="brand">
          <strong>Testry</strong>
        </div>
        <nav>
          <NavLink to="/" end>
            测试概览
          </NavLink>
          <NavLink to="/projects">测试项目</NavLink>
          <NavLink to="/import">API 文档导入</NavLink>
          <NavLink to="/endpoints">接口列表</NavLink>
          <NavLink to="/cases">测试用例</NavLink>
          <NavLink to="/scripts">自动化脚本</NavLink>
          <NavLink to="/runs">执行任务</NavLink>
          <NavLink to="/defects">缺陷管理</NavLink>
          <NavLink to="/reports">测试报告</NavLink>
          <NavLink to="/model">模型配置</NavLink>
        </nav>
        <button
          className="logout"
          onClick={() => {
            clearToken()
            navigate('/login')
          }}
        >
          退出登录
        </button>
      </aside>
      <main>
        <Outlet />
      </main>
    </div>
  )
}
