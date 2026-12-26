import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { test } from 'node:test'
import { chromium } from 'playwright'

const { wgs2gcj } = createRequire(new URL('../web/package.json', import.meta.url))('eviltransform')
const baseURL = `http://localhost:${process.env.TRACE_PORT || '18081'}`

// Run separately against the Wuhan preview. This checks the actual SDK projection.
test('高德底图和探店气泡在路线定位、缩放和拖动后保持对齐', async (t) => {
  const browser = await chromium.launch(
    process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : { channel: 'msedge' },
  )
  t.after(() => browser.close())
  const page = await browser.newPage({
    baseURL,
    viewport: { width: 1366, height: 820 },
  })
  const alerts = []
  page.on('dialog', async (dialog) => {
    alerts.push(dialog.type())
    await dialog.dismiss()
  })
  const { items } = await (await page.request.get('/api/v1/visits?limit=40')).json()
  assert.ok(items.some(({ place }) => place.sample_poi), '未加载高德示例地点')
  const places = Object.fromEntries(items.map(({ place }) => [place.name, wgs2gcj(place.lat, place.lon)]))
  await page.addInitScript(() => {
    // Capture the SDK instance before the application's script.onload runs.
    document.addEventListener(
      'load',
      (event) => {
        if (!event.target.src?.startsWith('https://webapi.amap.com/maps?')) return
        window.AMap.Map = new Proxy(window.AMap.Map, {
          construct(Map, args) {
            window.testMap = Reflect.construct(Map, args)
            return window.testMap
          },
        })
      },
      true,
    )
  })
  async function check(label) {
    const errors = await page.evaluate((places) => {
      const base = document.querySelector('.amap-base').getBoundingClientRect()
      const offsets = []
      for (const pin of document.querySelectorAll('.trace-pin')) {
        const rect = pin.getBoundingClientRect()
        const x = rect.left - base.left + 25
        const y = rect.top - base.top + 54
        if (x < 0 || x > base.width || y < 0 || y > base.height) continue
        const { lng, lat } = places[pin.title]
        const point = window.testMap.lngLatToContainer([lng, lat])
        offsets.push([pin.title, Math.hypot(x - point.x, y - point.y)])
      }
      return offsets
    }, places)
    assert.ok(errors.length, label + '没有可见气泡')
    for (const [name, px] of errors) assert.ok(px < 2, `${label}，${name}偏移 ${px} px`)
  }
  await page.goto('/visits')
  await page.locator('.geo-canvas.amap .trace-pin').first().waitFor()
  const click = (name) => page.getByRole('button', { name, exact: true }).click()
  await click('顺路接单')
  await page.locator('.example').click()
  await click('推荐沿途订单')
  await page.locator('.visit-path').waitFor()
  await check('路线定位')
  await page.getByTitle('缩小', { exact: true }).click()
  await check('缩小')
  const box = await page.locator('.map-body').boundingBox()
  const x = box.x + box.width / 2
  const y = box.y + box.height / 2
  await page.mouse.move(x - 140, y)
  await page.mouse.down()
  await page.mouse.move(x, y - 90, { steps: 12 })
  await check('拖动中')
  await page.mouse.up()
  await page.getByTitle('放大', { exact: true }).click()
  await check('放大')
  assert.deepEqual(alerts, [], '高德底图初始化不应触发弹窗')
})
