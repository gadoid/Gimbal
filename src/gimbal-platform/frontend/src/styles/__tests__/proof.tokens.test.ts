/**
 * Proof 令牌管线 — 真源与派生层的一致性(Proof Design V1.1 §10)。
 *
 *  - proof.tokens.css 必须覆盖 JSON 的每个语义令牌(浅色在 :root,深色在
 *    [data-theme="dark"]),值逐位一致;组件映射层逐项引用语义令牌;
 *  - 稳定名 --proof-dark-* / --proof-light-* 与 RGB 通道齐全(tailwind
 *    <alpha-value> 与常暗 chrome 依赖);
 *  - 手写色值零回归:tailwind.config.js 与五个 token 别名文件不得再出现
 *    hex 字面量(阴影 rgba 与编排器恒暗 JSON 编辑器例外)。
 */
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
import json from '../proof/proof.tokens.json'

const here = path.dirname(fileURLToPath(import.meta.url))
const styles = path.resolve(here, '..')
const read = (p: string) => readFileSync(path.resolve(styles, p), 'utf8')
const kebab = (k: string) => k.replace(/_/g, '-')
const tokens = read('proof/proof.tokens.css')

function block(selector: string): string {
  const start = tokens.indexOf(`${selector} {`)
  const end = tokens.indexOf('\n}', start)
  return tokens.slice(start, end)
}

describe('proof.tokens.css ↔ proof.tokens.json', () => {
  const light = json.semantic.light as Record<string, string>
  const dark = json.semantic.dark as Record<string, string>

  it('浅色语义令牌逐项落在 :root,深色语义令牌逐项落在 [data-theme="dark"],值一致', () => {
    const root = block(':root')
    const darkBlock = block('[data-theme="dark"]')
    for (const [k, v] of Object.entries(light)) {
      expect(root, `--proof-${kebab(k)}`).toContain(`--proof-${kebab(k)}: ${v};`)
      expect(root, `--proof-light-${kebab(k)}`).toContain(`--proof-light-${kebab(k)}: ${v};`)
    }
    for (const [k, v] of Object.entries(dark)) {
      expect(darkBlock, `--proof-${kebab(k)}`).toContain(`--proof-${kebab(k)}: ${v};`)
      expect(root, `--proof-dark-${kebab(k)}`).toContain(`--proof-dark-${kebab(k)}: ${v};`)
    }
  })

  it('品牌原色与 §4.1 色阶:五个原色 × 100/300/500/700/900,与文档色表逐位一致', () => {
    const root = block(':root')
    const table: Record<string, Record<string, string>> = {
      ink: { 100: '#D2D4D6', 300: '#797F85', 500: '#1F2A33', 700: '#172026', 900: '#10151A' },
      mountain: { 100: '#DBE2E6', 300: '#92A7B5', 500: '#496C83', 700: '#375162', 900: '#243642' },
      mist: { 100: '#EDF1F3', 300: '#CAD4DA', 500: '#A7B7C2', 700: '#7D8992', 900: '#545C61' },
      dawn: { 100: '#F7EFE8', 300: '#E6D0BA', 500: '#D6B08C', 700: '#A08469', 900: '#6B5846' },
      snow: { 100: '#FDFDFC', 300: '#FAF8F5', 500: '#F6F3EE', 700: '#B8B6B2', 900: '#7B7A77' },
    }
    for (const [hue, steps] of Object.entries(table)) {
      expect(root).toContain(`--proof-brand-${hue}: ${(json.primitive as Record<string, string>)[hue]};`)
      for (const [step, hex] of Object.entries(steps)) {
        expect(root, `--proof-brand-${hue}-${step}`).toContain(`--proof-brand-${hue}-${step}: ${hex};`)
      }
    }
  })

  it('组件映射层逐项引用语义令牌(规范 component 节)', () => {
    const root = block(':root')
    for (const [k, v] of Object.entries(json.component as Record<string, string>)) {
      expect(root).toContain(`--proof-component-${kebab(k)}: var(--proof-${kebab(v)});`)
    }
  })

  it('RGB 通道齐全:随主题 / 深色稳定名 / 浅色稳定名', () => {
    const root = block(':root')
    const darkBlock = block('[data-theme="dark"]')
    for (const k of Object.keys(light)) {
      expect(root).toMatch(new RegExp(`--proof-rgb-${kebab(k)}: \\d+ \\d+ \\d+;`))
      expect(root).toMatch(new RegExp(`--proof-dark-rgb-${kebab(k)}: \\d+ \\d+ \\d+;`))
      expect(root).toMatch(new RegExp(`--proof-light-rgb-${kebab(k)}: \\d+ \\d+ \\d+;`))
      expect(darkBlock).toMatch(new RegExp(`--proof-rgb-${kebab(k)}: \\d+ \\d+ \\d+;`))
    }
    // 通道值与 hex 同源(抽查 primary / bg)
    expect(root).toContain('--proof-light-rgb-primary: 73 108 131;')
    expect(darkBlock).toContain('--proof-rgb-bg: 21 29 36;')
  })
})

describe('手写色值零回归', () => {
  it('tailwind.config.js 不含 hex 字面量(全部引用 --proof-* / --sig-*)', () => {
    const cfg = readFileSync(path.resolve(styles, '../../tailwind.config.js'), 'utf8')
    const code = cfg.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '')
    expect(code).not.toMatch(/#[0-9a-fA-F]{6}\b/)
    expect(code).toContain("'var(--proof-primary)'")
    expect(code).toContain("'var(--proof-nav)'")
  })

  it('token 别名层不含 hex:theme / dual-theme / scenario-lib / service-area / tailwind', () => {
    for (const f of ['theme.css', 'dual-theme.css', 'scenario-lib.css', 'service-area.css', 'tailwind.css']) {
      const css = read(f).replace(/\/\*[\s\S]*?\*\//g, '')
      // 允许:阴影里的中性 rgba(16, 21, 28)(非调色板色)
      expect(css, f).not.toMatch(/#[0-9a-fA-F]{6}\b/)
    }
  })

  it('composer.css 只剩恒暗 JSON 编辑器的三个 hex', () => {
    const css = read('composer.css').replace(/\/\*[\s\S]*?\*\//g, '')
    const hexes = css.match(/#[0-9a-fA-F]{6}\b/g) ?? []
    expect(hexes.map((h) => h.toLowerCase()).sort()).toEqual(['#1e1e2e', '#313244', '#a6e3a1'])
  })

  it('main.ts 最先加载 proof.tokens.css(其后每个样式表的令牌都是它的别名)', () => {
    const main = readFileSync(path.resolve(styles, '../main.ts'), 'utf8')
    const imports = main.match(/import '\.\/styles\/[^']+'/g) ?? []
    expect(imports[0]).toBe("import './styles/proof/proof.tokens.css'")
  })
})
