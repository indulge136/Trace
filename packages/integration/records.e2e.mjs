import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import test from 'node:test'
import { chromium } from 'playwright'

const origin = process.env.TRACE_E2E_ORIGIN
const password = 'Test-' + randomUUID()
const api = '/api/v1'
const click = (page, name) => page.getByRole('button', { name, exact: true }).click()
async function prepare(t) {
  const url = new URL(origin)
  assert.ok(['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname))
  const response = await fetch(new URL(api + '/config', url), { redirect: 'error' })
  assert.equal((await response.json()).testing, true)
  const browser = await chromium.launch({
    headless: true,
    ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : { channel: 'msedge' }),
  })
  t.after(() => browser.close())
  return browser
}
async function json(context, path, data, method = 'POST') {
  const response = await context.request.fetch(api + path, { method, data })
  assert.ok(response.ok(), path + ' ' + (await response.text()))
  return response.json()
}
async function user(browser, display_name, width) {
  const context = await browser.newContext({
    baseURL: origin,
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai',
    viewport: { width, height: 840 },
  })
  const handle = randomUUID()
  const me = await json(context, '/auth/register', { handle, display_name, password })
  const page = await context.newPage()
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.setDefaultTimeout(10000)
  return { context, me, page, errors }
}
const opts = { skip: !origin, timeout: 100000 }
test('手机上传照片、保存草稿、按分组分享、回应和撤权', opts, async (t) => {
  const browser = await prepare(t)
  const author = await user(browser, '记录者', 360)
  const viewer = await user(browser, '看星星的人', 1220)
  const req = await json(author.context, '/friend-requests', { target_user_id: viewer.me.id })
  await json(viewer.context, '/friend-requests/' + req.id + '/status', { status: 'accepted' }, 'PUT')
  await json(author.context, '/groups', { name: '观星小组', member_ids: [viewer.me.id] })
  const city = await json(author.context, '/places', {
    kind: 'city',
    name: '静湖城' + randomUUID().slice(0, 5),
  })
  const place = await json(author.context, '/places', {
    kind: 'place',
    name: '天文台',
    parent_id: city.id,
    point: { lat: 30.23, lon: 110.35 },
  })
  const { page } = author
  await page.goto('/record?node_id=' + place.id)
  await page.getByLabel('足迹内容').fill('拍到了银河')
  const photo = fileURLToPath(new URL('../server/app/sample_media/river.jpg', import.meta.url))
  await page.locator('input[type=file]').first().setInputFiles(photo)
  await page.getByAltText('已选照片').waitFor()
  await page.getByRole('checkbox', { name: '补充探店或体验信息' }).check()
  await page.getByLabel('人均（元）').fill('0')
  await click(page, '指定亲友')
  await click(page, '观星小组 · 1')
  await page.getByLabel('对外展示位置').selectOption(city.id)
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await click(page, '保存草稿')
  await page.waitForURL('**/me/drafts')
  await page.getByText('拍到了银河').click()
  await click(page, '分享给看星星的人')
  await page.waitForURL('**/records/*')
  await page.getByText('人均 ¥0').waitFor()
  await viewer.page.goto('/home/friends')
  await viewer.page.getByText('拍到了银河').click()
  await viewer.page.getByRole('link', { name: city.name }).waitFor()
  assert.equal(await viewer.page.getByText('天文台').count(), 0)
  const mediaUrl = await viewer.page.getByAltText('查看足迹照片').getAttribute('src')
  assert.equal((await viewer.context.request.get(mediaUrl)).status(), 200)
  await click(viewer.page, '喜欢')
  await viewer.page.getByText('已回应 · 喜欢').waitFor()
  await page.reload()
  await page.getByText('· 喜欢').waitFor()
  await page.getByRole('link', { name: '查看这一天' }).click()
  await page.getByText('记录点连线').waitFor()
  await page.getByText('拍到了银河').click()
  await click(page, '收回')
  await click(page, '确定')
  await page.getByText(/· 仅自己/).waitFor()
  await viewer.page.reload()
  await viewer.page.getByText(/这条记录暂时无法查看/).waitFor()
  assert.equal((await viewer.context.request.get(mediaUrl + '?variant=thumb')).status(), 404)
  assert.deepEqual([...viewer.errors, ...author.errors], [])
})

test('前台行程中断后重新计时，确认才产生私密记录', opts, async (t) => {
  const browser = await prepare(t)
  const { page, context, errors } = await user(browser, '探路者', 390)
  await page.clock.install({ time: new Date('2024-01-02T01:00:00Z') })
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'geolocation', {
      value: {
        getCurrentPosition(ok) {
          ok({ timestamp: Date.now(), coords: { latitude: 30.57, longitude: 114.32, accuracy: 35 } })
        },
      },
    })
    Object.defineProperty(navigator, 'permissions', { value: { query: async () => ({ state: 'granted' }) } })
  })
  await page.goto('/me/journey')
  await click(page, '开启本次行程')
  await page.clock.runFor(8 * 60000)
  await click(page, '暂停')
  await click(page, '继续定位')
  await page.clock.runFor(10 * 60000)
  assert.equal(await page.getByText('仅自己保留').count(), 0)
  await page.clock.runFor(6 * 60000)
  assert.deepEqual((await json(context, '/records?scope=mine', undefined, 'GET')).items, [])
  await click(page, '编辑')
  await page.getByLabel('私人地点名称').fill('晨练的树荫')
  await click(page, '仅自己保留')
  await page.getByText('晨练的树荫 · 已保留').waitFor()
  await click(page, '结束行程')
  const { items } = await json(context, '/records?scope=mine', undefined, 'GET')
  assert.equal(items.length, 1)
  assert.equal(items[0].place.scope, 'private')
  assert.equal(items[0].visibility, 'private')
  assert.deepEqual(errors, [])
})
