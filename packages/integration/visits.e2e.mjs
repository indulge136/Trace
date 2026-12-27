import { test } from 'node:test'
import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { randomUUID } from 'node:crypto'
const origin = process.env.TRACE_E2E_ORIGIN

test('桌面发单、手机现场交付、验收与积分到账', async (t) => {
  assert.ok(['127.0.0.1', 'localhost'].includes(new URL(origin).hostname))
  assert.equal((await (await fetch(origin + '/api/v1/config')).json()).testing, true)
  const browser = await chromium.launch(
    process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : { channel: 'msedge' },
  )
  t.after(() => browser.close())
  const errors = []
  async function account(width) {
    const page = await browser.newPage({
      baseURL: origin,
      viewport: { width, height: 840 },
    })
    page.on('pageerror', (e) => errors.push(e.message))
    page.setDefaultTimeout(6000)
    const handle = 'v' + randomUUID().slice(0, 8)
    const result = await page.request.post('/api/v1/auth/register', {
      data: { handle, display_name: handle, password: 'Trace-Test1234' },
    })
    assert.ok(result.ok(), await result.text())
    return page
  }
  const a = await account(1280),
    b = await account(360)
  const create = async (data) => {
    const r = await a.request.post('/api/v1/places', { data })
    assert.ok(r.ok(), await r.text())
    return (await r.json()).id
  }
  const city = await create({
    kind: 'city',
    name: '汉城' + randomUUID().slice(0, 5),
  })
  const name = '武汉早餐店' + randomUUID().slice(0, 5)
  const id = await create({
    kind: 'place',
    name,
    parent_id: city,
    point: { lat: 30.5902, lon: 114.2958 },
  })
  const start = '起点' + randomUUID().slice(0, 6)
  const end = '终点' + randomUUID().slice(0, 6)
  await create({ kind: 'place', name: start, parent_id: city, point: { lat: 30.5901, lon: 114.2957 } })
  await create({ kind: 'place', name: end, parent_id: city, point: { lat: 30.6081, lon: 114.2653 } })
  const click = (p, text) => p.getByRole('button', { name: text, exact: true }).click()
  async function checkPlaceMap(page) {
    const before = page.url()
    const trigger = page.getByRole('button', { name: '在地图上查看' + name })
    await trigger.click({ timeout: 3000 })
    assert.equal(await page.getByRole('dialog').count(), 0)
    const marker = page.locator(`.trace-pin[title="${name}"]`)
    await marker.locator('.focused').waitFor()
    assert.equal(await marker.locator('.pin-face').textContent(), '📷')
    const map = await page.locator('.map-body').boundingBox()
    const pin = await marker.boundingBox()
    assert.ok(Math.abs(pin.x + pin.width / 2 - map.x - map.width / 2) < 2)
    assert.ok(Math.abs(pin.y + 54 - map.y - map.height / 2) < 2)
    assert.equal(page.url(), before)
  }
  await a.goto('/places/' + id)
  await a.getByRole('main').getByText('帮我看看', { exact: true }).click()
  await a.getByPlaceholder('一句话描述你想确认的事').fill('带娃早餐店入口探访')
  await click(a, '下一步')
  await a.getByPlaceholder('希望对方在现场确认什么？').first().fill('门口有没有台阶？')
  await click(a, '下一步')
  await click(a, '积分悬赏')
  await click(a, '确认发布')
  await a.getByText('等待接单', { exact: true }).first().waitFor()
  await checkPlaceMap(a)
  // A delayed scroll event must not undo a click on an already visible place.
  const hall = await browser.newPage({ baseURL: origin, viewport: { width: 1280, height: 840 } })
  hall.setDefaultTimeout(6000)
  await hall.route('**/api/v1/visits?*', async (route) => {
    const response = await route.fetch()
    const task = (await response.json()).items.find((item) => item.place.id === id)
    const items = Array.from({ length: 15 }, (_, i) => ({
      ...task,
      id: 'test-' + i,
      place: { ...task.place, name: name + i, lat: task.place.lat + i * 0.001 },
    }))
    await route.fulfill({ response, json: { items } })
  })
  await hall.goto('/visits')
  await hall.locator('#visit-test-4').evaluate(async (card) => {
    const list = card.parentElement
    const scrolled = new Promise((resolve) => list.addEventListener('scroll', resolve, { once: true }))
    list.scrollTop = card.previousElementSibling.offsetTop + 5
    card.querySelector('.v-place').click()
    await scrolled
  })
  await hall.locator('#visit-test-4.picked').waitFor()
  await hall.locator(`.trace-pin[title="${name}4"] .focused`).waitFor()
  await hall.locator('#visit-test-7').evaluate((card) => {
    card.parentElement.scrollTop = card.offsetTop + 5
  })
  await hall.locator('#visit-test-7.picked').waitFor()
  await hall.close()
  await b.goto('/home/discover')
  await b.locator('.modes').waitFor()
  assert.equal(await b.locator('.mobile-head a[href="/me"]').count(), 0)
  await b.locator('.mobile-head a[href="/inbox"]').waitFor()
  const navigation = await b.locator('.bottom-nav a').allTextContents()
  assert.deepEqual(
    navigation.map((label) => label.trim()),
    ['首页', '饭搭子', '记足迹', '好友', '我的'],
  )
  assert.deepEqual(await b.locator('.modes button').allTextContents(), ['热门', '附近', '最新', '帮我看看'])
  await b.locator('.modes').getByText('帮我看看').click()
  await b.getByText('带娃早餐店入口探访').first().waitFor()
  for (const width of [360, 375, 390, 899, 900]) {
    await b.setViewportSize({ width, height: 844 })
    assert.ok(await b.evaluate(() => document.documentElement.scrollWidth <= innerWidth), String(width))
  }
  await b.setViewportSize({ width: 360, height: 844 })
  const map = await b.locator('.map-panel').boundingBox()
  const sheet = await b.locator('.sheet').boundingBox()
  assert.ok(map.height > 100 && map.y + map.height <= sheet.y + 1)
  await click(b, '展开帖子')
  await checkPlaceMap(b)
  assert.equal(await b.locator('.drag').getAttribute('aria-expanded'), 'false')
  await b.locator('.map-panel .trace-pin').first().click()
  await b.locator('.v-task.picked').waitFor()
  assert.equal(await b.locator('.visit-actions select').count(), 0)
  await click(b, '顺路接单')
  const dialog = b.getByRole('dialog', { name: '顺路接单' })
  await dialog.getByLabel('起点', { exact: true }).fill(start)
  await dialog.locator('.results button').first().click()
  await dialog.getByLabel('终点', { exact: true }).fill(end)
  await dialog.locator('.results button').first().click()
  await click(dialog, '推荐沿途订单')
  await b.locator('.visit-path').waitFor()
  await b
    .locator('.v-task')
    .filter({ hasText: name })
    .getByText(/距路线约/)
    .waitFor()
  await checkPlaceMap(b)
  await b.reload()
  await b.locator('.v-task').filter({ hasText: name }).waitFor()
  await b.locator('.v-task').filter({ hasText: name }).getByText('带娃早餐店入口探访').click()
  await b.getByLabel('我与商家没有利益关系').check()
  await click(b, '顺路接单')
  await click(b, '开始观察')
  await b.getByRole('link', { name: '填写报告' }).click()
  await b.getByPlaceholder('写下现场细节或无法确认的原因').fill('门口两级台阶，旁边有坡道')
  await click(b, '保存草稿')
  await b.getByText('草稿已保存').first().waitFor()
  await b.reload()
  await b.locator('textarea').first().waitFor()
  assert.match(await b.locator('textarea').first().inputValue(), /坡道/)
  await click(b, '提交报告')
  await b.getByText('待验收', { exact: true }).first().waitFor()
  await a.reload()
  await a.getByText('门口两级台阶，旁边有坡道').first().waitFor()
  await click(a, '确认验收')
  await a.getByText('已完成', { exact: true }).first().waitFor()
  const balance = await (await b.request.get('/api/v1/visits/wallet')).json()
  assert.equal(balance.available, 108)
  await b.goto('/me')
  await b.getByText('我的互助', { exact: true }).click()
  await b.waitForURL('**/me/visits')
  await click(b, '接单')
  await b.locator('.v-task').filter({ hasText: name }).getByText('已完成').waitFor()
  await a.goto('/visits?scope=posted')
  await a.waitForURL('**/me/visits?scope=posted')
  await a.locator('.v-task').filter({ hasText: name }).getByText('已完成').waitFor()
  assert.equal(
    await a.getByRole('button', { name: '发布', exact: true }).getAttribute('aria-pressed'),
    'true',
  )
  await a.goto('/visits/new?place_id=' + id)
  await click(a, '排队')
  await click(a, '有无座位')
  await click(a, '30 分钟')
  await a.getByPlaceholder('一句话描述你想确认的事').fill('门外有长椅吗')
  await click(a, '下一步')
  const seating = a.getByPlaceholder('希望对方在现场确认什么？')
  assert.equal(await seating.count(), 1)
  assert.match(await seating.inputValue(), /长椅/)
  await seating.fill('最近的长椅在哪里？')
  await click(a, '上一步')
  await click(a, '下一步')
  assert.equal(await seating.inputValue(), '最近的长椅在哪里？')
  await click(a, '下一步')
  assert.equal(await a.getByRole('button', { name: '免费互助' }).getAttribute('aria-pressed'), 'true')
  await click(a, '确认发布')
  await a.getByText('等待接单', { exact: true }).first().waitFor()
  await b.goto(a.url())
  await b.getByText('免费互助', { exact: true }).waitFor()
  await b.getByLabel('我与商家没有利益关系').check()
  await click(b, '我来帮忙')
  await click(b, '开始观察')
  await b.getByRole('link', { name: '填写报告' }).click()
  await b.getByPlaceholder('写下现场细节或无法确认的原因').fill('入口右边有一排靠背长椅。')
  await click(b, '提交报告')
  await b.getByText('待验收', { exact: true }).first().waitFor()
  await a.reload()
  await click(a, '确认验收')
  await a.getByText('已完成', { exact: true }).first().waitFor()
  await a.getByText('给帮忙的人回封信', { exact: true }).click()
  const letter = a.getByRole('dialog', { name: '给帮忙的人回封信' })
  await click(letter, '心里有底了')
  const body = '奶奶在你说的长椅上歇了会儿，帮大忙了！'
  await letter.getByLabel('回信内容').fill(body)
  await click(letter, '寄出回信')
  await a.locator('#visit-thanks').getByText(body).waitFor()
  await b.reload()
  await b.getByText('拆开', { exact: true }).click()
  await b.locator('#visit-thanks').getByText(body).waitFor()
  await click(a, '收回回信')
  await click(a.getByRole('dialog', { name: '请确认' }), '确定')
  await a.locator('#visit-thanks').waitFor({ state: 'detached' })
  await b.reload()
  await b.getByText('已完成', { exact: true }).first().waitFor()
  assert.equal(await b.locator('#visit-thanks').count(), 0)
  assert.deepEqual(await (await b.request.get('/api/v1/visits/wallet')).json(), balance)
  assert.deepEqual(errors, [])
})
