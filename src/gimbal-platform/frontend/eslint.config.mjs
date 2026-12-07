// eslint.config.mjs — 前端 lint 门禁(2026-11-05 前端评审 P3-14)。
//
// 范围刻意收窄到「正确性」:只开 eslint-plugin-vue 的 essential 一族
// (真错误:重复 key、非法 v-model、mutating props、未定义组件等),
// 不做风格审判 —— 风格归 prettier/设计系统管,lint 只回答「这段代码
// 有没有错」。评审用临时脚本预跑过同一套:除 20 处有意为之的「props
// 拷贝成本地状态 + watch 同步」外全绿,所以 vue/no-mutating-props 降
// warn(该模式是各表单的既定手法,不是缺陷)。
//
// TS 文件只过解析不开 typescript-eslint 规则:类型面已由 vue-tsc
// (strict + noUnusedLocals)全量把守,再叠一层类型 lint 是重复门禁。
//
// 唯一的自家规则是正确性约束而不是风格:项目角色的字面量比较不写在组件里
// (授权体系实现方案 §5.7;规则与豁免见文件末尾两段)。
import pluginVue from 'eslint-plugin-vue'
import tsParser from '@typescript-eslint/parser'
import noProjectRoleLiteral from './eslint-rules/no-project-role-literal.mjs'

const gimbal = { rules: { 'no-project-role-literal': noProjectRoleLiteral } }

export default [
  {
    ignores: [
      'dist/**', 'node_modules/**', 'coverage/**',
      // M2 生成物(脚本产出、带哈希头,禁手改)— lint 不该逼人改生成文件
      'src/types/m2.ts',
    ],
  },
  ...pluginVue.configs['flat/essential'],
  {
    files: ['**/*.vue'],
    languageOptions: { parserOptions: { parser: tsParser } },
  },
  {
    files: ['**/*.ts'],
    languageOptions: { parser: tsParser },
  },
  {
    rules: {
      // 既定手法:表单本地草稿 + watch 回写,不是真缺陷(见文件头)
      'vue/no-mutating-props': 'warn',
      // ui 基元(Button/Table/Dialog…)与路由视图(Auths/Login/Runner…)
      // 单词名是本库既定命名,不按 Vue 官方多词建议改
      'vue/multi-word-component-names': 'off',
      // 对模板里 TS 断言的联合类型(as A | B)误报成 Vue2 filter 语法;
      // 真 filter 写法在 Vue3 编译期就会报错,轮不到 lint
      'vue/no-deprecated-filter': 'off',
    },
  },
  // 授权体系方案 §5.7:组件里不出现项目角色的字面量比较。判权读
  // context.effectivePermissions 或行上的能力位;角色文案与按角色分组的
  // 筛选走 utils/projectRole.ts。豁免:单点表本身、生成物、用例。
  {
    files: ['src/**/*.vue', 'src/**/*.ts'],
    plugins: { gimbal },
    ignores: [
      // 角色字面量只住在这里
      'src/utils/projectRole.ts',
      'src/api/generated/**',
      'src/**/__tests__/**',
    ],
    rules: { 'gimbal/no-project-role-literal': 'error' },
  },
  // 平台角色的展示文件:这里的 .role 是平台角色(用户 / 技术运营 / 超级
  // 管理员),与项目角色同名的 admin / user 不按项目角色判;myRole 与
  // member 依旧判。
  {
    files: [
      'src/components/workbench/UsersSummaryCard.vue',
      'src/views/ProfileAccount.vue',
    ],
    plugins: { gimbal },
    rules: { 'gimbal/no-project-role-literal': ['error', { platformRole: true }] },
  },
]
