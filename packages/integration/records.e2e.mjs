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
  const second = fileURLToPath(new URL('../server/app/sample_media/photo-201.webp', import.meta.url))
  await page.locator('input[type=file]').first().setInputFiles([photo, second])
  await page.getByAltText('已选照片').nth(1).waitFor()
  await page.getByRole('checkbox', { name: '补充探店或体验信息' }).check()
  await page.getByLabel('人均（元）').fill('0')
  await click(page, '指定好友')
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
  const photos = viewer.page.getByAltText('查看足迹照片')
  await photos.first().click()
  const viewerDialog = viewer.page.getByRole('dialog', { name: '照片', exact: true })
  const fullImage = viewerDialog.getByAltText('足迹原图')
  const mediaUrl = await fullImage.getAttribute('src')
  assert.equal((await viewer.context.request.get(mediaUrl)).status(), 200)
  await click(viewer.page, '下一张照片')
  await fullImage.evaluate((img) => img.decode())
  assert.notEqual(await fullImage.getAttribute('src'), mediaUrl)
  await click(viewer.page, '放大照片')
  await viewerDialog.getByRole('button', { name: '还原照片' }).waitFor()
  await viewer.page.keyboard.press('ArrowLeft')
  await viewerDialog.getByRole('button', { name: '放大照片' }).waitFor()
  assert.equal(await fullImage.getAttribute('src'), mediaUrl)
  await viewer.page.keyboard.press('Escape')
  await viewerDialog.waitFor({ state: 'detached' })
  await click(viewer.page, '喜欢')
  await viewer.page.getByText('已回应 · 喜欢').waitFor()
  await page.reload()
  await page.getByText('· 喜欢').waitFor()
  await page.getByRole('link', { name: '查看这一天' }).click()
  await page.getByText('记录点连线').waitFor()
  await page.getByText('拍到了银河').click()
  await photos.last().click()
  await viewerDialog.waitFor()
  await click(page, '收回')
  await click(page, '确定')
  await page.getByText(/· 仅自己/).waitFor()
  await viewer.page.evaluate(() => window.dispatchEvent(new Event('focus')))
  await viewerDialog.waitFor({ state: 'detached' })
  await viewer.page.getByText(/这条记录暂时无法查看/).waitFor()
  assert.equal((await viewer.context.request.get(mediaUrl)).status(), 404)
  assert.equal((await viewer.context.request.get(mediaUrl + '?variant=thumb')).status(), 404)
  assert.deepEqual([...viewer.errors, ...author.errors], [])
})

test('随手记设置跨页面保留，单张照片私密发布，展开和编辑能用完整选项', opts, async (t) => {
  const browser = await prepare(t)
  const { page, context, errors } = await user(browser, '随手拍', 350)
  await page.goto('/me/journey')
  await page.getByRole('link', { name: '随手记' }).click()
  await page.waitForURL('**/me/journey?mode=quick')
  await click(page, '一张照片')
  await click(page, '保存设置')
  await page.getByText('随手记设置已保存').waitFor()
  await page.reload()
  await page.getByRole('button', { name: '一张照片', pressed: true }).waitFor()
  await click(page, '去记足迹')
  await page.waitForURL('**/record')
  await page.getByText('仅自己可见').waitFor()
  assert.equal(await page.locator('form textarea,form input:not([type=file]),.audience').count(), 0)
  assert.equal(await page.locator('input[type=file][multiple]').count(), 0)
  const photo = fileURLToPath(new URL('../server/app/sample_media/river.jpg', import.meta.url))
  await page.locator('input[type=file]').first().setInputFiles(photo)
  await page.getByAltText('已选照片').waitFor()
  assert.equal(await page.locator('input[type=file]').count(), 0)
  await click(page, '仅自己保存')
  await page.waitForURL('**/records/*')
  const { items } = await json(context, '/records?scope=mine', undefined, 'GET')
  assert.equal(items.length, 1)
  assert.equal(items[0].visibility, 'private')
  assert.equal(items[0].media_ids.length, 1)
  assert.equal(items[0].place, null)
  await page.getByRole('link', { name: '编辑与分享' }).click()
  await page.getByLabel('足迹内容').waitFor()
  await page.getByAltText('已选照片').waitFor()
  await page.goto('/record')
  await click(page, '展开全部选项')
  await page.getByLabel('足迹内容').fill('临时展开后保存')
  await click(page, '保存草稿')
  await page.getByText('临时展开后保存').click()
  await page.getByLabel('足迹内容').waitFor()
  assert.equal(await page.getByLabel('足迹内容').inputValue(), '临时展开后保存')
  const city = await json(context, '/places', { kind: 'city', name: '春城' + randomUUID().slice(0, 5) })
  await page.goto('/record?node_id=' + city.id)
  await page.getByText(city.name, { exact: true }).waitFor()
  assert.equal(await page.getByLabel('足迹内容').count(), 0)
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  assert.deepEqual(errors, [])
})

test('随手记自定义默认值，隐藏分享选项回到私密，公开时仍需预览', opts, async (t) => {
  const browser = await prepare(t)
  const { page, context, errors } = await user(browser, '探店者', 375)
  await page.goto('/record')
  await page.getByRole('link', { name: '记录方式' }).click()
  await click(page, '探店体验')
  await page.getByLabel('默认可见范围').selectOption('public')
  await click(page, '谁可以看')
  await page.getByText('仅自己可见').waitFor()
  await click(page, '谁可以看')
  assert.equal(await page.getByLabel('默认可见范围').inputValue(), 'private')
  await page.getByLabel('默认可见范围').selectOption('public')
  await page.getByLabel('默认分享时长').selectOption('2h')
  await page.getByLabel('分享时的位置').selectOption('false')
  await page.getByLabel('照片数量').selectOption('3')
  const topics = page.getByPlaceholder('输入或搜索主题，回车添加')
  await topics.fill('春日散步')
  await topics.press('Enter')
  await click(page, '保存并去记足迹')
  await page.waitForURL('**/record')
  await page.getByRole('button', { name: '所有人', pressed: true }).waitFor()
  assert.equal(await page.getByLabel('分享时长').inputValue(), '2h')
  assert.ok(await page.getByRole('checkbox', { name: '补充探店或体验信息' }).isChecked())
  await page.getByText('春日散步').waitFor()
  const city = await json(context, '/places', { kind: 'city', name: '林城' + randomUUID().slice(0, 5) })
  await page.goto('/record?node_id=' + city.id)
  await page.getByLabel('足迹内容').fill('美好的小城')
  assert.equal(await page.getByLabel('对外展示位置').inputValue(), '')
  await click(page, '预览并公开')
  await page.getByRole('button', { name: '公开发布' }).waitFor()
  assert.deepEqual((await json(context, '/records?scope=mine', undefined, 'GET')).items, [])
  await click(page, '公开发布')
  await page.waitForURL('**/records/*')
  const { items } = await json(context, '/records?scope=mine', undefined, 'GET')
  assert.equal(items[0].display_location_id, null)
  assert.equal(items[0].share_duration, '2h')
  assert.equal(items[0].visibility, 'public')
  assert.equal(items[0].topics[0].name, '春日散步')
  assert.deepEqual(errors, [])
})

test('随手记隐藏分享范围后展开默认隐藏地点，切换范围仅发送给本次选择的好友', opts, async (t) => {
  const browser = await prepare(t)
  const { page, context, errors } = await user(browser, '记录者', 375)
  const first = await user(browser, '同学甲', 375)
  const second = await user(browser, '同学乙', 375)
  for (const person of [first, second]) {
    const req = await json(context, '/friend-requests', { target_user_id: person.me.id })
    await json(person.context, '/friend-requests/' + req.id + '/status', { status: 'accepted' }, 'PUT')
  }
  const city = await json(context, '/places', { kind: 'city', name: '湖城' + randomUUID().slice(0, 6) })
  const topic = '河畔随拍' + randomUUID().slice(0, 6)
  await json(context, '/records', { visibility: 'public', body: '建立已有主题', topics: [topic] })
  await page.goto('/me/journey?mode=quick')
  await click(page, '谁可以看')
  await click(page, '保存设置')
  await page.getByText('随手记设置已保存').waitFor()
  const me = await json(context, '/me', undefined, 'GET')
  assert.equal(me.settings.quick_record.show_location, false)
  await page.goto('/record?node_id=' + city.id)
  await page.getByLabel('足迹内容').fill('只分享给同学乙')
  await click(page, '添加主题')
  await page.getByPlaceholder('输入或搜索主题，回车添加').fill(topic)
  await click(page, topic)
  await click(page, '展开全部选项')
  const select = (name) => page.locator('button.person').filter({ hasText: name }).click()
  await select('同学甲')
  assert.equal(await page.getByLabel('对外展示位置').inputValue(), '')
  await click(page, '仅自己')
  await select('同学乙')
  await page.getByText('仅分享给 同学乙', { exact: true }).waitFor()
  await click(page, '所有人')
  await click(page, '指定好友')
  await page.getByText('请选择接收人').waitFor()
  await select('同学乙')
  await click(page, '分享给同学乙')
  await page.waitForURL('**/records/*')
  const path = new URL(page.url()).pathname
  const item = await json(context, path, undefined, 'GET')
  assert.deepEqual(item.recipient_ids, [second.me.id])
  assert.deepEqual(item.topics, [{ name: topic }])
  assert.equal((await first.context.request.get(api + path)).status(), 404)
  assert.equal((await json(second.context, path, undefined, 'GET')).place, null)
  assert.deepEqual(errors, [])
})

test('随手记恢复旧草稿时隐藏已合并的地点并兼容字符串主题', opts, async (t) => {
  const browser = await prepare(t)
  const { page, context, errors } = await user(browser, '补记者', 360)
  const city = await json(context, '/places', { kind: 'city', name: '新城' + randomUUID().slice(0, 6) })
  const sourceId = randomUUID()
  const draft = await json(context, '/record-drafts', {
    payload: {
      visibility: 'public',
      location_id: sourceId,
      display_location_id: sourceId,
      topics: ['旧时光'],
    },
  })
  // A merged identifier now resolves to the canonical place without changing the stored draft.
  await page.route('**/api/v1/places/' + sourceId, (route) => route.fulfill({ json: city }))
  await page.goto('/record?draft=' + draft.id)
  const display = page.getByLabel('对外展示位置')
  assert.equal(await display.locator('option:checked').innerText(), '隐藏位置')
  await page.getByText('旧时光').waitFor()
  await click(page, '预览并公开')
  await page.getByText('仅记录地点时，请选择要分享的位置').waitFor()
  await page.getByLabel('足迹内容').fill('整理旧照片')
  await click(page, '预览并公开')
  await page
    .getByRole('dialog')
    .getByText(/隐藏位置/)
    .waitFor()
  await click(page, '公开发布')
  await page.waitForURL('**/records/*')
  const item = await json(context, new URL(page.url()).pathname, undefined, 'GET')
  assert.equal(item.location_id, city.id)
  assert.equal(item.display_location_id, null)
  assert.equal(item.topics[0].name, '旧时光')
  assert.deepEqual(errors, [])
})

test('随手记仅新记录首次添加地点使用展示预设，重选保留城市或隐藏选择', opts, async (t) => {
  const browser = await prepare(t)
  const { page, context, errors } = await user(browser, '选地点', 360)
  const city = await json(context, '/places', { kind: 'city', name: '小城' + randomUUID().slice(0, 6) })
  const place = await json(context, '/places', {
    kind: 'place',
    name: '小花园' + randomUUID().slice(0, 6),
    parent_id: city.id,
    lat: 30.54,
    lon: 114.31,
  })
  const pick = async () => {
    await page.locator('.compose .pick-button').click()
    await page.getByPlaceholder('搜索城市、区域或地点').fill(place.name)
    await page.locator('button.result').filter({ hasText: place.name }).click()
  }
  const display = page.getByLabel('对外展示位置')
  await page.goto('/record?node_id=' + place.id)
  await click(page, '所有人')
  assert.equal(await display.inputValue(), place.id)
  for (const scope of [city.id, '']) {
    await display.selectOption(scope)
    await pick()
    assert.equal(await display.inputValue(), scope)
  }
  await click(page, '清除地点')
  await pick()
  assert.equal(await display.inputValue(), '')
  const payload = { body: '已有足迹', visibility: 'public' }
  const record = await json(context, '/records', payload)
  const draft = await json(context, '/record-drafts', { payload })
  for (const query of ['edit=' + record.id, 'draft=' + draft.id]) {
    await page.goto('/record?' + query)
    await pick()
    assert.equal(await display.inputValue(), '')
  }
  assert.deepEqual(errors, [])
})

test('提醒按星期恢复，导入缺少定位的照片时仅保存勾选项', opts, async (t) => {
  const browser = await prepare(t)
  const { page, context, errors } = await user(browser, '整理生活', 360)
  await page.clock.install({ time: new Date('2024-01-02T01:00:00Z') })
  await page.goto('/me/journey?mode=remind')
  await page.getByLabel('提醒时间').fill('09:01')
  await page.getByLabel('周日').uncheck()
  await click(page, '保存提醒')
  await page.reload()
  await page.getByText('周一、二、三、四、五、六').waitFor()
  await page.clock.runFor(62_000)
  await page.getByRole('link', { name: '整理照片' }).click()
  const photo = fileURLToPath(new URL('../server/app/sample_media/river.jpg', import.meta.url))
  await page.locator('.chooser input').setInputFiles([photo, photo])
  await page.getByText('2 张照片 · 2 组').waitFor()
  await page.locator('.photos input[type=checkbox]').last().uncheck()
  await page.getByRole('button', { name: '补充地点' }).first().click()
  await page.getByLabel('记录时间').fill('2024-01-02T08:25')
  await click(page, '私密保存 1 组')
  await click(page, '确定')
  await page.getByText('2024-01-02 · 已保留').waitFor()
  const { items } = await json(context, '/records?scope=mine', undefined, 'GET')
  assert.equal(items.length, 1)
  assert.equal(items[0].media_ids.length, 1)
  assert.equal(items[0].visibility, 'private')
  assert.equal(items[0].place, null)
  assert.deepEqual(errors, [])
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

test('老地方从单次足迹照着拍，只保存新照片，可跨年对照并导出', opts, async (t) => {
  const browser = await prepare(t)
  const { page, context, errors } = await user(browser, '巷口的树', 358)
  await page.route('https://tile.openstreetmap.org/**', (route) => route.abort())
  const place = await json(context, '/places', {
    kind: 'place',
    name: '拱桥' + randomUUID().slice(0, 6),
    lat: 30.52,
    lon: 114.35,
  })
  const photo = fileURLToPath(new URL('../server/app/sample_media/river.jpg', import.meta.url))
  await page.goto('/record?node_id=' + place.id + '&date=2024-02-29')
  await page.locator('input[type=file]').first().setInputFiles(photo)
  await page.getByAltText('已选照片').waitFor()
  await click(page, '仅自己保存')
  await page.waitForURL('**/records/*')
  const original = await page.getByAltText('查看足迹照片').getAttribute('src')
  const invite = page.getByRole('region', { name: '老地方' })
  await invite.getByRole('button').click()
  const compare = page.getByRole('dialog', { name: '老地方', exact: true })
  assert.equal(await compare.getByRole('slider').count(), 0)
  await compare.getByRole('link', { name: '照着拍' }).click()
  await page.waitForURL('**/record?**')
  await page.getByRole('button', { name: '查看参考照' }).waitFor()
  assert.equal(await page.getByAltText('已选照片').count(), 0)

  // A solid green live frame makes any baked-in reference pixels detectable.
  await page.evaluate(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      const camera = document.createElement('canvas')
      camera.width = 640
      camera.height = 360
      const ctx = camera.getContext('2d')
      const stream = camera.captureStream(20)
      window.cameraTrack = stream.getVideoTracks()[0]
      const refresh = () => {
        ctx.fillStyle = '#11cc11'
        ctx.fillRect(0, 0, camera.width, camera.height)
        if (window.cameraTrack.readyState === 'live') requestAnimationFrame(refresh)
      }
      refresh()
      return stream
    }
  })
  await click(page, '照着拍')
  const camera = page.getByRole('dialog', { name: '照着拍' })
  await camera.getByRole('slider').press('End')
  await click(camera, '拍下这一张')
  const shot = camera.getByAltText('刚拍的照片')
  await shot.evaluate((img) => img.decode())
  assert.equal(await page.evaluate(() => window.cameraTrack.readyState), 'ended')
  assert.equal(await camera.getByRole('slider').inputValue(), '0')
  await click(camera, '使用新照片')
  await page.getByAltText('已选照片').waitFor()
  await click(page, '仅自己保存')
  await page.waitForURL('**/records/*')
  const saved = page.getByAltText('查看足迹照片')
  await saved.evaluate((img) => img.decode())
  assert.equal(await saved.count(), 1)
  assert.notEqual(await saved.getAttribute('src'), original)
  const pixel = await saved.evaluate((img) => {
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d')
    ctx.drawImage(img, 0, 0, 1, 1)
    return [...ctx.getImageData(0, 0, 1, 1).data]
  })
  assert.ok(pixel[1] > 195 && pixel[0] < 25 && pixel[2] < 25)
  await page.goto('/me/life')
  await invite.getByRole('button', { name: new RegExp(place.name) }).click()
  const slider = compare.getByRole('slider')
  await slider.press('ArrowRight')
  assert.equal(await slider.inputValue(), '51')
  await compare.getByText('2024.02.29', { exact: true }).waitFor()
  await click(compare, '生成对照卡')
  const poster = page.getByRole('dialog', { name: '老地方对照卡' })
  const save = poster.getByRole('link', { name: '保存对照卡' })
  const first = await save.getAttribute('href')
  assert.equal(await poster.getByLabel('显示地点名称').isChecked(), false)
  await poster.getByLabel('对照卡题字').fill('桥边的树又长高了')
  await poster.getByLabel('显示地点名称').check()
  const image = poster.getByAltText('对照卡预览')
  const updated = await save.getAttribute('href')
  assert.notEqual(updated, first)
  assert.equal(updated, await image.getAttribute('src'))
  await image.evaluate((img) => img.decode())
  assert.deepEqual(errors, [])
})

test('手机我的页按时间画出今日足迹，可查看高频路线并按日期展开全部路线', opts, async (t) => {
  const browser = await prepare(t)
  const { page, context, me, errors } = await user(browser, '沿河散步', 375)
  await page.route('https://tile.openstreetmap.org/**', (route) => route.abort())
  await page.clock.setFixedTime(new Date('2025-03-16T22:00:00+08:00'))
  const city = (name) => json(context, '/places', { kind: 'city', name: name + randomUUID().slice(0, 6) })
  const home = await city('临水市')
  const away = await city('碧湖市')
  const stop = (name, lon, parent = home) =>
    json(context, '/places', { kind: 'place', name, parent_id: parent.id, lat: 30.57, lon })
  const west = await stop('西岸花园', 114.26)
  const cafe = await stop('花房咖啡', 114.27)
  const east = await stop('东岸书店', 114.28)
  const pier = await stop('邻城码头', 114.29, away)

  // Save each day backwards so publication order cannot stand in for travel direction.
  async function journey(day, places) {
    const records = []
    for (let index = places.length - 1; index >= 0; index--) {
      const place = places[index]
      records[index] = await json(context, '/records', {
        location_id: place.id,
        body: place.name + '随拍',
        occurred_at: day + 'T' + (10 + index) + ':00:00+08:00',
      })
    }
    return records
  }
  // Two check-ins at the same pier on one day add neither a trip nor a second visit day.
  const [, coffee] = await journey('2025-03-16', [west, cafe, east, pier, pier])
  await journey('2025-03-15', [west, cafe, east])
  await journey('2025-03-11', [west, cafe])
  await journey('2025-03-03', [cafe, west])

  const map = page.locator('.footprint-map')
  const choose = (name) => map.getByText(name, { exact: true }).click()
  async function routes(count) {
    await page.waitForFunction((n) => {
      const root = document.querySelector('.footprint-map')
      return (
        root?.querySelectorAll('.route-line').length === n &&
        root.querySelectorAll('.route-direction').length === n
      )
    }, count)
    return map.locator('.route-line').evaluateAll((paths) =>
      paths.map((path) => {
        const style = getComputedStyle(path)
        const length = path.getTotalLength()
        const from = path.getPointAtLength(0)
        const to = path.getPointAtLength(length)
        return {
          eastbound: from.x < to.x,
          curved: length > Math.hypot(to.x - from.x, to.y - from.y) + 0.01,
          path: path.getAttribute('d'),
          color: style.stroke,
          width: parseFloat(style.strokeWidth),
          solid: style.strokeDasharray === 'none',
        }
      }),
    )
  }

  await page.goto('/me')
  await map.getByText('今日足迹', { exact: true }).waitFor()
  const today = await routes(2)
  assert.ok(today.every((line) => line.eastbound && line.curved))
  const profile = await page.locator('main a[href="/users/' + me.id + '"]').boundingBox()
  const bounds = await map.boundingBox()
  const drafts = await page.getByRole('link', { name: '草稿箱' }).boundingBox()
  assert.ok(profile.y + profile.height <= bounds.y && bounds.y + bounds.height <= drafts.y)
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await map.locator('.route-stop[title*="花房咖啡"]').click()
  await map.locator('a[href="/records/' + coffee.id + '"]').waitFor()

  await choose('高频路线')
  const month = await routes(3)
  assert.equal(month.filter((line) => !line.eastbound).length, 1)
  assert.equal(new Set(month.map((line) => line.color)).size, 3)
  await choose('近 7 天')
  const week = await routes(2)
  assert.ok(week.every((line) => line.eastbound))
  assert.equal(await map.locator('.route-stop[title*="邻城码头"]').count(), 0)

  await choose('全部路线')
  const all = await routes(5)
  assert.ok(all.every((line) => line.eastbound && line.curved && line.solid && line.width < today[0].width))
  assert.equal(new Set(all.map((line) => line.path)).size, 5)
  await choose('自定义')
  await page.getByLabel('开始日期').fill('2025-03-03')
  await page.getByLabel('结束日期').fill('2025-03-03')
  await click(page, '应用')
  assert.equal((await routes(1))[0].eastbound, false)
  await map.getByRole('link', { name: '足迹列表' }).click()
  await page.waitForURL((url) => url.pathname === '/me/records')
  assert.deepEqual(errors, [])
})

test('足迹日历按天回放，能找回未标地点的记录并补记空白日期', opts, async (t) => {
  const browser = await prepare(t)
  const { page, context, errors } = await user(browser, '翻日记的人', 320)
  await page.clock.setFixedTime(new Date('2024-03-03T13:35:00+08:00'))
  await page.route('https://tile.openstreetmap.org/**', (route) => route.abort())
  const place = await json(context, '/places', {
    kind: 'place',
    name: '晚自习' + randomUUID().slice(0, 6),
    lat: 30.52,
    lon: 114.35,
  })
  await json(context, '/records', {
    body: '晚自习结束了',
    timezone: 'Asia/Shanghai',
    occurred_at: '2024-02-29T13:30:00Z',
  })
  const morning = await json(context, '/records', {
    location_id: place.id,
    body: '今天有早八',
    timezone: 'Asia/Shanghai',
    occurred_at: '2024-02-28T23:45:00Z',
  })
  await page.goto('/me')
  await click(page, '足迹日历')
  const calendar = page.getByRole('dialog', { name: '足迹日历' })
  await click(calendar, '上个月')
  await click(calendar, '2024-02-29，2 条足迹')
  await page.waitForURL('**/me?date=2024-02-29')
  await page.getByRole('link', { name: '回看这天' }).click()
  const diary = page.locator('.day-replay')
  await click(diary, '暂停回看')
  await diary.locator('.replay-map .route-stop').waitFor()
  assert.equal(await diary.locator('.original').getAttribute('href'), '/records/' + morning.id)
  await click(diary, '下一条足迹')
  await diary.getByText('晚自习结束了').waitFor()
  assert.equal(await diary.locator('.replay-map').count(), 0)
  await click(diary, '生成足迹票根')
  const ticket = page.getByRole('dialog', { name: '足迹票根' })
  await ticket.getByLabel('票根标题').fill('闰日')
  await click(ticket, '夜航')
  const file = ticket.getByRole('link', { name: '保存票根' })
  assert.equal(await file.getAttribute('download'), 'Trace-2024-02-29-足迹票根.png')
  const image = ticket.getByAltText('足迹票根预览')
  assert.equal(await file.getAttribute('href'), await image.getAttribute('src'))
  assert.deepEqual(
    await image.evaluate(async (img) => {
      await img.decode()
      return [img.naturalWidth, img.naturalHeight]
    }),
    [1080, 1440],
  )
  await click(ticket, '关闭')
  await diary.locator('.original').click()
  await page.waitForURL('**/records/*')
  await click(page, '返回')
  await diary.getByText('晚自习结束了').waitFor()
  await click(diary, '返回')
  await click(page, '2024-02-28，0 条足迹')
  await page.getByRole('link', { name: '补记这天' }).click()
  assert.equal(await page.getByLabel('记录时间').inputValue(), '2024-02-28T12:00')
  await page.getByLabel('足迹内容').fill('补上昨天的日记')
  await click(page, '仅自己保存')
  await page.waitForURL('**/records/*')
  await click(page, '返回')
  await page.getByRole('button', { name: '2024-02-28，1 条足迹' }).waitFor()
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  assert.deepEqual(errors, [])
})

test('好友头像直达分享地图，收回足迹和解除好友后更新主页可见范围', opts, async (t) => {
  const browser = await prepare(t)
  const author = await user(browser, '小桥', 1280)
  const viewer = await user(browser, '阿舟', 375)
  const { page } = viewer
  await page.route('https://tile.openstreetmap.org/**', (route) => route.abort())
  await page.clock.setFixedTime(new Date('2025-03-16T22:00:00+08:00'))
  const request = await json(author.context, '/friend-requests', { target_user_id: viewer.me.id })
  await json(viewer.context, '/friend-requests/' + request.id + '/status', { status: 'accepted' }, 'PUT')
  const city = await json(author.context, '/places', {
    kind: 'city',
    name: '溪城' + randomUUID().slice(0, 6),
  })
  const stop = (name, lon) =>
    json(author.context, '/places', { kind: 'place', name, parent_id: city.id, lat: 30.57, lon })
  const bakery = await stop('桥头面包房', 114.26)
  const park = await stop('河岸公园', 114.27)
  const home = await stop('楼下小花园', 114.28)
  const shared = { visibility: 'selected', recipient_ids: [viewer.me.id] }
  const record = (place, time, body, audience) =>
    json(author.context, '/records', {
      location_id: place.id,
      display_location_id: place.id,
      occurred_at: '2025-03-' + time + ':00+08:00',
      body,
      ...audience,
    })
  await record(bakery, '15T08:00', '出炉第一批', shared)
  await record(park, '15T09:00', '看到了白鹭', shared)
  const breakfast = await record(bakery, '16T08:00', '今天也有可颂', shared)
  const walk = await record(park, '16T09:00', '小鸭子排队', shared)
  await record(home, '16T10:00', '只分享城市', { ...shared, display_location_id: city.id })
  await record(home, '16T11:00', '私人日记', { visibility: 'private' })
  const post = await record(home, '16T12:00', '花开了', { visibility: 'public' })

  await page.goto('/home/friends')
  await page.locator('#r-' + walk.id).waitFor()
  await click(page, '好友地图')
  const sharedMap = page.getByRole('region', { name: '好友分享地图' })
  await sharedMap.getByRole('link', { name: park.name }).waitFor()
  assert.equal(await page.locator('.timeline-item').count(), 1)
  assert.equal(await sharedMap.getByText(home.name).count(), 0)
  const selected = page.locator('#r-' + walk.id)
  await click(selected, '回应')
  const response = page.getByRole('dialog', { name: '回应好友' })
  await click(response, '送朵花')
  await click(selected, '送朵花')
  await click(response, '已回应 · 送朵花')
  await selected.getByRole('button', { name: '回应', exact: true }).waitFor()
  await selected.locator('.day-link').click()
  await page.waitForURL('**/day/' + author.me.id + '?date=2025-03-16')
  await page.locator('.route-stop').first().waitFor()
  assert.equal(await page.locator('.route-stop').count(), 2)
  await page.goBack()
  await sharedMap.waitFor()
  await click(page, '好友地图')
  await page.locator('#r-' + walk.id + ' .author .user-pic').click()
  await page.waitForURL('**/users/' + author.me.id)
  const map = page.locator('.footprint-map')
  await map.locator('a[href="/records/' + walk.id + '"]').waitFor()
  assert.ok((await map.boundingBox()).y < page.viewportSize().height)
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  assert.equal(await map.locator('.route-stop').count(), 2)
  assert.equal(await map.locator('.route-line').count(), 1)
  await map.locator('a.together').click()
  const replay = page.locator('.paired')
  await replay.locator('.hiker.eating').waitFor()
  assert.equal(await replay.locator('.route-stop').count(), 1)
  assert.equal(await replay.locator('.route-line').count(), 0)
  await click(page, '播放回看')
  await replay.locator('.hiker.walking').waitFor()
  await click(page, '暂停回看')
  await replay.locator('.route-line.extending').waitFor({ state: 'attached' })
  assert.equal(await replay.getByText('小鸭子排队').count(), 0)
  await click(page, '播放回看')
  await replay.getByText('小鸭子排队').waitFor()
  await replay.getByText('只分享城市').waitFor()
  assert.equal(await replay.locator('.route-stop').count(), 2)
  assert.equal(await replay.locator('.hiker').count(), 0)
  await replay.locator('[title="从头回看"]').click()
  await replay.locator('.hiker.eating').waitFor()
  await click(page, '暂停回看')
  assert.equal(await replay.locator('.route-stop').count(), 1)

  // My unshared stops can bookend the friend's three incoming shares.
  for (const [when, body, place] of [
    ['06:20', '出发', home],
    ['21:40', '回到楼下', park],
  ]) {
    await json(viewer.context, '/records', {
      occurred_at: '2025-03-16T' + when + ':00+08:00',
      visibility: 'private',
      body,
      location_id: place.id,
    })
  }
  await page.reload()
  await replay.getByText('出发', { exact: true }).waitFor()
  assert.deepEqual(await replay.locator('.bounds span').allTextContents(), ['06:20', '21:40'])
  await click(page, '双人日历')
  const overview = page.getByRole('dialog', { name: '双人日历' })
  const sharedDay = overview.locator('.day[aria-label^="2025-03-16，我 2 条"]')
  await sharedDay.waitFor()
  assert.match(await sharedDay.getAttribute('aria-label'), /3 条$/)
  assert.equal(await sharedDay.locator('.pair-dots i').count(), 2)
  await sharedDay.click()
  await replay.getByText('出发', { exact: true }).waitFor()
  const slider = replay.getByRole('slider', { name: '双人时间轴' })
  assert.equal(await slider.getAttribute('max'), '4')
  assert.equal(await replay.locator('.lane:not(.own) .route-stop').count(), 0)
  await slider.press('End')
  await replay.getByText('回到楼下', { exact: true }).waitFor()
  await replay.locator('.own .route-line').waitFor()
  assert.equal(await replay.locator('.own .route-stop').count(), 2)
  assert.equal(await replay.getByText('私人日记').count(), 0)
  assert.equal(await replay.getByText('花开了').count(), 0)
  await click(page, '返回')
  await map.locator('.route-line').waitFor()
  await click(map, '高频路线')
  const frequent = map.locator('.stop-face.frequent')
  await frequent.first().waitFor()
  assert.deepEqual(await frequent.allTextContents(), ['2', '2'])
  await click(map, '全部路线')
  await map.locator('.route-line').nth(1).waitFor()
  assert.equal(await map.locator('.route-line').count(), 2)
  assert.equal(await map.locator('.route-stop').count(), 2)

  await json(author.context, '/records/' + walk.id + '/audience', { visibility: 'private' }, 'PUT')
  await page.reload()
  await map.locator('a[href="/records/' + breakfast.id + '"]').waitFor()
  assert.equal(await map.locator('.route-stop').count(), 1)
  assert.equal(await map.locator('.route-line').count(), 0)

  await json(author.context, '/records/' + breakfast.id + '/audience', { visibility: 'private' }, 'PUT')
  await page.evaluate(() => window.dispatchEvent(new Event('focus')))
  await map.getByRole('button', { name: '最近一天' }).waitFor()
  await map.getByText('看到了白鹭', { exact: true }).waitFor()
  assert.equal(await map.locator('.route-line').count(), 1)
  assert.equal((await author.context.request.delete(api + '/friends/' + viewer.me.id)).status(), 204)
  await page.reload()
  await page.getByRole('button', { name: '加好友', exact: true }).waitFor()
  const publicPost = page.locator('a[href="/records/' + post.id + '"]')
  await publicPost.first().waitFor()
  assert.equal(await map.count(), 0)
  assert.equal(await page.getByText('今天也有可颂').count(), 0)
  await page.getByRole('button', { name: '点赞', exact: true }).click()
  await page.locator('.stats div').filter({ hasText: '获赞' }).getByText('1', { exact: true }).waitFor()
  await publicPost.first().click()
  await page.waitForURL('**/records/' + post.id)
  assert.deepEqual([...viewer.errors, ...author.errors], [])
})

test('不约而同只配对双方明确分享的近时足迹，联合收录遵循每条足迹的撤回', opts, async (t) => {
  const browser = await prepare(t)
  const a = await user(browser, '清早', 350)
  const b = await user(browser, '晚风', 1250)
  const request = await json(a.context, '/friend-requests', { target_user_id: b.me.id })
  await json(b.context, '/friend-requests/' + request.id + '/status', { status: 'accepted' }, 'PUT')
  const atlas = await json(a.context, '/atlases/invitations', { user_id: b.me.id })
  const accepted = await b.context.request.post(api + '/atlases/invitations/' + atlas.id + '/accept', {
    headers: { 'If-Match': '1' },
  })
  assert.ok(accepted.ok())
  const share = (from, to, at, body) =>
    json(from.context, '/records', {
      body,
      occurred_at: '2025-05-09T' + at + ':00+08:00',
      visibility: to ? 'selected' : 'private',
      recipient_ids: to ? [to.me.id] : [],
    })
  const one = await share(a, b, '09:00', '雨停了')
  await share(a, null, '09:05', '只写给自己')
  const two = await share(b, a, '09:06', '外面有道彩虹')
  await share(a, b, '09:29', '翻到下一页')
  await share(b, a, '19:10', '图书馆关门了')
  await share(a, b, '20:10', '晚饭刚刚好')
  const page = a.page
  await page.goto('/me/pair/' + b.me.id + '?date=2025-05-09')
  await page.locator('.coincidence').click()
  const panel = page.getByRole('dialog', { name: '不约而同' })
  await panel.getByText('相隔 6 分钟').waitFor()
  assert.equal(await panel.getByText('只写给自己').count(), 0)
  await click(panel, '下一组')
  await panel.getByText('相隔 60 分钟').waitFor()
  await click(panel, '上一组')
  await click(panel, '收录两条')
  await panel.getByText('已收录两条').waitFor()
  const album = () => json(b.context, '/atlases/' + atlas.id + '/map', undefined, 'GET')
  assert.deepEqual(
    (await album()).moments.map((m) => m.id),
    [two.id, one.id],
  )
  await click(panel, '回到这一刻')
  await page.locator('.play-controls time').filter({ hasText: '09:06' }).waitFor()
  await page.getByRole('link', { name: '共同地图册' }).click()
  await page.locator('.kept-moments .coincidence').click()
  await panel.getByText('相隔 6 分钟').waitFor()
  await json(b.context, '/records/' + two.id + '/audience', { visibility: 'private' }, 'PUT')
  await page.evaluate(() => window.dispatchEvent(new Event('focus')))
  await panel.waitFor({ state: 'hidden' })
  assert.deepEqual(
    (await album()).moments.map((m) => m.id),
    [one.id],
  )
  assert.deepEqual(a.errors, [])
})

test('下次一起去由双方分别标记，原足迹和共同地图互相可达', opts, async (t) => {
  const browser = await prepare(t)
  const a = await user(browser, '春分', 390)
  const b = await user(browser, '夏至', 320)
  const request = await json(a.context, '/friend-requests', { target_user_id: b.me.id })
  await json(b.context, '/friend-requests/' + request.id + '/status', { status: 'accepted' }, 'PUT')
  const atlas = await json(a.context, '/atlases/invitations', { user_id: b.me.id })
  const accepted = await b.context.request.post(api + '/atlases/invitations/' + atlas.id + '/accept', {
    headers: { 'If-Match': '1' },
  })
  assert.ok(accepted.ok())
  const root = '/atlases/' + atlas.id
  await json(b.context, root + '/trips', { title: '周末散步', start: '2025-05-01', end: '2025-05-01' })
  const city = await json(a.context, '/places', { kind: 'city', name: '和风' + randomUUID().slice(0, 6) })
  const place = await json(a.context, '/places', {
    kind: 'place',
    name: '江边落日书店',
    parent_id: city.id,
    lat: 30.5,
    lon: 114.3,
  })
  const shared = await json(a.context, '/records', {
    location_id: place.id,
    display_location_id: place.id,
    body: '二楼的窗户正对长江。',
    visibility: 'selected',
    recipient_ids: [b.me.id],
  })
  await b.page.goto('/home/friends')
  await click(b.page.locator('#r-' + shared.id), '回应')
  const reply = b.page.getByRole('dialog', { name: '回应好友' })
  await click(reply, '下次一起去')
  await reply.getByText(place.name).waitFor()
  const read = () => json(a.context, root + '/map', undefined, 'GET')
  assert.equal((await read()).places.length, 0)
  await click(reply, '加入想去')
  await reply.getByText('已加入共同地图').waitFor()
  assert.deepEqual((await read()).places[0].wishes, [b.me.id])
  assert.ok(await reply.evaluate((node) => node.scrollWidth <= node.clientWidth))
  await a.page.goto('/records/' + shared.id)
  await click(a.page, '我也想去')
  const matched = a.page.locator('.wish-panel.matched')
  await matched.getByText('都想去').waitFor()
  await matched.getByRole('link', { name: '查看地图' }).click()
  await a.page.locator('.spot-row.chosen').filter({ hasText: '都想去' }).getByText(place.name).waitFor()
  await click(a.page, '旅行册')
  await a.page.getByRole('heading', { name: '旅行足迹', exact: true }).waitFor()
  await b.page.goto('/records/' + shared.id)
  await click(b.page, '取消我的想去')
  await b.page.getByRole('button', { name: '我也想去' }).waitFor()
  assert.deepEqual((await read()).places[0].wishes, [a.me.id])
  assert.deepEqual([...a.errors, ...b.errors], [])
})
