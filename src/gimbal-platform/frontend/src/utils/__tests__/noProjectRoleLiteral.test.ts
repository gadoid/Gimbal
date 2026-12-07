/**
 * no-project-role-literal —— 本地 ESLint 规则的用例(授权体系方案 §5.7;
 * 第 2 期切片 2c)。规则本体在仓库脚本目录 eslint-rules/(不带类型声明),
 * 这里用 ESLint 的 RuleTester 钉住判什么、不判什么:
 *  - myRole 与 member 是项目角色专用的,任何文件都判;
 *  - admin / user 与平台角色同名,只在没声明 platformRole 的文件里判;
 *  - .vue 模板里的表达式(v-if="p.role === 'admin'")同样要判 —— 模板 AST
 *    不在脚本遍历里,规则须经解析器服务另行挂载(漏了就只判脚本)。
 */
import { describe } from 'vitest'
import { RuleTester } from 'eslint'
import tsParser from '@typescript-eslint/parser'
import vueParser from 'vue-eslint-parser'
// @ts-expect-error —— 仓库脚本(eslint-rules/),不带类型声明
import rule from '../../../eslint-rules/no-project-role-literal.mjs'

const ts = { languageOptions: { parser: tsParser } }
const vue = { languageOptions: { parser: vueParser, parserOptions: { parser: tsParser } } }
/** 规则选项(规则名与严重级别由 RuleTester 自己挂):声明「本文件的 .role 是平台角色」。 */
const PLATFORM = [{ platformRole: true }]

const ruleTester = new RuleTester()

describe('no-project-role-literal', () => {
  ruleTester.run('no-project-role-literal', rule, {
    valid: [
      { code: 'const a = m.role === role', ...ts },
      { code: 'const a = m.role === roleFilter.value', ...ts },
      // 场景集成员位 / 令牌作用域:都叫 role 或取值 user,但不是项目角色
      { code: "const a = member.role === 'main'", ...ts },
      { code: "const a = o.scope === 'user'", ...ts },
      { code: "const a = u.role === 'super_admin'", ...ts },
      // 数据用法不是判定
      { code: "const ROLES = ['admin', 'member', 'user']", ...ts },
      { code: "const a = ROLES.includes('admin')", ...ts },
      { code: 'const a = p.myRole == null', ...ts },
      // 平台角色的展示文件:.role 是用户 / 技术运营 / 超级管理员
      { code: "const a = u.role === 'admin'", options: PLATFORM },
      { code: "const a = auth.role === 'user'", options: PLATFORM },
      // 模板:非角色比较与平台角色文件
      {
        code: '<template><div v-if="o.scope === \'user\'" /><div v-if="m.role === role" /></template>',
        ...vue,
      },
    ],
    invalid: [
      {
        code: "const a = p.myRole === 'admin'",
        ...ts,
        errors: [{ messageId: 'projectRole', data: { literal: 'admin' } }],
      },
      { code: "const a = p.myRole !== 'user'", ...ts, errors: 1 },
      { code: "const a = 'member' === p.myRole", ...ts, errors: 1 },
      // member 项目独有:平台角色文件里也判
      { code: "const a = u.role === 'member'", options: [...PLATFORM], errors: 1 },
      // 没声明 platformRole 的文件:.role 与 admin / user 也判
      { code: "const a = m.role === 'member'", ...ts, errors: 1 },
      { code: "const a = m.role === 'admin'", ...ts, errors: 1 },
      { code: "const a = (m.role as string) === 'user'", ...ts, errors: 1 },
      { code: "const a = role === 'admin'", ...ts, errors: 1 },
      // 平台角色文件里 myRole 依旧判
      { code: "const a = p.myRole === 'admin'", options: [...PLATFORM], errors: 1 },
      {
        code: "function f(p: { myRole?: string }) { switch (p.myRole) { case 'admin': return 1; default: return 0 } }",
        ...ts,
        errors: [{ messageId: 'projectRole', data: { literal: 'admin' } }],
      },
      // 模板里的表达式(动线稿 B11 的原始形状)
      {
        code: `<template>
          <option v-for="p in projects" :key="p.id">{{ p.name }}({{ p.role === 'admin' ? 'x' : 'y' }})</option>
          <span v-if="p.myRole === 'member'" />
        </template>`,
        ...vue,
        errors: [{ messageId: 'projectRole', data: { literal: 'admin' } },
          { messageId: 'projectRole', data: { literal: 'member' } }],
      },
    ],
  })
})
