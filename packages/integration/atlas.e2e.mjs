import { test } from 'node:test'
import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

const origin = process.env.TRACE_E2E_ORIGIN
test('两人建立地图册、共同选点、弱网补传、选片成册并解除', async (t) => {
  assert.ok(['127.0.0.1', 'localhost'].includes(new URL(origin).hostname))
  assert.equal((await (await fetch(origin + '/api/v1/config')).json()).testing, true)
  const browser = await chromium.launch(
    process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : { channel: 'msedge' },
  )
  t.after(() => browser.close())
  const errors = []
  async function account(width) {
    const p = await browser.newPage({ baseURL: origin, viewport: { width, height: 830 } })
    p.setDefaultTimeout(7000)
    p.on('pageerror', (e) => errors.push(e.message))
    await p.route('**/tile.openstreetmap.org/**', (route) => route.abort())
    const handle = 'a' + randomUUID().slice(0, 8)
    const res = await p.request.post('/api/v1/auth/register', {
      data: { handle, display_name: handle, password: 'Trace-Test1234' },
    })
    assert.ok(res.ok(), await res.text())
    return p
  }
  const a = await account(1260),
    b = await account(360)
  const id = (await (await b.request.get('/api/v1/me')).json()).id
  const req = await (await a.request.post('/api/v1/friend-requests', { data: { target_user_id: id } })).json()
  assert.ok(
    (
      await b.request.put('/api/v1/friend-requests/' + req.id + '/status', { data: { status: 'accepted' } })
    ).ok(),
  )
  const click = (p, name) => p.getByRole('button', { name, exact: true }).click()
  const modal = (p) => p.getByRole('dialog')
  const heading = (p, name) => p.getByRole('heading', { name, exact: true }).first().waitFor()
  await a.goto('/me')
  await a.getByText('我们的地图册', { exact: true }).click()
  await a.getByLabel('选择好友').selectOption(id)
  await click(a, '发送邀请')
  await a.getByText('等待对方确认').waitFor()
  await b.goto('/home/friends')
  await b.getByText('我们的地图册', { exact: true }).click()
  await click(b, '接受邀请')
  const city = await (
    await a.request.post('/api/v1/places', {
      data: { kind: 'city', name: '重叠城' + randomUUID().slice(0, 6) },
    })
  ).json()
  const site = await (
    await a.request.post('/api/v1/places', {
      data: { kind: 'place', parent_id: city.id, name: '老茶馆', point: { lat: 30.5, lon: 114.3 } },
    })
  ).json()
  for (const [p, day] of [
    [a, '01'],
    [b, '11'],
  ]) {
    const record = await p.request.post('/api/v1/records', {
      data: { location_id: site.id, body: '只给自己', occurred_at: '2024-08-' + day + 'T01:00:00Z' },
    })
    assert.ok(record.ok(), await record.text())
    await p.reload()
    await click(p, '时空重叠')
    await p.getByRole('checkbox', { name: /老茶馆/ }).check()
    await click(p, '确认参与')
  }
  await b.getByText('相隔 10 天', { exact: true }).waitFor()
  assert.ok(await b.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await click(b, '加入想去')
  await b.getByText('已加入想去', { exact: true }).waitFor()
  await click(b, '撤回授权')
  await click(b, '确定')
  await b.getByRole('checkbox', { name: /老茶馆/ }).waitFor()
  await click(a, '刷新重叠')
  await a.getByText('等待对方选择足迹', { exact: true }).waitFor()
  await click(b, '回到地图册')
  await click(b, '添加地点')
  await b.getByPlaceholder('搜索地点或输入自己的地名').fill('书店')
  await click(b, '自定义双人地点')
  await modal(b)
    .locator('.map-body')
    .click({ position: { x: 128, y: 118 } })
  await click(b, '保存到想去')
  await heading(b, '书店')
  await click(b, '关闭')
  await a.reload()
  await click(a, '想去书店')
  await a.getByText('都想去', { exact: true }).last().waitFor()
  await click(a, '新建旅行')
  await a.getByPlaceholder('给这趟旅行取个名字').fill('我们的第一本')
  await click(a, '创建旅行')
  await click(a, '安排地点')
  await modal(a).getByLabel('选择地点').selectOption({ label: '书店' })
  await click(a, '加入行程')
  await a.locator('.plan-map .trace-pin[title="书店"]').waitFor()
  await click(a, '我们去过了')
  await click(a, '确认到访')
  const img = fileURLToPath(new URL('../server/app/sample_media/book.jpg', import.meta.url))
  await a.route('**/api/v1/media', (route) => route.abort(), { times: 1 })
  await a.locator('input[type=file]').setInputFiles([img, img])
  await click(a, '仅重试失败的 1 张')
  await modal(a).getByAltText('选作代表照').nth(1).click()
  await a.getByPlaceholder('那天你记住了什么？').fill('我的照片')
  await click(a, '保存这一页')
  await modal(a).waitFor({ state: 'hidden' })
  await click(a, '添加地点')
  await a.getByPlaceholder('搜索地点或输入自己的地名').fill('江滩')
  await click(a, '自定义双人地点')
  await click(a, '保存到想去')
  await click(a, '加入行程')
  await click(a, '改期 / 这次没去')
  await click(a, '这次没去')
  await a.getByPlaceholder('没去成的原因（可选）').fill('雨天')
  await a.getByLabel('改去了哪里').selectOption({ index: 1 })
  await click(a, '保存调整')
  await a.getByText('雨天', { exact: true }).waitFor()
  await b.reload()
  await click(b, '查看')
  await click(b, '补照片')
  await b.locator('input[type=file]').setInputFiles(img)
  await modal(b).getByAltText('选作代表照').waitFor()
  await b.getByPlaceholder('那天你记住了什么？').fill('你的照片')
  // Simulate a delayed refresh after saving. Opening the cover picker must include the new photo.
  await b.route(
    '**/atlases/*/map',
    async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 750))
      await route.continue()
    },
    { times: 1 },
  )
  await click(b, '保存这一页')
  await modal(b).waitFor({ state: 'hidden' })
  await click(b, '整理成册')
  await modal(b).getByAltText('封面候选').nth(2).click()
  await click(b, '确认成册')
  await b.getByText('我的照片', { exact: true }).waitFor()
  await b.getByText('你的照片', { exact: true }).waitFor()
  assert.equal(await b.locator('.feature-photo').count(), 2)
  assert.equal(await b.locator('.atlas .map-body').count(), 1)
  await b.locator('.map-stage ~ .reader').waitFor()
  await b.locator('.atlas-map .route-stop[title="书店"]').click()
  await b
    .locator('.reader article.chosen')
    .getByRole('button', { name: /地图定位/ })
    .click()
  await b.waitForFunction(() => document.querySelector('.atlas-map')?.getBoundingClientRect().top >= 0)
  await b.locator('.reader article.chosen').waitFor()
  await b.getByText('留给下次 · 安排').waitFor()
  assert.ok(await b.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await click(b, '编辑行程')
  await b.locator('.map-stage ~ .editor-days').waitFor()
  await click(b, '计划')
  await b.locator('.plan-map .trace-pin[title="书店"]').waitFor()
  await b.getByText('另有 1 站未标位置').waitFor()
  await b.locator('.atlas header button[aria-label="返回"]').click()
  await b.locator('.map-stage ~ .atlas-layout .trip-row').waitFor()
  await b.locator('.atlas-map .route-stop[title="书店"]').waitFor()
  await click(b, '共同地图')
  await b.locator('.atlas-map .trace-pin[title="书店"]').waitFor()
  await click(b, '留给下次')
  await b.locator('.spot-row').filter({ hasText: '江滩' }).waitFor()
  assert.equal(await b.locator('.spot-row').count(), 1)
  await click(b, '同题一拍')
  await click(b, '发起同题')
  await click(modal(b), '拍下你那边的天空')
  await modal(b).getByLabel('选择一张照片').setInputFiles(img)
  await modal(b).getByPlaceholder('写给对方一句话，选填').fill('我的窗外是蓝天')
  await click(modal(b), '封好照片，发给对方')
  await b.getByText('等对方拍完', { exact: true }).waitFor()
  await a.goto('/inbox?kind=duet')
  await a.locator('.event-link').first().click()
  await a.getByRole('button', { name: '交一张照片' }).waitFor()
  assert.equal(await a.getByText('我的窗外是蓝天').count(), 0)
  assert.equal(await a.locator('.paper-front img').count(), 0)
  await click(a, '交一张照片')
  await modal(a).getByLabel('选择一张照片').setInputFiles(img)
  await modal(a).getByPlaceholder('写给对方一句话，选填').fill('我这边快下雨了')
  await click(modal(a), '提交并揭晓')
  const poster = modal(a).getByAltText('拍下你那边的天空 · 双人拼图')
  await poster.waitFor()
  assert.equal(await poster.evaluate((el) => el.naturalWidth), 1440)
  await click(modal(a), '关闭')
  await a.getByText('我的窗外是蓝天', { exact: true }).waitFor()
  await click(b, '刷新地图册')
  await b.getByText('我这边快下雨了', { exact: true }).waitFor()
  assert.ok(await b.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  // Returning to a topic starts with an empty photo, or joins the other person's pending round.
  await click(b, '查看拼图')
  await click(modal(b), '再拍一组')
  assert.equal(await modal(b).locator('#photo-prompt').inputValue(), '拍下你那边的天空')
  assert.ok(await modal(b).getByRole('button', { name: '封好照片，发给对方' }).isDisabled())
  await modal(b).getByLabel('选择一张照片').setInputFiles(img)
  await modal(b).getByPlaceholder('写给对方一句话，选填').fill('第二次的天空')
  await click(modal(b), '封好照片，发给对方')
  await b.locator('.envelope').waitFor()
  await click(b, '查看拼图')
  assert.ok(await modal(b).getByRole('button', { name: '等对方拍完' }).isDisabled())
  await click(modal(b), '关闭')
  await click(a, '刷新地图册')
  await a.locator('.envelope').waitFor()
  await click(a, '查看拼图')
  await click(modal(a), '回应这道题')
  assert.equal(await a.getByText('第二次的天空').count(), 0)
  await modal(a).getByLabel('选择一张照片').setInputFiles(img)
  await click(modal(a), '提交并揭晓')
  await poster.waitFor()
  await modal(a).getByText('第 2 / 2 组').waitFor()
  await click(modal(a), '上一组')
  await modal(a).getByText('第 1 / 2 组').waitFor()
  await poster.waitFor()
  await click(modal(a), '下一组')
  await modal(a).getByText('第 2 / 2 组').waitFor()
  await click(modal(a), '关闭')
  await click(a.locator('.spread-page').filter({ hasText: '第二次的天空' }), '撤回照片')
  await click(a, '确定')
  await a.getByText('第二次的天空', { exact: true }).waitFor({ state: 'detached' })
  await click(a, '查看拼图')
  await poster.waitFor()
  assert.equal(await modal(a).getByRole('navigation', { name: '历次同题拼图' }).count(), 0)
  await click(modal(a), '关闭')
  await click(a, '撤回照片')
  await click(a, '确定')
  await a.locator('.spread-page').waitFor({ state: 'detached' })
  await click(b, '刷新地图册')
  await b.locator('.spread-page').waitFor({ state: 'detached' })
  // Both origins stay on the planning screen. Only a deliberate wish adds a destination.
  await click(b, '中间见')
  await b.locator('.pick-departures').waitFor()
  const tag = randomUUID().slice(0, 8)
  const points = []
  for (const [i, name] of ['东站', '美术馆', '中央公园', '小书店', '西站'].entries()) {
    const saved = await b.request.post('/api/v1/places', {
      data: {
        name: name + tag,
        kind: 'place',
        lat: 31.1,
        lon: 115.4 - i * 0.01,
        parent_id: city.id,
      },
    })
    assert.ok(saved.ok(), await saved.text())
    points.push(await saved.json())
  }
  for (const [button, location] of [
    ['选择我的起点', points[0]],
    ['选择对方的起点', points[4]],
  ]) {
    await click(b, button)
    await modal(b).getByPlaceholder('搜索地点名称').fill(location.name)
    await modal(b).locator('.result').filter({ hasText: location.name }).first().click()
  }
  await click(b, '搜索推荐地点')
  await b.getByLabel('地点关键词').fill(tag)
  const selected = (i) => b.locator('.venue .place-name').filter({ hasText: points[i].name })
  await selected(2).waitFor()
  assert.equal(await b.locator('.meeting-map .meet-origin').count(), 2)
  await click(b, '离我近些')
  await selected(1).waitFor()
  await b.getByRole('slider', { name: '见面地点偏好' }).press('End')
  await selected(3).waitFor()
  await selected(3).click()
  await b.waitForURL('**/places/' + points[3].id)
  await b.goBack()
  await selected(3).waitFor()
  await click(b, '加入想去')
  await b.locator('.venue .wish[aria-pressed=true]').waitFor()
  const atlasId = (await (await a.request.get('/api/v1/atlases')).json())[0].id
  const mapData = await (await a.request.get('/api/v1/atlases/' + atlasId + '/map')).json()
  const additions = mapData.places.filter((p) => p.name.endsWith(tag))
  assert.deepEqual(
    additions.map((p) => [p.public_id, p.wishes]),
    [[points[3].id, [id]]],
  )
  await click(b, '想去清单')
  await selected(3).waitFor()
  await click(b, '安排到旅行计划')
  await modal(b).getByLabel('选择旅行').waitFor()
  await click(modal(b), '关闭')
  await click(b, '取消我的想去')
  await b.locator('.feedback').filter({ hasText: '想去清单中暂无' }).waitFor()
  await click(b, '管理地图册')
  await click(b, '解除地图册')
  await click(b, '确定')
  await b.getByText('下载照片 1').first().waitFor()
  await a.reload()
  await a.getByText('下载照片 2').waitFor()
  // Losing the session in another tab must unmount the private map before rendering a guest page.
  assert.ok((await a.request.post('/api/v1/auth/logout')).ok())
  await a.evaluate(() => window.dispatchEvent(new Event('focus')))
  await a.waitForURL('**/login?redirect=**')
  assert.equal(await a.locator('.atlas').count(), 0)
  assert.deepEqual(errors, [])
})
