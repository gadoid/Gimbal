// useCompactLayout.ts — 紧凑档(真实视口 < 1280px)的单一真源。
// 规范 §7:1280px 以上完整桌面布局,768–1279px 紧凑布局。全站 rem 等比缩放
// (page-scale.css)只按宽度缩放整张画布,不区分档位;本模块给壳层 / 视图
// 提供按**真实视口**求值的档位信号 —— 与 Tailwind xl: 断点、page-scale 的
// 根字号冻结线是同一条 1280px(三处同值,改一处须同步另两处)。
// 首个消费者:侧栏紧凑档自动折叠(sidebar-collapse.ts);内容区媒体查询
// 阈值收口(后续切片)沿用此线。
// 与 useTheme / sidebar-collapse 同范式:模块级单例 ref,全站共享同一状态;
// jsdom 无 matchMedia → 恒 false(宽窗),测试里按需桩 matchMedia 后再
// resetModules 动态导入。
import { ref } from 'vue'

/** 紧凑档上限(px,Tailwind xl 断点) */
export const COMPACT_MAX_WIDTH_PX = 1280
/** "低于 xl"的惯例写法:1279.98 避开 1280 整数边界(与 Tailwind 同) */
export const COMPACT_MEDIA_QUERY = `(max-width: ${COMPACT_MAX_WIDTH_PX - 0.02}px)`

function compactMedia(): MediaQueryList | null {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    ? window.matchMedia(COMPACT_MEDIA_QUERY)
    : null
}

const mq = compactMedia()
export const compactLayout = ref(mq?.matches ?? false)

if (mq) {
  const onChange = (e: MediaQueryListEvent): void => { compactLayout.value = e.matches }
  if (mq.addEventListener) mq.addEventListener('change', onChange)
  else mq.addListener(onChange) // 旧 Safari(与 useTheme 同)
}

export function useCompactLayout() {
  return { compact: compactLayout }
}
