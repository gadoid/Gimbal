// no-project-role-literal.mjs — 项目角色的字面量比较不写在组件里
// (授权体系实现方案 §5.7;第 2 期切片 2c)。
//
// 方案 §5.1:组件里不出现项目角色字面量 —— 判权读 context.effectivePermissions
// 或行上的能力位,展示与筛选走 utils/projectRole.ts。这条规则把「今天防漂移
// 全靠测试约定」换成 lint 即红。
//
// 为什么不是 no-restricted-syntax:那条规则的 AST 选择器表达不了「一边是角色
// 字面量、另一边是 .role / .myRole」的与条件(esquery 没有兄弟组合)—— 要么
// 漏报,要么把平台角色的比较一并误伤。本地规则十来行逻辑,用例在
// src/utils/__tests__/noProjectRoleLiteral.test.ts 钉住。
//
// 判什么(比较运算 === !== == !=;模板里的表达式同样过):
//  * 一边是 myRole(x.myRole 或裸标识符),另一边是字符串 admin / member /
//    user —— myRole 是项目角色专用的名字,任何文件都判;
//  * 一边是 x.role 或裸标识符 role,另一边是 member —— member 是项目角色
//    独有的取值,任何文件都判;
//  * 一边是 x.role / role,另一边是 admin / user —— 与平台角色同名,只在
//    没声明 { platformRole: true } 的文件里判(声明了的文件里 .role 是平台
//    角色:用户 / 技术运营 / 超级管理员);
//  * switch (x.myRole) { case 'admin': … } 同判。
// 不判:数组字面量、对象键这类非比较的用法(那是数据,不是判定)。换了名字
// 的中间变量(const r = p.myRole; r === 'admin')看不见 —— 防的是顺手写出来
// 的漂移,不是沙箱。
const PROJECT_ROLES = new Set(['admin', 'member', 'user'])
const COMPARE_OPS = new Set(['===', '!==', '==', '!='])
/** 项目角色独有的取值:与平台角色不重名,不需要看文件。 */
const PROJECT_ONLY = new Set(['member'])

/** 剥掉 TS / 可选链的包装,露出真正的表达式。 */
function unwrap(node) {
  let cur = node
  while (['TSAsExpression', 'TSTypeAssertion', 'TSNonNullExpression', 'ChainExpression'].includes(cur.type)) {
    cur = cur.expression
  }
  return cur
}

/** 这一侧是不是「角色」;是就回报是哪一种(myRole / role),不是回 null。 */
function roleSide(node) {
  const expr = unwrap(node)
  if (expr.type === 'Identifier') {
    return expr.name === 'myRole' || expr.name === 'role' ? expr.name : null
  }
  if (expr.type === 'MemberExpression' && !expr.computed
      && expr.property.type === 'Identifier') {
    return expr.property.name === 'myRole' || expr.property.name === 'role'
      ? expr.property.name : null
  }
  return null
}

/** 这次比较该不该报;该报回字面量,不该回 null。 */
function offending(projectRole, side, literal) {
  if (!side || !PROJECT_ROLES.has(literal)) return null
  if (side === 'myRole' || PROJECT_ONLY.has(literal)) return literal
  return projectRole ? null : literal
}

const rule = {
  meta: {
    type: 'problem',
    docs: {
      description: '项目角色的字面量比较只住在 utils/projectRole.ts,不写在组件里',
    },
    schema: [{
      type: 'object',
      properties: { platformRole: { type: 'boolean' } },
      additionalProperties: false,
    }],
    defaultOptions: [{}],
    messages: {
      projectRole:
        '项目角色的字面量比较({{literal}})不写在组件里:判权读 context.effectivePermissions '
        + '或行上的能力位,展示与筛选走 utils/projectRole.ts(授权体系方案 §5.7)',
    },
  },
  create(context) {
    const platformRole = context.options[0]?.platformRole === true
    const visitors = {
      BinaryExpression(node) {
        if (!COMPARE_OPS.has(node.operator)) return
        const left = unwrap(node.left)
        const right = unwrap(node.right)
        const literal = left.type === 'Literal' ? left
          : right.type === 'Literal' ? right : null
        if (!literal || typeof literal.value !== 'string') return
        const side = roleSide(literal === left ? node.right : node.left)
        const hit = offending(platformRole, side, literal.value)
        if (hit) context.report({ node, messageId: 'projectRole', data: { literal: hit } })
      },
      SwitchStatement(node) {
        const side = roleSide(node.discriminant)
        if (!side) return
        for (const caseNode of node.cases) {
          const test = caseNode.test
          if (!test || unwrap(test).type !== 'Literal') continue
          const hit = offending(platformRole, side, unwrap(test).value)
          if (hit) {
            context.report({ node: caseNode, messageId: 'projectRole', data: { literal: hit } })
          }
        }
      },
    }
    // .vue 文件:模板里的表达式(v-if="p.role === 'admin'" 这类)不在脚本 AST
    // 里,要经 vue-eslint-parser 的服务另行遍历;同一组处理函数两边共用。
    const services = context.sourceCode.parserServices
    return typeof services?.defineTemplateBodyVisitor === 'function'
      ? services.defineTemplateBodyVisitor(visitors, visitors)
      : visitors
  },
}

export default rule
export { rule }
