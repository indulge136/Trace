import { test } from 'node:test'
import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { randomUUID } from 'node:crypto'

test('手机在地点写信，再次记录后拆信', async (t) => {
  const origin = process.env.TRACE_E2E_ORIGIN
  assert.ok(['127.0.0.1', 'localhost'].includes(new URL(origin).hostname))
  assert.equal((await (await fetch(origin + '/api/v1/config')).json()).testing, true)
  const browser = await chromium.launch(
    process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : { channel: 'msedge' },
  )
  t.after(() => browser.close())
  const p = await browser.newPage({ baseURL: origin, viewport: { width: 360, height: 800 } })
  p.setDefaultTimeout(6500)
  const handle = 'c' + randomUUID().slice(0, 8)
  const create = async (path, data) => {
    const r = await p.request.post('/api/v1/' + path, { data })
    assert.ok(r.ok(), await r.text())
    return r.json()
  }
  await create('auth/register', { handle, display_name: handle, password: 'Trace-Test1234' })
  const city = await create('places', { kind: 'city', name: '江城' + handle })
  const site = await create('places', {
    kind: 'place',
    name: '天台' + handle,
    parent_id: city.id,
    point: { lat: 30.5, lon: 114.3 },
  })
  const click = (name) => p.getByText(name, { exact: true }).first().click()
  await p.goto('/places/' + site.id)
  await click('写时光胶囊')
  await p.getByLabel('给未来的自己').fill('再见，天台上的风。')
  await click('下次到访')
  await click('封存这封信')
  await click('在这里记一笔')
  await p.locator('textarea').first().fill('再次回来')
  await click('仅自己保存')
  await click('有一封信可以拆开')
  await click('拆信')
  await p.getByText('再见，天台上的风。').waitFor()
  assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
})
