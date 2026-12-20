/** 服务名规范形态(第十六份评审 P2-01 / P3-01;台账 §3.126):与后端服务名闸
 *  `service_aliases._edge_stripped` 同一覆盖面 —— 逐码位钉住,两侧的用例
 *  互为镜像(后端 `tests/test_exec_config_duplicate_service.py`)。 */
import { describe, it, expect } from 'vitest'
import { serviceKey } from '@/utils/serviceKey'

/** ECMAScript `String.prototype.trim()` 去掉的 25 个码位(WhiteSpace ∪
 *  LineTerminator;2026-12-20 用 node 逐码位枚举基本平面核对过) */
const JS_TRIM = [
  0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x20, 0xA0, 0x1680,
  ...Array.from({ length: 11 }, (_, i) => 0x2000 + i),
  0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF,
]
/** Python `str.strip()` 额外去的五个控制字符 */
const PY_EXTRA = [0x1C, 0x1D, 0x1E, 0x1F, 0x85]

function codePointsStrippedBy(predicate: (ch: string) => boolean): number[] {
  const out: number[] = []
  for (let c = 1; c <= 0xFFFF; c++) {
    if (predicate(String.fromCharCode(c))) out.push(c)
  }
  return out
}

describe('serviceKey', () => {
  it('逐码位(基本平面):去掉的恰好是 trim() 的 25 个 + 五个控制字符,不多不少', () => {
    const byTrim = codePointsStrippedBy((ch) => ch.trim() === '')
    const byKey = codePointsStrippedBy((ch) => serviceKey(ch) === '')
    expect(byTrim).toEqual(JS_TRIM)
    expect(byKey).toEqual([...JS_TRIM, ...PY_EXTRA].sort((a, b) => a - b))
  })

  it.each([...JS_TRIM, ...PY_EXTRA].map((c) => [c, `U+${c.toString(16).toUpperCase()}`]))(
    '首尾的 %s(%s)去掉;名字中间的不动', (c) => {
      const ch = String.fromCharCode(c)
      expect(serviceKey(`${ch}fin.order${ch}`)).toBe('fin.order')
      expect(serviceKey(`${ch}${ch}fin.order${ch}`)).toBe('fin.order')
      expect(serviceKey(`fin${ch}order`)).toBe(`fin${ch}order`)
    })

  it('两种隔着、叠几层都去得掉(空白在外 / 在内)', () => {
    expect(serviceKey(' \uFEFFfin.order')).toBe('fin.order')
    expect(serviceKey('\uFEFF fin.order')).toBe('fin.order')
    expect(serviceKey('\uFEFF\u001C fin.order\u0085\u3000')).toBe('fin.order')
    expect(serviceKey(' \uFEFF \u001C')).toBe('')
  })

  it('trim() 与后端都不去的不可见字符不动(零宽空格 / 软连字符 / 零宽连接符)', () => {
    for (const ch of ['\u200B', '\u200C', '\u200D', '\u2060', '\u00AD']) {
      expect(serviceKey(`${ch}fin.order`)).toBe(`${ch}fin.order`)
      expect(serviceKey(`fin.order${ch}`)).toBe(`fin.order${ch}`)
    }
  })

  it('普通名字原样;空值按空串', () => {
    expect(serviceKey('fin-service')).toBe('fin-service')
    expect(serviceKey('fin.order.v2')).toBe('fin.order.v2')
    expect(serviceKey('')).toBe('')
    // 下拉框选不到任何项时 v-model 给的是 undefined
    expect(serviceKey(undefined)).toBe('')
    expect(serviceKey(null)).toBe('')
    // 名字中间的空白保留(与两端一致;目录服务名里不会有)
    expect(serviceKey('fin order')).toBe('fin order')
  })
})
