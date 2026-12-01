/**
 * 自托管字体(Proof Design V1.1 §5)— 文件 / @font-face / 栈序 / 入口的一致性。
 *
 *  - Inter / JetBrains Mono:拉丁 wght 变量字体各一个文件,font-display swap,
 *    全字重 100–900;文件在 src/assets/fonts 下,URL 走相对路径(交 Vite 内容
 *    哈希 —— nginx 对 woff2 immutable 长缓存),不得出现外链;
 *  - Noto Sans SC:分片表 fonts-cjk.css 由 generate.py 生成 —— 每段族名
 *    'Noto Sans SC',引用的文件都存在,目录里的文件都被引用(两侧同步);
 *  - 许可:三款字体目录各带 SIL OFL 1.1 许可文本(随分发要求);
 *  - 栈序:theme.css --font-sans 以 Inter → Noto Sans SC 开头、--font-mono 以
 *    JetBrains Mono 开头;tailwind.config fontFamily.sans 与 --font-sans 同源;
 *  - 入口:main.ts 在 theme.css 之前加载两张字体表;index.html 预加载两个拉丁文件。
 */
import { describe, it, expect } from 'vitest'
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const here = path.dirname(fileURLToPath(import.meta.url))
const src = path.resolve(here, '../..')
const read = (p: string) => readFileSync(path.resolve(src, p), 'utf8')
const faces = (css: string) => [...css.matchAll(/@font-face \{([^}]*)\}/g)].map((m) => m[1])
const field = (block: string, name: string): string => {
  const m = block.match(new RegExp(`${name}: ([^;]+);`))
  return m ? m[1].trim() : ''
}
// CSS 栈值与 tailwind 数组字面量('\"Inter\"')都归一到裸族名
const families = (stack: string): string[] =>
  stack.split(',').map((f) => f.trim().replace(/^[ "']+|[ "']+$/g, '')).filter(Boolean)

describe('Inter / JetBrains Mono(fonts.css)', () => {
  const blocks = faces(read('styles/fonts.css'))

  it('两段 @font-face:族名、swap、全字重、拉丁变量字体各一个文件', () => {
    expect(blocks.length).toBe(2)
    expect(blocks.map((b) => field(b, 'font-family'))).toEqual(["'Inter'", "'JetBrains Mono'"])
    for (const b of blocks) {
      expect(field(b, 'font-display')).toBe('swap')
      expect(field(b, 'font-weight')).toBe('100 900')
      expect(field(b, 'unicode-range')).toContain('U+0000-00FF')
    }
    expect(field(blocks[0], 'src')).toBe(
      "url('../assets/fonts/inter/inter-latin-wght-normal.woff2') format('woff2-variations')")
    expect(field(blocks[1], 'src')).toContain('../assets/fonts/jetbrains-mono/jetbrains-mono-latin-wght-normal.woff2')
  })

  it('字体文件在仓库内、无外链', () => {
    expect(read('styles/fonts.css')).not.toMatch(/https?:\/\//)
    for (const rel of ['inter/inter-latin-wght-normal.woff2', 'jetbrains-mono/jetbrains-mono-latin-wght-normal.woff2']) {
      expect(existsSync(path.resolve(src, 'assets/fonts', rel)), rel).toBe(true)
    }
  })
})

describe('Noto Sans SC 分片(fonts-cjk.css,generate.py 生成)', () => {
  const css = read('styles/fonts-cjk.css')
  const blocks = faces(css)

  it('每段族名 Noto Sans SC、swap、全字重、带 unicode-range', () => {
    expect(blocks.length).toBeGreaterThan(50)
    for (const b of blocks) {
      expect(field(b, 'font-family')).toBe("'Noto Sans SC'")
      expect(field(b, 'font-display')).toBe('swap')
      expect(field(b, 'font-weight')).toBe('100 900')
      expect(field(b, 'unicode-range')).toMatch(/^U\+/)
    }
    expect(css).not.toMatch(/https?:\/\//)
  })

  it('引用的文件都存在,目录里的 woff2 都被引用(两侧同步)', () => {
    const referenced = blocks.map((b) => field(b, 'src').match(/url\('([^']+)'\)/)![1])
    for (const rel of referenced) {
      expect(existsSync(path.resolve(src, 'styles', rel)), rel).toBe(true)
    }
    const onDisk = readdirSync(path.resolve(src, 'assets/fonts/noto-sans-sc'))
      .filter((f) => f.endsWith('.woff2'))
      .map((f) => `../assets/fonts/noto-sans-sc/${f}`).sort()
    expect(referenced.sort()).toEqual(onDisk)
  })
})

describe('许可 / 栈序 / 入口', () => {
  it('三款字体目录各带 SIL OFL 1.1 许可文本', () => {
    for (const family of ['inter', 'jetbrains-mono', 'noto-sans-sc']) {
      const license = readFileSync(path.resolve(src, 'assets/fonts', family, 'LICENSE'), 'utf8')
      expect(license, family).toContain('SIL Open Font License')
      expect(license, family).toContain('Version 1.1')
    }
  })

  it('theme.css:--font-sans 以 Inter → Noto Sans SC 开头,--font-mono 以 JetBrains Mono 开头', () => {
    const theme = read('styles/theme.css')
    const sans = theme.match(/--font-sans: ([^;]+);/)![1]
    const mono = theme.match(/--font-mono: ([^;]+);/)![1]
    expect(families(sans).slice(0, 2)).toEqual(['Inter', 'Noto Sans SC'])
    expect(families(sans).slice(-1)).toEqual(['sans-serif'])
    expect(families(mono)[0]).toBe('JetBrains Mono')
    // 日志里的中文要落到 Noto Sans SC,且排在通用 monospace 之前
    const monoFamilies = families(mono)
    expect(monoFamilies.indexOf('Noto Sans SC')).toBeGreaterThan(0)
    expect(monoFamilies.indexOf('Noto Sans SC')).toBeLessThan(monoFamilies.indexOf('monospace'))
  })

  it('tailwind.config fontFamily.sans 与 --font-sans 同源(逐项同序)', () => {
    const tw = read('../tailwind.config.js')
    const sans = tw.match(/sans: \[([\s\S]*?)\],/)![1]
    expect(families(sans)).toEqual(families(read('styles/theme.css').match(/--font-sans: ([^;]+);/)![1]))
  })

  it('main.ts 在 theme.css 之前加载两张字体表;index.html 预加载两个拉丁文件', () => {
    const main = read('main.ts')
    const at = (p: string) => main.indexOf(`'./styles/${p}'`)
    expect(at('proof/proof.tokens.css')).toBeGreaterThan(-1)
    expect(at('fonts.css')).toBeGreaterThan(at('proof/proof.tokens.css'))
    expect(at('fonts-cjk.css')).toBeGreaterThan(at('fonts.css'))
    expect(at('theme.css')).toBeGreaterThan(at('fonts-cjk.css'))
    const html = read('../index.html')
    for (const rel of ['inter/inter-latin-wght-normal', 'jetbrains-mono/jetbrains-mono-latin-wght-normal']) {
      expect(html).toContain(`rel="preload" href="/src/assets/fonts/${rel}.woff2" as="font" type="font/woff2" crossorigin`)
    }
  })
})
