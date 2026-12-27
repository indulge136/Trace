import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import test from 'node:test'
import { chromium } from 'playwright'

const origin = process.env.TRACE_E2E_ORIGIN
const options = {
  skip: origin ? false : '请设置 TRACE_E2E_ORIGIN 指向隔离测试站点',
  timeout: 120_000,
}

async function startBrowser(t) {
  const site = new URL(origin)
  assert.ok(['127.0.0.1', 'localhost', '[::1]'].includes(site.hostname), '仅对隔离的本地测试站点执行')
  assert.equal(site.pathname, '/')
  const config = await fetch(new URL('/api/v1/config', site), { redirect: 'error' })
  assert.equal(config.status, 200)
  assert.equal((await config.json()).testing, true, '必须使用 TRACE_E2E=1 的临时测试库')
  const browser = await chromium.launch({
    headless: true,
    ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : { channel: 'msedge' }),
  })
  const errors = []
  t.after(async () => {
    await browser.close()
    assert.deepEqual(errors, [])
  })
  return async function account(display_name, width) {
    const handle = 'mate' + randomUUID().slice(0, 8)
    const context = await browser.newContext({
      baseURL: site.origin,
      locale: 'zh-CN',
      timezoneId: 'Asia/Shanghai',
      viewport: { width, height: 805 },
    })
    await context.route(
      (url) => url.origin !== site.origin,
      (route) => route.abort(),
    )
    await create(context, 'auth/register', { handle, display_name, password: randomUUID() })
    const page = await context.newPage()
    page.setDefaultTimeout(12_000)
    page.on('pageerror', (error) => errors.push(error.message))
    return page
  }
}

async function create(client, path, data) {
  const response = await client.request.post('/api/v1/' + path, { data })
  assert(response.ok(), path + ' ' + response.status())
  return response.json()
}

const button = (page, name) => page.getByRole('button', { name, exact: true })
const click = (page, name) => button(page, name).click()
async function checkWidth(page) {
  const [content, viewport] = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth])
  assert(content <= viewport, content + ' > ' + viewport)
}

test('无地点饭约、按时段和相处方式筛选、多人回应、私下联系与饭约状态变化', options, async (t) => {
  const account = await startBrowser(t)
  const author = await account('发帖人', 390)
  const reader = await account('同伴', 1280)
  const another = await account('小雨', 360)
  await author.goto('/mates')
  await click(author, '约个饭')
  const term = '火锅' + randomUUID().slice(0, 5)
  const title = '工作日晚上一起吃' + term + '，刚来这座城市，不强求聊天'
  await author.getByPlaceholder('比如下班想吃江西菜', { exact: false }).fill(title)
  await click(author, '从正文提取条件')
  await click(author, '确认并编辑')
  await author.getByText('每周二 19:00–22:00', { exact: false }).waitFor()
  for (const label of ['刚来到这座城市', '随和不强求聊天', '晚餐']) {
    assert.equal(await button(author, label).getAttribute('aria-pressed'), 'true')
  }
  await click(author, '长期饭搭子')
  await click(author, '只约这一顿')
  assert.equal(await button(author, '长期饭搭子').getAttribute('aria-pressed'), 'false')
  await checkWidth(author)
  await click(author, '公开发布')
  await author.getByRole('heading', { name: title, exact: true }).waitFor()
  assert.equal(await button(author, '返回').count(), 1)
  const url = author.url()
  await reader.goto('/mates')
  await reader.getByRole('searchbox', { name: '搜索饭约' }).fill(title)
  await click(reader, '一句话筛选')
  await click(reader, '确认并编辑')
  await click(reader, '查看结果')
  await reader.waitForURL((url) => url.searchParams.get('meal') === '晚餐')
  assert.deepEqual(
    new URL(reader.url()).searchParams.getAll('required').sort(),
    ['刚来到这座城市', '随和不强求聊天'].sort(),
  )
  // The test database can also contain other weekday dinners matching these styles.
  await reader.getByRole('searchbox', { name: '搜索饭约' }).fill(term)
  await click(reader, '饭点表')
  const week = reader.getByRole('dialog', { name: '七天饭点表' })
  await week
    .getByRole('button', { name: /晚餐 1 条饭约/ })
    .last()
    .click()
  await reader.locator('.mate-card .common-time').first().waitFor()
  assert.ok(new URL(reader.url()).searchParams.has('windows'))
  await reader.getByRole('link', { name: title, exact: true }).click()
  await reader.waitForURL(url)
  await reader.locator('.detail-page').getByRole('heading', { name: title, exact: true }).waitFor()
  await checkWidth(reader)
  await click(reader, '收藏')
  await button(reader, '取消收藏').waitFor()
  await click(reader, '想一起吃')
  await reader.getByRole('button', { name: /这个时段我有空/ }).click()
  assert.match(await reader.getByLabel('公开回应内容').inputValue(), /19:00–22:00/)
  await click(reader, '这顿饭可以算我一个吗？')
  assert.equal(await reader.getByLabel('公开回应内容').inputValue(), '这顿饭可以算我一个吗？')
  await reader.getByLabel('公开回应内容').fill('我周三可以')
  await click(reader, '发布公开回应')
  await reader.getByText('我周三可以', { exact: true }).waitFor()
  await another.goto(url)
  await click(another, '想一起吃')
  await another.getByLabel('公开回应内容').fill('可以带上我吗')
  await click(another, '发布公开回应')
  await another.getByText('可以带上我吗', { exact: true }).waitFor()
  await checkWidth(another)
  await author.reload()
  await click(author, '回复 同伴')
  await author.getByLabel('公开回应内容').fill('周三晚上见')
  await click(author, '发布公开回应')
  await author.getByText('周三晚上见', { exact: true }).waitFor()
  await click(author, '暂停饭约')
  await button(author, '恢复饭约').waitFor()
  await reader.reload()
  await click(reader, '继续讨论')
  await reader.getByLabel('公开回应内容').fill('好的')
  await click(reader, '发布公开回应')
  await reader.getByText('好的', { exact: true }).waitFor()
  await click(author, '恢复饭约')
  await click(author, '结束饭约')
  await click(author, '确定')
  await button(author, '重新开启饭约').waitFor()
  await click(author, '重新开启饭约')
  await button(author, '暂停饭约').waitFor()
  await click(reader, '私下约饭')
  const dialog = reader.getByRole('dialog', { name: '私下约饭' })
  await dialog.getByRole('textbox').fill('周三一起吃火锅？')
  await click(dialog, '发送申请')
  await dialog.waitFor({ state: 'hidden' })
  await author.goto('/inbox?tab=requests')
  await author.getByText('周三一起吃火锅？').waitFor()
  await click(author, '同意并聊天')
  await author.waitForURL('**/conversations/*')
})

test('探店与地点只推荐饭约，跨区域预填菜系，非餐饮足迹隐藏建议', options, async (t) => {
  const account = await startBrowser(t)
  const holder = await account('江西菜吃货', 1280)
  const visitor = await account('爱吃辣', 360)
  const uid = randomUUID().slice(0, 6)
  const city = await create(holder, 'places', { kind: 'city', name: '南江' + uid })
  const point = await create(holder, 'places', {
    kind: 'place',
    name: '阿勇大排档' + uid,
    parent_id: city.id,
    lat: 30.311,
    lon: 112.204,
  })
  const record = await create(holder, 'records', {
    kind: 'review',
    body: '来试试江西菜，辣度刚好。',
    topics: ['美食', '江西菜'],
    location_id: point.id,
    display_location_id: point.id,
    visibility: 'public',
  })
  const online = '一起研究辣椒做法' + uid
  const offline = '江西菜午饭局' + uid
  await create(holder, 'mates', { body: online, topics: [{ name: '江西菜' }], mode: 'online' })
  await create(holder, 'mates', { body: offline, mode: 'offline', meal_type: '午餐', node_id: city.id })
  const suggestion = visitor.getByRole('link', { name: '找同样爱吃江西菜的饭搭子', exact: true })
  for (const path of ['/records/' + record.id, '/places/' + point.id]) {
    await visitor.goto(path)
    await suggestion.waitFor()
    assert.equal(await button(visitor, '返回').count(), 1)
    assert.equal(await button(visitor, '找搭子').count(), 0)
    assert.equal(await visitor.locator('main a[href^="/mates"]').count(), 1)
    await checkWidth(visitor)
    await suggestion.click()
    await visitor.getByRole('link', { name: offline, exact: true }).waitFor()
    assert.equal(await visitor.getByRole('link', { name: online, exact: true }).count(), 0)
    assert.equal(await visitor.getByRole('searchbox', { name: '搜索饭约' }).inputValue(), '江西菜')
    assert.deepEqual([...new URL(visitor.url()).searchParams], [['q', '江西菜']])
  }
  await click(visitor, '约个饭')
  await visitor.locator('.topic-editor').first().getByRole('button', { name: '江西菜' }).waitFor()
  assert.equal(await button(visitor, '返回').count(), 1)
  assert.equal(await visitor.getByText(point.name).count(), 0)
  assert.equal(await visitor.getByText('引用公开足迹', { exact: false }).count(), 0)
  await checkWidth(visitor)
  const topic = '木版水印' + uid
  const note = await create(holder, 'records', {
    kind: 'note',
    body: '新技能！ #' + topic,
    visibility: 'public',
  })
  await visitor.goto('/records/' + note.id)
  await visitor.getByText('新技能！', { exact: false }).first().waitFor()
  assert.equal(await visitor.locator('main a[href^="/mates"]').count(), 0)
})

test('自主选择地区、扩大区域、按覆盖范围找饭约、编辑餐次与时段、撤回旧引用、历史管理', options, async (t) => {
  const account = await startBrowser(t)
  const holder = await account('足迹主人', 1280)
  const host = await account('约伴用户', 360)
  const visitor = await account('附近用户', 390)
  const uid = randomUUID().slice(0, 6)
  const city = await create(holder, 'places', { kind: 'city', name: '秋河' + uid })
  const area = await create(holder, 'places', { kind: 'area', name: '文创区' + uid, parent_id: city.id })
  const point = await create(holder, 'places', {
    kind: 'place',
    name: '手作店' + uid,
    parent_id: area.id,
    lat: 30.311,
    lon: 112.204,
  })
  const record = await create(holder, 'records', {
    kind: 'review',
    body: '店里可以做木工',
    location_id: point.id,
    display_location_id: point.id,
    visibility: 'public',
  })
  const legacy = await create(host, 'mates', {
    body: '精确地点' + uid,
    mode: 'offline',
    node_id: point.id,
    source_record_id: record.id,
  })
  const precise = '/mates/' + legacy.id
  await visitor.goto(precise)
  await visitor.getByText('相关足迹', { exact: false }).waitFor()
  await create(host, 'mates', {
    body: '同店晚餐' + uid,
    mode: 'offline',
    meal_type: '晚餐',
    node_id: point.id,
  })
  await host.goto('/mates?node_id=' + point.id)
  await host.getByRole('button', { name: point.name, exact: true }).waitFor()
  await click(host, '约个饭')
  await host
    .locator('main')
    .getByRole('button', { name: /扩大到/ })
    .click()
  await host.getByRole('button', { name: area.name, exact: true }).waitFor()
  assert.equal(await host.getByText('引用公开足迹', { exact: false }).count(), 0)
  await host.getByPlaceholder('比如下班想吃江西菜', { exact: false }).fill('周边晚餐' + uid)
  await click(host, '晚餐')
  await click(host, '添加时段')
  await click(host, '每周重复')
  await click(host, '工作日')
  await click(host, '晚上')
  await click(host, '确定时段')
  await checkWidth(host)
  await click(host, '公开发布')
  await host.getByRole('heading', { name: '周边晚餐' + uid }).waitFor()
  const district = host.url()
  await visitor.goto('/mates?node_id=' + point.id)
  await visitor.getByRole('link', { name: '同店晚餐' + uid, exact: true }).waitFor()
  assert.equal(await visitor.getByRole('link', { name: '精确地点' + uid, exact: true }).count(), 0)
  assert.equal(await visitor.getByRole('link', { name: '周边晚餐' + uid, exact: true }).count(), 0)
  await visitor.getByRole('button', { name: /^筛选 ·/ }).click()
  await visitor.getByLabel('也看覆盖这里的区域需求').check()
  await click(visitor, '查看结果')
  await visitor.getByRole('link', { name: '周边晚餐' + uid, exact: true }).waitFor()
  await checkWidth(visitor)
  await host.getByRole('link', { name: '编辑', exact: true }).click()
  assert.equal(await button(host, '线上').count(), 0)
  await click(host, '夜宵')
  await click(host, '保存修改')
  await host.getByRole('heading', { name: '周边晚餐' + uid }).waitFor()
  const saved = await host.request.get('/api/v1' + new URL(district).pathname)
  assert.equal(saved.status(), 200)
  const meal = await saved.json()
  assert.equal(meal.mode, 'offline')
  assert.equal(meal.meal_type, '夜宵')
  assert.equal(meal.node_id, area.id)
  assert.equal(meal.windows.length, 5)
  const changed = await holder.request.put('/api/v1/records/' + record.id + '/audience', {
    data: { visibility: 'private' },
  })
  assert(changed.ok())
  await visitor.goto(precise)
  await visitor.getByRole('heading', { name: '精确地点' + uid }).waitFor()
  assert.equal(await visitor.getByText('相关足迹', { exact: false }).count(), 0)
  await click(host, '删除帖子')
  await click(host, '确定')
  await host.waitForURL('**/me/mates')
  await host.getByRole('link', { name: '同店晚餐' + uid, exact: true }).waitFor()
  await click(host, '历史搭子帖')
  await host.getByRole('link', { name: '精确地点' + uid, exact: true }).click()
  await host.getByRole('link', { name: '编辑', exact: true }).click()
  await click(host, '线上')
  await click(host, '保存修改')
  await host.getByRole('heading', { name: '精确地点' + uid }).waitFor()
  const historical = await (await host.request.get('/api/v1' + precise)).json()
  assert.equal(historical.mode, 'online')
  assert.equal(historical.node_id, null)
  assert.equal(historical.meal_type, null)
})
