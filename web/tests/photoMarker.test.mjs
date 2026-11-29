import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createPhotoMarkerGroup, photoCardLeft, photoCardTop } from '../src/photoMarker.ts'

// 只模拟DOM事件与图片完成通知，不执行网络请求。
class Element extends EventTarget {
  style = {}
  getBoundingClientRect() { return { left: 100, top: 200, width: 32, height: 32 } }
  children = []
  classes = new Set()
  classList = { add: c => this.classes.add(c), remove: c => this.classes.delete(c) }
  append(...nodes) { for (const node of nodes) { node.parent = this; this.children.push(node) } }
  remove() { this.parent.children = this.parent.children.filter(n => n !== this) }
  removeAttribute(name) { delete this[name] }
}
const enter = root => {
  const event = new Event('pointerenter')
  Object.defineProperty(event, 'pointerType', { value: 'mouse' })
  root.dispatchEvent(event)
}
const imageOf = root => root.children[1].children[1].children[0]
test('悬停才加载，跨标点关闭旧卡，失败和销毁后不再展开', () => {
  const previous = globalThis.document
  const previousRequest = globalThis.requestAnimationFrame
  const previousCancel = globalThis.cancelAnimationFrame
  const frames = new Map()
  let nextFrame = 0
  globalThis.requestAnimationFrame = callback => { frames.set(++nextFrame, callback); return nextFrame }
  globalThis.cancelAnimationFrame = id => frames.delete(id)
  globalThis.document = { createElement: () => new Element(), documentElement: { clientWidth: 1000, clientHeight: 720 } }
  const group = createPhotoMarkerGroup()
  try {
    const photo = { imageUrl: 'https://example.org/a.jpg', sourcePageUrl: 'https://example.org/source', author: 'fixture', license: 'fixture' }
    const pin = new Element()
    assert.equal(group.create(pin, 1, '无图'), pin)
    const first = group.create(new Element(), 1, 'A', photo)
    const second = group.create(new Element(), 2, 'B', photo)
    assert.equal(first.children.length, 1)
    enter(first)
    const firstImage = imageOf(first)
    assert.equal(firstImage.src, photo.imageUrl)
    const staleLoad = firstImage.onload
    firstImage.onload()
    assert.ok(first.classes.has('is-open'))
    const card = first.children[1]
    card.getBoundingClientRect = () => ({ width: 200, height: 100 })
    first.getBoundingClientRect = () => ({ left: 960, top: 33, width: 32, height: 32 })
    const tick = () => {
      const [id, callback] = frames.entries().next().value
      frames.delete(id)
      callback()
    }
    tick()
    assert.equal(card.style.left, '-168px')
    assert.equal(card.style.top, '0px')
    assert.equal(card.style.bottom, 'auto')
    globalThis.document.documentElement.clientWidth = 980
    tick()
    assert.equal(card.style.left, '-188px')
    first.getBoundingClientRect = () => ({ left: 960, top: 700, width: 32, height: 32 })
    tick()
    assert.equal(card.style.top, '-88px')
    enter(second)
    assert.equal(first.children.length, 1)
    staleLoad()
    assert.ok(!first.classes.has('is-open'))
    assert.equal(frames.size, 0)
    imageOf(second).onerror()
    enter(second)
    assert.equal(second.children.length, 1)
    enter(first)
    const disposedLoad = imageOf(first).onload
    group.dispose()
    disposedLoad()
    enter(first)
    assert.equal(first.children.length, 1)
    assert.ok(!first.classes.has('is-open'))
  } finally {
    group.dispose()
    globalThis.document = previous
    globalThis.requestAnimationFrame = previousRequest
    globalThis.cancelAnimationFrame = previousCancel
  }
})

test('照片卡右侧不足向左展开，左右边缘保持8px留白', () => {
  assert.equal(photoCardLeft(100, 32, 200, 1000), 0)
  assert.equal(photoCardLeft(960, 32, 200, 1000), -168)
  assert.equal(photoCardLeft(0, 32, 200, 1000), 8)
  assert.equal(photoCardLeft(985, 32, 200, 1000), -193)
})

test('照片卡顶边不足向下展开，底边不足保持视口内，正常位置沿用上展', () => {
  assert.equal(photoCardTop(200, 32, 100, 720), -66)
  assert.equal(photoCardTop(33, 32, 100, 720), 0)
  assert.equal(photoCardTop(0, 32, 100, 720), 8)
  assert.equal(photoCardTop(700, 32, 100, 720), -88)
})
