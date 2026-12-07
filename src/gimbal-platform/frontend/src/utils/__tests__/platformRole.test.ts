/**
 * platformRole —— 平台角色称谓的单点(授权体系切片 2c,D11 称谓统一)。
 *
 * D11:「管理员」一词双义 —— 平台 admin 是技术运营,项目 admin 是项目管理员。
 * 界面文案不出现裸的「管理员」,角色名词汇只出自两张单点表(本表与
 * utils/projectRole.ts)。下半部分扫源码把守这条:各组件里此前散着八份
 * 重复的角色文案表,删掉一份不难,难的是不再长出来。
 */
import { describe, it, expect } from 'vitest'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
import { PLATFORM_ROLE_LABEL, platformRoleLabel } from '@/utils/platformRole'
import { PROJECT_ROLE_LABEL } from '@/utils/projectRole'

const here = path.dirname(fileURLToPath(import.meta.url))
const src = path.resolve(here, '../..')

describe('platformRole', () => {
  it('三级角色的称谓单点:平台 admin = 技术运营', () => {
    expect(PLATFORM_ROLE_LABEL).toEqual({
      user: '用户', admin: '技术运营', super_admin: '超级管理员',
    })
    expect(platformRoleLabel('admin')).toBe('技术运营')
  })

  it('缺位回空串;审计旧行里的历史值 member 认得;认不出的值显示原始串', () => {
    expect(platformRoleLabel(null)).toBe('')
    expect(platformRoleLabel(undefined)).toBe('')
    expect(platformRoleLabel('member')).toBe('成员')
    expect(platformRoleLabel('ops')).toBe('ops')
  })

  it('项目侧同形:admin = 项目管理员(两张表不混用)', () => {
    expect(PROJECT_ROLE_LABEL.admin).toBe('项目管理员')
    expect(PLATFORM_ROLE_LABEL.admin).not.toBe(PROJECT_ROLE_LABEL.admin)
  })
})

/** 去掉注释:模板的 <!-- -->、脚本的块注释与行注释。行注释按「// 到行尾」
 *  处理,字符串里的 // 会连带吞掉后半行 —— 只会让守卫漏报,不会误报。 */
function stripComments(code: string): string {
  return code
    .replace(/<!--[\s\S]*?-->/g, '')
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/^[ \t]*\/\/.*$/gm, '')
}

function walk(dir: string, out: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    if (name === '__tests__' || name === 'generated' || name === 'node_modules') continue
    const full = path.join(dir, name)
    if (statSync(full).isDirectory()) walk(full, out)
    else if (/\.(vue|ts)$/.test(name)) out.push(full)
  }
  return out
}

describe('D11:界面文案不出现裸的「管理员」', () => {
  it('src 下的组件与脚本(测试与生成物除外)去注释后零命中', () => {
    const bare = /(?<!项目|超级)管理员/g
    const hits: string[] = []
    for (const file of walk(src)) {
      const lines = stripComments(readFileSync(file, 'utf8')).split('\n')
      lines.forEach((line, i) => {
        if (bare.test(line)) hits.push(`${path.relative(src, file)}:${i + 1} ${line.trim()}`)
        bare.lastIndex = 0
      })
    }
    expect(hits).toEqual([])
  })
})
