import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import test from 'node:test'
import { chromium } from 'playwright'

const origin = process.env.TRACE_E2E_ORIGIN
const testSite = async () => {
  const url = new URL(origin)
  assert.ok(['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname), '仅对隔离的本地测试站点执行')
  assert.equal(url.pathname, '/')
  const config = await fetch(new URL('/api/v1/config', url), { redirect: 'error' })
  assert.equal(config.status, 200)
  assert.equal((await config.json()).testing, true, '必须使用 TRACE_E2E=1 的临时测试库')
  return url.origin
}

const click = (scope, name) => scope.getByRole('button', { name, exact: true }).click()
const arrive = (page, path) => page.goto(path, { waitUntil: 'domcontentloaded' })

async function register(browser, site, who, mobile, errors) {
  const context = await browser.newContext({
    baseURL: site,
    locale: 'zh-CN',
    viewport: mobile ? { width: 390, height: 844 } : { width: 1280, height: 800 },
  })
  const page = await context.newPage()
  page.on('pageerror', (error) => errors.push(error.message))
  page.setDefaultTimeout(12_000)
  await arrive(page, '/register?redirect=/me/friends')
  await page.getByPlaceholder('输入用户号').fill(who.handle)
  await page.getByPlaceholder('你想被怎样称呼？').fill(who.name)
  await page.getByPlaceholder('至少 8 个字符').fill(who.password)
  await click(page, '注册并登录')
  await page.waitForURL((url) => url.pathname === '/me/friends')
  await page.getByRole('heading', { name: '好友与分组' }).waitFor()
  const profile = await context.request.get('/api/v1/me')
  assert.equal(profile.status(), 200)
  const self = await profile.json()
  assert.equal(self.handle, who.handle)
  return { page, id: self.id }
}

test(
  '真实账号可跨设备互加好友、分组、确认联系、聊天、屏蔽与退出',
  {
    skip: origin ? false : '请设置 TRACE_E2E_ORIGIN 指向隔离测试站点',
    timeout: 150_000,
  },
  async (t) => {
    const site = await testSite()
    const browser = await chromium.launch({
      headless: true,
      ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : { channel: 'msedge' }),
    })
    t.after(() => browser.close())
    const errors = []
    const suffix = randomUUID().slice(0, 8)
    const alice = { handle: 'al_' + suffix, name: '青禾' + suffix, password: randomUUID() }
    const bob = { handle: 'bo_' + suffix, name: '阿柏' + suffix, password: randomUUID() }
    const { page: a, id: aid } = await register(browser, site, alice, true, errors)
    const { page: b, id: bid } = await register(browser, site, bob, false, errors)
    assert.notEqual(aid, bid)

    await click(a, '加好友')
    const find = a.getByRole('dialog', { name: '添加好友' })
    await find.getByPlaceholder('用户号或可搜索的昵称').fill(bob.handle)
    await click(find, '搜索')
    await find.getByRole('link', { name: new RegExp(bob.name) }).click()
    await a.waitForURL('**/users/' + bid)
    await click(a, '加好友')
    await a.getByRole('button', { name: '已申请' }).waitFor()
    await arrive(b, '/inbox?tab=requests')
    await b.getByText(alice.name, { exact: true }).waitFor()
    await click(b, '同意加好友')
    await b.getByText('没有待处理的好友或联系申请').waitFor()

    await arrive(a, '/me/friends')
    await a.getByText(bob.name, { exact: true }).waitFor()
    await click(a, '新建分组')
    const group = a.getByRole('dialog', { name: '新建分组' })
    await group.getByPlaceholder('给这组好友起个名字').fill('观星小组')
    await group.getByRole('checkbox').check()
    await click(group, '保存分组')
    await a.getByRole('button', { name: '观星小组 1' }).waitFor()
    const memberships = await a.request.get('/api/v1/groups')
    assert.deepEqual((await memberships.json()).items[0].member_ids, [bid])

    await a.getByRole('link', { name: new RegExp(bob.name) }).click()
    await click(a, '联系')
    const contact = a.getByRole('dialog', { name: '申请联系' })
    await contact.getByRole('textbox').fill('周末有空一起看星星吗？')
    await click(contact, '发送申请')
    await contact.waitFor({ state: 'hidden' })
    const before = await a.request.get('/api/v1/conversations')
    assert.equal((await before.json()).items.length, 0)
    await arrive(b, '/inbox?tab=requests')
    await b.getByText('周末有空一起看星星吗？').waitFor()
    await click(b, '同意并聊天')
    await b.waitForURL('**/conversations/*')
    const chatPath = new URL(b.url()).pathname
    await b.getByPlaceholder('输入消息').fill('下午六点半可以')
    await click(b, '发送')
    await b.getByText('下午六点半可以', { exact: true }).waitFor()
    await b.getByPlaceholder('输入消息').fill('我们在北门见吧')
    await click(b, '发送')
    await b.getByText('我们在北门见吧', { exact: true }).waitFor()
    await arrive(a, '/inbox')
    await a.getByLabel('通知类型').selectOption('message')
    await click(a, '只看未读')
    await a.locator('.history summary').getByText('2 条未读').click()
    assert.equal(await a.locator('.notice-day .event').count(), 1)
    assert.equal(await a.locator('.notice-day li').count(), 2)
    await a.locator('.event-link').click()
    await a.waitForURL('**' + chatPath)
    await a.getByText('我们在北门见吧', { exact: true }).waitFor()
    const unread = await a.request.get('/api/v1/notifications?kind=message&only_unread=true')
    assert.equal((await unread.json()).unread_count, 0)
    await arrive(a, '/inbox?tab=chats')
    await a.getByRole('link', { name: new RegExp(bob.name) }).click()
    await a.waitForURL('**' + chatPath)
    await a.getByText('下午六点半可以', { exact: true }).waitFor()
    await a.getByPlaceholder('输入消息').fill('我带上望远镜')
    await click(a, '发送')
    await b.getByText('我带上望远镜', { exact: true }).waitFor()

    await click(a, '发张约饭卡')
    const proposal = a.getByRole('dialog', { name: '发张约饭卡' })
    await click(proposal, '晚餐')
    const day = new Date(Date.now() + 3 * 86400000).toISOString().slice(0, 10)
    await proposal.getByLabel('日期').fill(day)
    await proposal.getByLabel('时间').fill('18:30')
    await proposal.getByLabel('在哪儿见').fill('街角餐厅,北门')
    await click(proposal, '各付各的')
    await click(proposal, '发送约饭卡')
    await a.locator('.meal-ticket').getByText('等对方确认').waitFor()
    await b.reload()
    await b.locator('.meal-ticket').getByText('等你确认').waitFor()
    await click(b, '确认饭约')
    await b.locator('.meal-ticket').getByText('已约好').waitFor()
    await a.reload()
    await a.locator('.meal-ticket').getByText('已约好').waitFor()
    const calendar = a.waitForEvent('download')
    await click(a, '导出日历')
    const file = await calendar
    assert.equal(file.suggestedFilename(), 'Trace-meal.ics')
    const stream = await file.createReadStream()
    const chunks = []
    for await (const chunk of stream) chunks.push(chunk)
    const ics = Buffer.concat(chunks).toString('utf8')
    assert.ok(ics.includes('DTSTART:' + day.replaceAll('-', '') + 'T103000Z'))
    assert.ok(ics.includes('LOCATION:街角餐厅\\,北门'))
    await click(a, '取消饭约')
    await click(a.getByRole('dialog', { name: '请确认' }), '确定')
    await a.locator('.meal-ticket').getByText('已取消').waitFor()
    await b.reload()
    await b.locator('.meal-ticket').getByText('已取消').waitFor()

    await arrive(a, '/users/' + bid)
    await click(a, '更多操作')
    const menu = a.getByRole('dialog', { name: '更多操作' })
    const report = menu.getByRole('button', { name: '举报', exact: true })
    const reportRow = await report.boundingBox()
    const friendRow = await menu.getByRole('button', { name: '解除好友' }).boundingBox()
    assert.equal(reportRow.width, friendRow.width)
    assert.equal(reportRow.height, friendRow.height)
    await report.click()
    const form = a.getByRole('dialog', { name: '举报内容' })
    await form.getByLabel('举报原因').waitFor()
    await click(form, '关闭')
    await click(menu, '屏蔽')
    await click(a.getByRole('dialog', { name: '请确认' }), '确定')
    await a.waitForURL('**/me/friends')
    await a.getByText('还没有好友，试试搜索用户号').waitFor()
    const blockedChat = await b.request.get('/api/v1' + chatPath + '/messages')
    assert.equal(blockedChat.status(), 404)
    await arrive(a, '/me/settings')
    await click(a, '隐私')
    await click(a, '解除屏蔽')
    await a.getByText('暂无屏蔽').waitFor()
    assert.deepEqual((await (await a.request.get('/api/v1/friends')).json()).items, [])
    await click(a, '个人资料')
    await a.getByPlaceholder('介绍一下自己').fill('周末看星星')
    await click(a, '保存设置')
    await a.getByText('设置已保存', { exact: true }).waitFor()
    await click(a, '退出登录')
    await click(a.getByRole('dialog', { name: '请确认' }), '确定')
    await a.waitForURL('**/login')
    assert.equal((await a.request.get('/api/v1/me')).status(), 401)
    await arrive(a, '/login?redirect=/me')
    await a.getByPlaceholder('输入用户号').fill(alice.handle)
    await a.getByPlaceholder('输入密码').fill(alice.password)
    await click(a, '登录')
    await a.waitForURL((url) => url.pathname === '/me')
    await a.getByText('周末看星星', { exact: true }).waitFor()
    assert.deepEqual(errors, [])
  },
)
