/** download.ts — browser file-download helper (was duplicated in
 *  scenario-draft store + Scenarios.vue exportRow). */

function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function downloadFile(filename: string, content: string, mime: string): void {
  saveBlob(new Blob([content], { type: `${mime};charset=utf-8` }), filename)
}

/** 后端生成的文件流(已带编码与 BOM 的 CSV 导出等)原样落盘 —— 不经文本
 *  解码再编码:Blob.text() 会把开头的 BOM 剥掉,Excel 就不认中文了。 */
export function downloadBlob(filename: string, blob: Blob): void {
  saveBlob(blob, filename)
}
