export async function api(path, { method = 'GET', body } = {}) {
  const res = await fetch(path, {
    method,
    headers: body !== undefined ? { 'Content-Type': 'application/json' } : {},
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : res.statusText)
  return data
}

/** Downscale an image source (video or img) to a JPEG data URL. */
export function toJpeg(source, width, height, maxSide = 1024, quality = 0.75) {
  const scale = Math.min(1, maxSide / Math.max(width, height))
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(width * scale)
  canvas.height = Math.round(height * scale)
  canvas.getContext('2d').drawImage(source, 0, 0, canvas.width, canvas.height)
  return canvas.toDataURL('image/jpeg', quality)
}

export function filesToJpegs(files) {
  return Promise.all(
    [...files].map(
      (file) =>
        new Promise((resolve, reject) => {
          const img = new Image()
          img.onload = () => {
            resolve(toJpeg(img, img.naturalWidth, img.naturalHeight))
            URL.revokeObjectURL(img.src)
          }
          img.onerror = reject
          img.src = URL.createObjectURL(file)
        }),
    ),
  )
}

export const timeAgo = (iso) => {
  if (!iso) return '—'
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000))
  if (s < 60) return `${s}s ago`
  if (s < 3600) return `${Math.round(s / 60)}m ago`
  return new Date(iso).toLocaleString()
}

export const clock = (iso) => (iso ? new Date(iso).toLocaleTimeString() : '')
