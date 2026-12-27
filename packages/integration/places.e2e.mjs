import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import test from 'node:test'
import { chromium } from 'playwright'

const origin = process.env.TRACE_E2E_ORIGIN
const options = { skip: origin ? false : '需要 TRACE_E2E_ORIGIN 指向隔离库', timeout: 120_000 }
const click = (scope, name) => scope.getByRole('button', { name, exact: true }).click()
const dialog = (page, name) => page.getByRole('dialog', { name, exact: true })

async function start(t) {
  const site = new URL(origin)
  assert.ok(['127.0.0.1', 'localhost', '[::1]'].includes(site.hostname))
  const config = await fetch(new URL('/api/v1/config', site), { redirect: 'error' })
  assert.equal((await config.json()).testing, true)
  const browser = await chromium.launch({
    headless: true,
    ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : { channel: 'msedge' }),
  })
  t.after(() => browser.close())
  return { browser, site }
}

async function register(browser, site, handle, viewport, errors) {
  const context = await browser.newContext({ baseURL: site, locale: 'zh-CN', viewport })
  const page = await context.newPage()
  page.on('pageerror', (error) => errors.push(error.message))
  page.setDefaultTimeout(12_000)
  await page.route('https://tile.openstreetmap.org/**', (route) => route.abort())
  await page.goto('/register?redirect=/search')
  await page.getByPlaceholder('输入用户号').fill(handle)
  await page.getByPlaceholder('至少 8 个字符').fill(randomUUID())
  await click(page, '注册并登录')
  await page.waitForURL('**/search')
  return page
}

test(
  '手机和桌面可补录独立地点、从地图返回地点页提问、按回答关键词回访、逐级新建地区和保存私人地点',
  options,
  async (t) => {
    const { browser, site } = await start(t)
    const errors = []
    const suffix = randomUUID().slice(0, 8)
    const mobile = await register(browser, site.origin, 'ask_' + suffix, { width: 390, height: 844 }, errors)
    const desktop = await register(
      browser,
      site.origin,
      'reply_' + suffix,
      { width: 1280, height: 800 },
      errors,
    )

    const point = '沉浸式听音室' + suffix
    const ask = '有适合老年人的耳机吗？' + suffix
    await mobile.getByRole('searchbox').fill(point)
    await click(mobile, '新增地点')
    const create = dialog(mobile, '添加地点')
    assert.equal(await create.getByPlaceholder('输入名称').inputValue(), point)
    await click(create, '地图标点（选填）')
    await create.getByPlaceholder('纬度').fill('29.7814')
    await create.getByPlaceholder('经度').fill('121.2231')
    await click(create, '确认加入公开目录')
    await mobile.getByRole('heading', { name: point }).waitFor()
    const pointPath = new URL(mobile.url()).pathname
    const saved = await (await mobile.request.get('/api/v1' + pointPath)).json()
    assert.equal(saved.parent_id, null)
    assert.equal(saved.lat, 29.7814)
    await mobile.getByRole('link', { name: '看地图' }).click()
    await mobile.getByText('点位示意').waitFor()
    await mobile.locator('.trace-pin').waitFor()
    await mobile.locator('.range-detail').getByRole('link', { name: point, exact: true }).click()
    await mobile.getByRole('link', { name: '提个问题' }).click()
    await mobile.getByPlaceholder('写下你想了解的具体情况…').fill(ask)
    await click(mobile, '公开提问')
    await mobile.getByRole('heading', { name: ask }).waitFor()
    const questionPath = new URL(mobile.url()).pathname

    await click(desktop, '问答')
    await desktop.getByRole('searchbox').fill(suffix)
    await desktop.getByRole('link', { name: new RegExp(ask) }).click()
    const answer = '可以提前预约听觉辅助设备' + suffix
    await click(desktop, '写回答')
    const editor = dialog(desktop, '写回答')
    await editor.getByPlaceholder('说说你亲身了解的情况…').fill(answer)
    await editor.getByPlaceholder('亲自体验、问过店员或其他说明').fill('询问现场人员')
    await click(editor, '发布回答')
    await desktop.getByText(answer, { exact: true }).waitFor()
    await mobile.goto('/search?scope=questions')
    await mobile.getByRole('searchbox').fill(answer)
    await mobile.getByRole('link', { name: new RegExp(ask) }).click()
    await mobile.waitForURL('**' + questionPath + '#answer-*')
    await mobile.getByText(answer, { exact: true }).waitFor()
    await click(mobile, '有帮助')
    await mobile.getByRole('button', { name: '已标为有帮助' }).waitFor()
    await desktop.reload()
    await desktop.getByText('提问者觉得有帮助').waitFor()

    const city = '湖湾市' + suffix
    const area = '滨湖艺术季' + suffix
    const home = '浮桥展区' + suffix
    await desktop.goto('/search')
    await click(desktop, '补录地点')
    const venue = dialog(desktop, '添加地点')
    await venue.getByPlaceholder('输入名称').fill(home)
    await click(venue, '选择或新建上级地区')
    await click(dialog(desktop, '选择上级城市或区域'), '添加城市或区域')
    await click(dialog(desktop, '添加城市'), '区域')
    const region = dialog(desktop, '添加区域')
    await region.getByPlaceholder('输入名称').fill(area)
    await click(region, '选择或新建上级地区')
    await click(dialog(desktop, '选择上级城市或区域'), '添加城市或区域')
    const newCity = dialog(desktop, '添加城市')
    await newCity.getByPlaceholder('输入名称').fill(city)
    await click(newCity, '确认加入公开目录')
    await region.getByRole('button', { name: city }).waitFor()
    await click(region, '确认加入公开目录')
    await venue.getByRole('button', { name: area }).waitFor()
    await click(venue, '确认加入公开目录')
    await desktop.getByRole('heading', { name: home }).waitFor()
    await desktop.getByRole('link', { name: city }).waitFor()
    await desktop.getByRole('link', { name: area }).waitFor()

    const privatePlace = '听歌的角落' + suffix
    await mobile.goto('/search')
    await mobile.getByRole('link', { name: '私人地点簿' }).click()
    await click(mobile, '添加私人地点')
    const personal = dialog(mobile, '添加私人地点')
    await personal.getByPlaceholder('输入名称').fill(privatePlace)
    await click(personal, '保存私人地点')
    await mobile.getByRole('heading', { name: privatePlace }).waitFor()
    const privatePath = new URL(mobile.url()).pathname
    assert.equal((await desktop.request.get('/api/v1' + privatePath)).status(), 404)
    await mobile.getByRole('link', { name: '私人地点簿' }).click()
    await mobile.getByRole('link', { name: privatePlace }).waitFor()
    assert.deepEqual(errors, [])
  },
)

test('发现按帖子展示和排序，支持地图预览、整卡跳转、互动及拖动后就近搜索', options, async (t) => {
  const { browser, site } = await start(t)
  const suffix = randomUUID().slice(0, 8)
  const errors = []
  const mobile = await register(browser, site.origin, 'read_' + suffix, { width: 375, height: 812 }, errors)
  const author = await browser.newContext({ baseURL: site.origin })
  async function create(path, data) {
    const response = await author.request.post('/api/v1/' + path, { data })
    assert.ok(response.ok(), path + ' ' + (await response.text()))
    return response.json()
  }
  const writer = await create('auth/register', {
    handle: 'write_' + suffix,
    display_name: '时雨',
    password: randomUUID(),
  })
  const city = await create('places', { kind: 'city', name: '星河市' + suffix })
  const point = (name, lon, parent_id) =>
    create('places', { kind: 'place', name, parent_id, lat: 31.72, lon })
  const garden = await point('猫咪公园' + suffix, 116.12, city.id)
  const shop = await point('旧书咖啡店' + suffix, 116.126, city.id)
  const outside = await point('隔壁步道' + suffix, 116.128)
  const photo = await readFile(new URL('../server/app/sample_media/cat.jpg', import.meta.url))
  const media = await author.request.post('/api/v1/media', {
    multipart: { file: { name: 'cat.jpg', mimeType: 'image/jpeg', buffer: photo } },
  })
  assert.ok(media.ok())
  const publish = (place, body, extra) =>
    create('records', {
      body,
      visibility: 'public',
      location_id: place.id,
      display_location_id: place.id,
      ...extra,
    })
  const note = await publish(garden, '小猫躺平了', {
    media_ids: [(await media.json()).id],
    occurred_at: new Date(Date.now() - 86_400_000).toISOString(),
  })
  const review = await publish(shop, '二楼有整面书墙', { kind: 'review' })
  const neighbor = await publish(outside, '沿江走走' + suffix)

  const discover = '/home/discover?node_id=' + city.id
  await mobile.emulateMedia({ reducedMotion: 'no-preference' })
  await mobile.goto(discover)
  const cards = mobile.locator('.discover .record-card')
  const cat = mobile.locator('[data-spot="' + note.id + '"]')
  await cat.waitFor()
  assert.equal(await cards.count(), 2)
  const pins = mobile.locator('.trace-pin .pin-face')
  const delays = await pins.evaluateAll((items) =>
    items.map((el) => parseFloat(getComputedStyle(el).animationDelay)),
  )
  assert.equal(delays.length, 2)
  assert.ok(delays[1] > delays[0] && delays[1] - delays[0] < 0.1)
  assert.equal(await cards.first().locator('.summary').textContent(), review.body)
  assert.equal(await cards.first().locator('.post-kind').textContent(), '探店')
  assert.equal(await cat.locator('.post-kind').textContent(), '足迹')
  assert.equal(await cat.locator('.author').getAttribute('href'), '/users/' + writer.id)
  assert.equal(await cards.locator('a[href^="/mates"]').count(), 0)
  assert.equal(await mobile.getByText(/地点列表|查看地点/).count(), 0)
  const image = await cat.locator('.summary img').boundingBox()
  const copy = await cat.locator('.summary p').boundingBox()
  assert.ok(image.width <= 100 && image.x >= copy.x + copy.width)
  assert.ok(await mobile.evaluate(() => document.documentElement.scrollWidth <= innerWidth))

  await mobile.locator('.trace-pin[title*="猫咪公园"]').click()
  const preview = mobile.locator('.pin-preview')
  await preview.getByText(note.body, { exact: false }).waitFor()
  assert.match(await preview.textContent(), /时雨/)
  assert.match(await preview.textContent(), /猫咪公园/)
  await cat.locator('.location').click()
  await mobile.getByRole('heading', { name: garden.name, exact: true }).waitFor()
  await click(mobile, '返回')
  // Hit the card padding, outside the text, image and action buttons.
  await cat.click({ position: { x: 5, y: 36 } })
  await mobile.waitForURL('**/records/' + note.id)
  await mobile.getByText(note.body, { exact: true }).waitFor()
  assert.equal(await mobile.getByRole('button', { name: '返回', exact: true }).count(), 1)
  assert.equal(await mobile.getByText('在这里问').count(), 0)
  await click(mobile, '返回')

  await click(cat, '点赞')
  await click(cat, '收藏')
  await cat.locator('button[aria-label="取消收藏"]:enabled').waitFor()
  await click(cat, '评论')
  await mobile.waitForURL('**/records/' + note.id + '#comments')
  await mobile.getByLabel('评论内容').fill('猫猫今天也在摸鱼')
  await click(mobile, '发送')
  await mobile.getByText('猫猫今天也在摸鱼', { exact: true }).waitFor()
  const stats = await (await author.request.get('/api/v1/records/' + note.id)).json()
  assert.deepEqual([stats.like_count, stats.favorite_count, stats.comment_count], [1, 1, 1])
  await click(mobile, '返回')
  await cat.waitFor()
  assert.equal(await cards.first().locator('.summary').textContent(), note.body)
  assert.equal(await cat.locator('button[aria-pressed="true"]').count(), 2)
  assert.equal(await cat.getByRole('button', { name: '评论' }).textContent(), '1')

  // Drag west so the centre moves east, then search outside the original city filter.
  const map = await mobile.locator('.map-body').boundingBox()
  const y = map.y + map.height * 0.78
  await mobile.mouse.move(map.x + map.width - 30, y)
  await mobile.mouse.down()
  await mobile.mouse.move(map.x + map.width - 105, y, { steps: 12 })
  await mobile.mouse.up()
  const pending = mobile.waitForRequest('**/api/v1/discovery/feed')
  await click(mobile, '搜索此区域')
  const query = (await pending).postDataJSON()
  assert.ok(!query.node_id && !query.bounds && query.radius_m > 0)
  assert.equal(query.sort, 'distance')
  assert.ok(Math.abs(query.center.lat - garden.lat) < 0.005)
  assert.ok(query.center.lon > (garden.lon + shop.lon) / 2)
  await cards.filter({ hasText: neighbor.body }).waitFor()

  // More posts at the same pin make the sheet scrollable and require matching by post ID.
  const older = []
  for (let days = 2; days <= 4; days++) {
    older.push(
      await publish(shop, '借书第' + days + '天', {
        occurred_at: new Date(Date.now() - days * 86_400_000).toISOString(),
      }),
    )
  }
  await mobile.goto(discover + '&sort=latest')
  await cards.nth(4).waitFor()
  async function selected(record) {
    await mobile.locator('.record-card.selected[data-spot="' + record.id + '"]').waitFor()
    await preview.locator('a[href="/records/' + record.id + '"]').waitFor()
  }
  for (const record of [note, older[0], note, review]) {
    await mobile.locator('[data-spot="' + record.id + '"]').evaluate((card) => {
      card.parentElement.scrollTop = card.offsetTop + 5
    })
    await selected(record)
  }

  // The final card cannot reach the top. A map-initiated scroll must keep that card selected.
  await preview.locator('.cluster').click()
  const stack = dialog(mobile, '同一地点 · 4 条动态')
  await stack.waitFor()
  assert.equal(await stack.locator('button[aria-current]').count(), 1)
  await mobile.keyboard.press('Escape')
  await stack.waitFor({ state: 'hidden' })
  await mobile.locator('.pin-face b').first().click()
  await stack.waitFor()
  await mobile.locator('.group-list button').filter({ hasText: older[2].body }).click()
  await mobile.waitForFunction(() => {
    const list = document.querySelector('.spot-list')
    return list.scrollHeight - list.clientHeight - list.scrollTop <= 1
  })
  await selected(older[2])

  // User zoom scopes the hot feed to the visible box. Regular panning still uses the explicit search above.
  await click(mobile, '热门')
  await mobile.locator('.spot-list[aria-busy="false"] .record-card').first().waitFor()
  const zoomRequest = mobile.waitForRequest(
    (r) => r.url().endsWith('/discovery/feed') && !!r.postDataJSON()?.bounds,
  )
  await mobile.locator('button[title="放大"]').click()
  const viewport = (await zoomRequest).postDataJSON()
  assert.equal(viewport.sort, 'hot')
  assert.equal(viewport.node_id, city.id)
  assert.ok(viewport.bounds.west < viewport.bounds.east && viewport.bounds.south < viewport.bounds.north)
  await click(mobile, '返回原范围')
  await cat.waitFor()

  await mobile.context().grantPermissions(['geolocation'])
  await mobile.context().setGeolocation({ latitude: garden.lat, longitude: garden.lon, accuracy: 10 })
  const local = mobile.waitForRequest(
    (r) => r.url().endsWith('/discovery/feed') && r.postDataJSON()?.sort === 'nearby',
  )
  await click(mobile, '附近')
  const params = (await local).postDataJSON()
  assert.equal(params.radius_m, 500)
  assert.equal(params.kind, 'note')
  assert.ok(!params.node_id && !params.bounds)
  assert.deepEqual(params.center, { lat: garden.lat, lon: garden.lon })
  await mobile.locator('.nearby-radius').waitFor()
  await cat.waitFor()
  await mobile.locator('.pin-face.pin-arrive').first().waitFor({ state: 'attached' })
  const far = mobile.locator('[data-spot="' + neighbor.id + '"]')
  assert.equal(await far.count(), 0)
  await click(mobile, '1 公里')
  await far.waitFor()
  assert.equal(await mobile.locator('[data-spot="' + review.id + '"]').count(), 0)
  await far.locator('.summary').click()
  await mobile.waitForURL('**/records/' + neighbor.id)
  await click(mobile, '返回')
  await far.waitFor()
  assert.equal(await mobile.getByRole('button', { name: '1 公里' }).getAttribute('aria-pressed'), 'true')
  await pins.first().waitFor()
  assert.equal(await mobile.locator('.pin-face.pin-arrive').count(), 0)

  // 漫游只使用当前范围内的公开足迹。进入详情再返回时，应保留顺序、当前站和筛选。
  const inRange = await cards.locator('a.summary').evaluateAll((links) => links.map((a) => a.pathname))
  await click(mobile, '随心逛')
  const walk = mobile.locator('.walk .illustration')
  const first = await walk.getAttribute('href')
  await click(mobile, '下一站')
  const second = await walk.getAttribute('href')
  assert.notEqual(first, second)
  assert.ok(inRange.includes(first) && inRange.includes(second))
  await walk.click()
  await mobile.waitForURL('**' + second)
  await click(mobile, '返回')
  assert.equal(await walk.getAttribute('href'), second)
  await click(mobile, '上一站')
  assert.equal(await walk.getAttribute('href'), first)
  await click(mobile, '列表')
  await mobile.locator('.record-card.selected .summary[href="' + first + '"]').waitFor()
  assert.equal(await mobile.getByRole('button', { name: '1 公里' }).getAttribute('aria-pressed'), 'true')
  await click(mobile, '500 米')
  await cat.waitFor()
  await far.waitFor({ state: 'detached' })
  assert.equal(
    await mobile.getByRole('button', { name: '随心逛' }).count(),
    Number((await cards.count()) > 1),
  )
  await mobile.emulateMedia({ reducedMotion: 'reduce' })
  await click(mobile, '最新')
  await mobile.locator('.nearby-radius').waitFor({ state: 'detached' })
  await pins.first().waitFor()
  assert.equal(await mobile.locator('.pin-face.pin-arrive').count(), 0)
  assert.equal(await mobile.locator('.map-body').evaluate((el) => el.getAnimations().length), 0)

  // These five places used to collapse into one bubble on a short phone screen.
  for (const [i, [lat, lon]] of [
    [31.72, 116.116],
    [31.72, 116.124],
    [31.7168, 116.12],
    [31.7232, 116.12],
  ].entries()) {
    const p = await create('places', { kind: 'place', name: '校园街角' + i + suffix, lat, lon })
    await publish(p, '课间散步 ' + i)
  }
  await mobile.setViewportSize({ width: 320, height: 685 })
  await click(mobile, '附近')
  await mobile.locator('.nearby-radius').waitFor()
  await mobile.locator('.spot-list[aria-busy="false"] .record-card').nth(4).waitFor()
  const count = await pins.count()
  assert.ok(count >= 3 && count <= 6, 'nearby pins: ' + count)
  const visible = await pins.evaluateAll((faces) =>
    faces.every((el) => {
      const card = el.getBoundingClientRect()
      const map = el.closest('.map-body').getBoundingClientRect()
      return (
        card.top >= map.top && card.bottom <= map.bottom && card.left >= map.left && card.right <= map.right
      )
    }),
  )
  assert.ok(visible)
  assert.deepEqual(errors, [])
})

test('手机发起街角接力，另一人从地图接拍，结束后各自保留足迹', options, async (t) => {
  const { browser, site } = await start(t)
  const suffix = randomUUID().slice(0, 8)
  const errors = []
  const host = await register(browser, site.origin, 'film_' + suffix, { width: 360, height: 760 }, errors)
  const guest = await register(browser, site.origin, 'lens_' + suffix, { width: 390, height: 844 }, errors)
  const create = async (path, data) => {
    const response = await host.request.post('/api/v1/' + path, { data })
    assert.ok(response.ok(), await response.text())
    return response.json()
  }
  const place = await create('places', { kind: 'place', name: '树下长凳' + suffix, lat: 30.51, lon: 114.35 })
  const cat = await readFile(new URL('../server/app/sample_media/cat.jpg', import.meta.url))
  const first = await host.request.post('/api/v1/media', {
    multipart: { file: { name: 'cat.jpg', mimeType: 'image/jpeg', buffer: cat } },
  })
  assert.ok(first.ok())
  const source = await create('records', {
    visibility: 'public',
    location_id: place.id,
    display_location_id: place.id,
    body: '楼下的新邻居',
    media_ids: [(await first.json()).id],
  })
  await host.goto('/records/' + source.id)
  await click(host, '发起街角接力')
  const starter = dialog(host, '发起街角接力')
  await click(starter, '小动物')
  await click(starter, '公开发起接力')
  await host.locator('.counter').filter({ hasText: '1 / 1' }).waitFor()
  const album = new URL(host.url()).pathname
  await guest.goto('/home/discover?node_id=' + place.id)
  await guest.locator('.relay-tag').click()
  await click(guest, '我也拍一张')
  const form = dialog(guest, '接着拍一张')
  await form
    .locator('input[type=file]')
    .first()
    .setInputFiles({
      name: 'cat2.webp',
      mimeType: 'image/webp',
      buffer: await readFile(new URL('../server/app/sample_media/photo-007.webp', import.meta.url)),
    })
  await form.getByAltText('已选照片').waitFor()
  await form.locator('textarea').fill('今天它举手了')
  await form.getByLabel('接拍展示时长').selectOption('2h')
  await click(form, '公开发布并接力')
  await guest.locator('.counter').filter({ hasText: '2 / 2' }).waitFor()
  await guest.locator('.words').filter({ hasText: '今天它举手了' }).waitFor()
  const record = await guest.getByText('看足迹', { exact: true }).getAttribute('href')
  await click(guest, '上一张接拍')
  await click(guest, '播放接力')
  await guest.locator('.counter').filter({ hasText: '2 / 2' }).waitFor()
  await click(guest, '查看接力原图')
  await guest.locator('dialog.viewer[open] .slide img').evaluate((img) => img.decode())
  await click(guest.locator('dialog.viewer'), '关闭')
  assert.ok(await guest.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await host.goto('/inbox?kind=relay')
  await host.locator('.event-link').filter({ hasText: '街角接力' }).click()
  await host.locator('.counter').filter({ hasText: '2 / 2' }).waitFor()
  await click(host, '管理接力')
  await click(host, '结束这场接力')
  await click(dialog(host, '请确认'), '确定')
  await host.waitForURL('**/records/' + source.id)
  await click(guest, '管理接力')
  await guest.evaluate(() => window.dispatchEvent(new Event('focus')))
  await guest.getByText('回到发现', { exact: true }).waitFor()
  assert.equal(await guest.locator('.foreground').count(), 0)
  assert.equal((await guest.request.get('/api/v1' + album)).status(), 404)
  const own = await (await guest.request.get('/api/v1' + record)).json()
  assert.equal(own.body, '今天它举手了')
  assert.equal(own.share_duration, '2h')
  assert.equal(own.relay, undefined)
  assert.deepEqual(errors, [])
})

test('地点和附近共用路过提醒，另一位路人确认、更新和撤回后可重新核实', options, async (t) => {
  const { browser, site } = await start(t)
  const suffix = randomUUID().slice(0, 7)
  const errors = []
  const first = await register(browser, site.origin, 'near_' + suffix, { width: 360, height: 760 }, errors)
  const second = await register(browser, site.origin, 'here_' + suffix, { width: 390, height: 840 }, errors)
  const response = await first.request.post('/api/v1/places', {
    data: { kind: 'place', name: '草坪书亭' + suffix, lat: 29.82, lon: 113.04 },
  })
  assert.ok(response.ok(), await response.text())
  const place = await response.json()
  await first.goto('/places/' + place.id)
  await click(first, '路过提醒')
  const report = dialog(first, '路过提醒')
  await report.getByText('这里暂时没有提醒').waitFor()
  await click(report, '留提醒')
  const form = dialog(first, '留一条提醒')
  await click(form, '还有空座')
  await click(form, '发布提醒')
  await report.getByText('1 人看到').waitFor()
  await second.context().grantPermissions(['geolocation'])
  await second.context().setGeolocation({ latitude: place.lat, longitude: place.lon, accuracy: 8 })
  await second.goto('/home/discover?sort=nearby')
  await second.locator('.signals-toggle b').waitFor()
  await click(second, '路过提醒')
  const nearby = dialog(second, '路过提醒')
  await nearby.locator('.trace-pin').first().waitFor()
  const localCard = nearby.locator('article').filter({ hasText: place.name })
  await click(localCard, '我也看到了')
  await localCard.getByText('2 人看到').waitFor()
  await click(localCard, '情况变了')
  await click(localCard, '改为「暂时满座」')
  await localCard.getByText('暂时满座', { exact: true }).waitFor()
  await click(report, '刷新提醒')
  await report.getByText('暂时满座', { exact: true }).waitFor()
  await click(localCard, '撤回我的')
  await localCard.getByText('还有空座', { exact: true }).waitFor()
  await click(nearby, '留提醒')
  const other = dialog(second, '留一条提醒')
  await click(other, '搜索地点')
  const areaPicker = dialog(second, '选择地点')
  await areaPicker.getByPlaceholder('搜索地点名称').fill(place.name)
  await areaPicker.locator('.result').filter({ hasText: place.name }).click()
  await click(other, '有空插座')
  await click(other, '发布提醒')
  await click(nearby, '插座')
  await localCard.locator('.where').click()
  await second.waitForURL('**/places/' + place.id)
  await click(second, '路过提醒')
  await nearby.getByText('有空插座', { exact: true }).waitFor()
  assert.equal(await nearby.locator('article').count(), 2)
  assert.ok(await nearby.evaluate((el) => el.scrollWidth <= el.clientWidth))
  assert.deepEqual(errors, [])
})
