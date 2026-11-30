import type { PlacePhoto } from './placePhotos'

export function photoCardLeft(left: number, anchorWidth: number, cardWidth: number, viewportWidth: number) {
  const preferred = left + cardWidth > viewportWidth - 8 ? anchorWidth - cardWidth : 0
  return Math.max(8 - left, Math.min(preferred, viewportWidth - 8 - left - cardWidth))
}

export function photoCardTop(top: number, anchorHeight: number, cardHeight: number, viewportHeight: number) {
  const above = anchorHeight + 2 - cardHeight
  const preferred = top + above < 8 ? 0 : above
  return Math.max(8 - top, Math.min(preferred, viewportHeight - 8 - top - cardHeight))
}

// 每批覆盖物独立协调；销毁后异步图片回调不能再展开卡片。
export function createPhotoMarkerGroup() {
  let active: (() => void) | undefined
  const disposers: (() => void)[] = []
  return {
    create(pin: HTMLElement, order: number, name: string, photo?: PlacePhoto) {
      if (!photo) return pin
      const root = document.createElement('div')
      root.className = 'photo-marker'
      root.append(pin)
      let card: HTMLElement | undefined
      let image: HTMLImageElement | undefined
      let timer: ReturnType<typeof setTimeout> | undefined
      let frame: number | undefined
      let dead = false
      let failed = false
      const close = () => {
        clearTimeout(timer)
        if (frame !== undefined) cancelAnimationFrame(frame)
        frame = undefined
        if (image) { image.onload = null; image.onerror = null; image.removeAttribute('src') }
        image = undefined
        card?.remove()
        card = undefined
        root.classList.remove('is-open')
        if (active === close) active = undefined
      }
      const enter = (event: PointerEvent) => {
        if (event.pointerType !== 'mouse' || dead || failed || card) return
        active?.()
        active = close
        card = document.createElement('div')
        card.className = 'marker-photo-card'
        const number = document.createElement('span')
        number.className = 'marker-photo-number'
        number.textContent = String(order)
        const link = document.createElement('a')
        link.className = 'marker-photo-link'
        link.href = photo.sourcePageUrl
        link.target = '_blank'
        link.rel = 'noopener noreferrer'
        link.title = `${name} · ${photo.author} · ${photo.license}`
        const credit = document.createElement('span')
        credit.className = 'marker-photo-credit'
        credit.textContent = `${photo.author} · ${photo.license}`
        image = document.createElement('img')
        const currentImage = image
        image.alt = name
        image.onload = () => {
          if (dead || image !== currentImage || !card) return
          clearTimeout(timer)
          const position = () => {
            if (dead || image !== currentImage || !card) return
            const anchor = root.getBoundingClientRect()
            const bounds = card.getBoundingClientRect()
            const left = `${photoCardLeft(anchor.left, anchor.width, bounds.width,
              document.documentElement.clientWidth)}px`
            const top = `${photoCardTop(anchor.top, anchor.height, bounds.height,
              document.documentElement.clientHeight)}px`
            if (card.style.left !== left) card.style.left = left
            if (card.style.top !== top) card.style.top = top
            if (card.style.bottom !== 'auto') card.style.bottom = 'auto'
            frame = requestAnimationFrame(position)
          }
          position()
          root.classList.add('is-open')
        }
        const fail = () => {
          if (dead || image !== currentImage) return
          failed = true
          close()
        }
        image.onerror = fail
        link.append(image, credit)
        card.append(number, link)
        card.addEventListener('click', (e) => e.stopPropagation())
        root.append(card)
        timer = setTimeout(fail, 15000)
        image.src = photo.imageUrl
      }
      root.addEventListener('pointerenter', enter)
      root.addEventListener('pointerleave', close)
      disposers.push(() => {
        dead = true
        close()
        root.removeEventListener('pointerenter', enter)
        root.removeEventListener('pointerleave', close)
      })
      return root
    },
    dispose() { disposers.forEach((dispose) => dispose()); disposers.length = 0 },
  }
}
