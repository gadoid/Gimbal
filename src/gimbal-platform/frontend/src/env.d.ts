/// <reference types="vite/client" />

// export {} 使本文件成为 module —— 下面的 declare module 才是"类型增强"
// (RouteMeta 补充字段)而不是整模块遮蔽。
export {}

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<{}, {}, any>
  export default component
}

declare module 'vue-router' {
  interface RouteMeta {
    requiresAuth?: boolean
    requiresAdmin?: boolean
    /** M2.5:角色白名单(含 requiresAdmin 的泛化形态) */
    requiresRoles?: string[]
    /** chrome 形态:'full' = 侧边栏(默认);'collapsed' = 收拢顶条 + 面包屑(编辑流页)。 */
    chromeMode?: 'full' | 'collapsed'
    /** 页面所属的项目模块键(DP-07 切换规则,useProjectSwitch):资源详情页
     *  切项目时落目标项目的对应模块列表;旧路由重定向组件也用它定去向。 */
    projectModule?: string
    /** 执行详情页所属的分析组列表路径(DP-07):切项目时落目标项目范围的
     *  该列表(执行记录不是项目模块,由分析组承接)。 */
    projectList?: string
  }
}
