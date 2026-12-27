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

test('好友地点信可收下、私密记一笔、拆信，撤回后阅读页收起', async (t) => {
  const origin = process.env.TRACE_E2E_ORIGIN
  assert.ok(['127.0.0.1', 'localhost'].includes(new URL(origin).hostname))
  assert.equal((await (await fetch(origin + '/api/v1/config')).json()).testing, true)
  const browser = await chromium.launch(
    process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : { channel: 'msedge' },
  )
  t.after(() => browser.close())
  const suffix = randomUUID().slice(0, 8)
  const call = async (p, path, data, method = 'POST') => {
    const r = await p.request.fetch('/api/v1/' + path, { method, data })
    assert.ok(r.ok(), await r.text())
    return r.json()
  }
  async function register(handle, display_name, width) {
    const p = await browser.newPage({ baseURL: origin, viewport: { width, height: 780 }, hasTouch: true })
    p.setDefaultTimeout(8500)
    await call(p, 'auth/register', { handle: handle + suffix, display_name, password: 'Trace-Test1234' })
    return p
  }
  const a = await register('sender', '寄信同学', 375)
  const b = await register('reader', '收信同学', 320)
  const reader = await call(b, 'me', undefined, 'GET')
  const req = await call(a, 'friend-requests', { target_user_id: reader.id })
  await call(b, 'friend-requests/' + req.id + '/status', { status: 'accepted' }, 'PUT')
  // Even a normally public preset must let the reader keep a letter visit private.
  await call(
    b,
    'me',
    {
      settings: {
        quick_record: {
          shown: ['text', 'location', 'audience'],
          photo_limit: 1,
          visibility: 'public',
          share_duration: null,
          show_location: true,
          review: false,
          topics: [],
        },
      },
    },
    'PATCH',
  )
  const city = await call(a, 'places', { kind: 'city', name: '鹤城' + suffix })
  const site = await call(a, 'places', {
    kind: 'place',
    name: '北门书店' + suffix,
    parent_id: city.id,
    point: { lat: 30.5, lon: 114.3 },
  })
  const message = '这次记得看二楼的书架。'
  const click = (p, name) => p.getByText(name, { exact: true }).first().click()
  await a.goto('/users/' + reader.id)
  await a.getByRole('link', { name: '写地点信' }).click()
  await a.getByLabel('写给收信同学').fill(message)
  await click(a, '选择一个公开地点')
  await a.getByPlaceholder('搜索地点名称').fill(site.name)
  await a.locator('.result').filter({ hasText: site.name }).first().click()
  await click(a, '30 天')
  await click(a, '寄出这封信')
  await a.getByText('寄给 收信同学').waitFor()
  const sent = await a.locator('.envelope-card').innerText()
  assert.ok(!sent.includes(message))
  await b.goto('/inbox?kind=capsule')
  await b.locator('.event-link').filter({ hasText: '地点来信' }).click()
  await b.locator('.envelope-card.current').waitFor()
  assert.equal(await b.getByText(message).count(), 0)
  await click(b, '收下这封信')
  await click(b, site.name)
  await click(b, '下次在这里记足迹就能拆信')
  await click(b, '在这里记一笔')
  await b.getByLabel('足迹内容').fill('借到了上次的书')
  await click(b, '仅自己保存')
  await click(b, '有一封信可以拆开')
  await click(b, '拆信')
  await b.getByText(message).waitFor()
  assert.ok(await b.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await a.reload()
  assert.equal(await a.locator('.envelope-card').innerText(), sent)
  await click(a, '撤回')
  await a.getByRole('dialog').getByText('确定', { exact: true }).click()
  await a.getByText('你寄给好友的信会出现在这里。').waitFor()
  await b.evaluate(() => window.dispatchEvent(new Event('focus')))
  await b.getByText(message).waitFor({ state: 'detached' })
  assert.equal(await b.locator('.envelope-card').count(), 0)
})
