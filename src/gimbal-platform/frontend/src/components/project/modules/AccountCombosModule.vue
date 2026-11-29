<!-- AccountCombosModule.vue — 账户组合模块占位(UPC M4 切片 11 模块表
     第 3 行;能力门 = account_combo 由 registry 判定,public 关闭 →
     模块不可见)。本片只交付路由与模块面;页面按 v4 契约从零交付
     (CRUD、设默认、诊断、引用与探测上下文)是切片 13,诊断与探测
     上下文消费切片 7 的只读端点、不得 mock —— 占位说明如实标注,
     不渲染任何假数据。 -->
<template>
  <div class="acb-empty" data-testid="prj-acb-placeholder">
    <h2>账户组合</h2>
    <p>
      模块已按容器能力开启。页面(组合 CRUD、设默认、诊断与探测上下文)
      随 UPC M4 切片 13 交付 —— 当前版本还没有可渲染的内容。
    </p>
  </div>
</template>

<style scoped>
.acb-empty {
  padding: 1rem;
  background: var(--c-surface);
  border: 1px dashed var(--sl-line);
  border-radius: 0.625rem;
  color: var(--sl-ink-3);
  font-size: 0.8125rem;
}
.acb-empty h2 { margin: 0 0 0.375rem; font-size: 0.9375rem; color: var(--sl-ink); }
.acb-empty p { margin: 0; line-height: 1.6; }
</style>
