import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import test from 'node:test'
import { chromium } from 'playwright'

const origin = process.env.TRACE_E2E_ORIGIN
const click = (scope, name) => scope.getByRole('button', { name, exact: true }).click()
const dialog = (page, name) => page.getByRole('dialog', { name, exact: true })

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
  '手机和桌面可补录独立地点、逐级新建地区、提问并从回答关键词回访',
  {
    skip: origin ? false : '需要 TRACE_E2E_ORIGIN 指向隔离库',
    timeout: 120_000,
  },
  async (t) => {
    const site = new URL(origin)
    assert.ok(['127.0.0.1', 'localhost', '[::1]'].includes(site.hostname))
    const config = await fetch(new URL('/api/v1/config', site), { redirect: 'error' })
    assert.equal((await config.json()).testing, true)
    const browser = await chromium.launch({
      headless: true,
      ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : { channel: 'msedge' }),
    })
    t.after(() => browser.close())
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
    await mobile.getByRole('button', { name: point, exact: true }).first().waitFor()
    await mobile.getByRole('link', { name: '查看地点' }).click()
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
