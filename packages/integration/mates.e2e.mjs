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

test('无地点独立发帖、按描述筛选、多人回应和招募状态变化', options, async (t) => {
  const account = await startBrowser(t)
  const author = await account('发帖人', 390)
  const reader = await account('同伴', 1280)
  const another = await account('小雨', 360)
  await author.goto('/mates')
  await click(author, '发帖')
  const term = '拓片' + randomUUID().slice(0, 5)
  const title = '工作日晚上线上一起' + term
  await author.getByPlaceholder('写下你想做的事', { exact: false }).fill(title)
  await click(author, '从正文提取条件')
  await click(author, '确认并编辑')
  await author.getByText('每周二 19:00–22:00', { exact: false }).waitFor()
  await checkWidth(author)
  await click(author, '公开发布')
  await author.getByRole('heading', { name: title, exact: true }).waitFor()
  assert.equal(await button(author, '返回').count(), 1)
  const url = author.url()
  await reader.goto('/mates')
  await reader.getByRole('searchbox', { name: '搜索搭子帖' }).fill(title)
  await click(reader, '一句话筛选')
  await click(reader, '确认并编辑')
  await click(reader, '查看结果')
  await reader.getByRole('link', { name: title, exact: true }).click()
  await checkWidth(reader)
  await click(reader, '收藏')
  await button(reader, '取消收藏').waitFor()
  await click(reader, '我也想参加')
  await reader.getByLabel('公开回应内容').fill('我周三可以')
  await click(reader, '发布公开回应')
  await reader.getByText('我周三可以', { exact: true }).waitFor()
  await another.goto(url)
  await click(another, '我也想参加')
  await another.getByLabel('公开回应内容').fill('可以带上我吗')
  await click(another, '发布公开回应')
  await another.getByText('可以带上我吗', { exact: true }).waitFor()
  await checkWidth(another)
  await author.reload()
  await click(author, '回复 同伴')
  await author.getByLabel('公开回应内容').fill('周三晚上见')
  await click(author, '发布公开回应')
  await author.getByText('周三晚上见', { exact: true }).waitFor()
  await click(author, '暂停招募')
  await button(author, '恢复招募').waitFor()
  await reader.reload()
  await click(reader, '继续讨论')
  await reader.getByLabel('公开回应内容').fill('好的')
  await click(reader, '发布公开回应')
  await reader.getByText('好的', { exact: true }).waitFor()
  await click(author, '恢复招募')
  await click(author, '结束招募')
  await click(author, '确定')
  await button(author, '重新招募').waitFor()
  await click(author, '重新招募')
  await button(author, '暂停招募').waitFor()
})

test('探店、足迹和地点只按兴趣推荐搭子，跨区域搜索并预填主题', options, async (t) => {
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
  await create(holder, 'mates', { body: offline, mode: 'offline', node_id: city.id })
  const suggestion = visitor.getByRole('link', { name: '去找同样对江西菜感兴趣的搭子', exact: true })
  for (const path of ['/records/' + record.id, '/places/' + point.id]) {
    await visitor.goto(path)
    await suggestion.waitFor()
    assert.equal(await button(visitor, '返回').count(), 1)
    assert.equal(await button(visitor, '找搭子').count(), 0)
    assert.equal(await visitor.locator('main a[href^="/mates"]').count(), 1)
    await checkWidth(visitor)
    await suggestion.click()
    await visitor.getByRole('link', { name: online, exact: true }).waitFor()
    await visitor.getByRole('link', { name: offline, exact: true }).waitFor()
    assert.equal(await visitor.getByRole('searchbox', { name: '搜索搭子帖' }).inputValue(), '江西菜')
    assert.deepEqual([...new URL(visitor.url()).searchParams], [['q', '江西菜']])
  }
  await click(visitor, '发帖')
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
  await visitor.getByRole('link', { name: '去找同样对' + topic + '感兴趣的搭子', exact: true }).click()
  await visitor.getByRole('searchbox', { name: '搜索搭子帖' }).waitFor()
  assert.deepEqual([...new URL(visitor.url()).searchParams], [['q', topic]])
})

test('自主选择地区、扩大区域、按覆盖范围找帖、转为线上、撤回旧引用与删除', options, async (t) => {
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
  await host.goto('/mates?node_id=' + point.id)
  await host.getByRole('button', { name: point.name, exact: true }).waitFor()
  await click(host, '发帖')
  await host
    .locator('main')
    .getByRole('button', { name: /扩大到/ })
    .click()
  await host.getByRole('button', { name: area.name, exact: true }).waitFor()
  assert.equal(await host.getByText('引用公开足迹', { exact: false }).count(), 0)
  await host.getByPlaceholder('写下你想做的事', { exact: false }).fill('周边晚餐' + uid)
  await click(host, '添加时段')
  await click(host, '工作日')
  await click(host, '晚上')
  await click(host, '确定时段')
  await checkWidth(host)
  await click(host, '公开发布')
  await host.getByRole('heading', { name: '周边晚餐' + uid }).waitFor()
  const district = host.url()
  await visitor.goto('/mates?node_id=' + point.id)
  await visitor.getByRole('link', { name: '精确地点' + uid, exact: true }).waitFor()
  assert.equal(await visitor.getByRole('link', { name: '周边晚餐' + uid, exact: true }).count(), 0)
  await visitor.getByRole('button', { name: /^筛选 ·/ }).click()
  await visitor.getByLabel('也看覆盖这里的区域需求').check()
  await click(visitor, '查看结果')
  await visitor.getByRole('link', { name: '周边晚餐' + uid, exact: true }).waitFor()
  await checkWidth(visitor)
  await host.getByRole('link', { name: '编辑', exact: true }).click()
  await click(host, '线上')
  await click(host, '保存修改')
  await host.getByRole('heading', { name: '周边晚餐' + uid }).waitFor()
  const saved = await host.request.get('/api/v1' + new URL(district).pathname)
  assert.equal(saved.status(), 200)
  const online = await saved.json()
  assert.equal(online.mode, 'online')
  assert.equal(online.node_id, null)
  assert.equal(online.windows.length, 5)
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
  await host.getByRole('link', { name: '精确地点' + uid, exact: true }).waitFor()
})
