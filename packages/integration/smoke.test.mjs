import assert from 'node:assert/strict'
import { test } from 'node:test'

const origin = `http://127.0.0.1:${process.env.TRACE_PORT || '18080'}`

async function get(path) {
  const response = await fetch(new URL(path, origin), { signal: AbortSignal.timeout(5000) })
  assert.equal(response.status, 200, path)
  return response
}

test('页面和前端入口脚本可访问', async () => {
  const html = await (await get('/')).text()
  assert.match(html, /id="app"/)
  const script = html.match(/<script[^>]*src="([^"]+)"/)?.[1]
  assert.ok(script)
  assert.match((await get(script)).headers.get('content-type'), /javascript/)
})

test('同源代理可访问健康接口及 OpenAPI', async () => {
  const health = await get('/api/v1/health')
  assert.deepEqual(await health.json(), { status: 'ok' })
  const schema = await (await get('/api/openapi.json')).json()
  assert.equal(schema.paths['/api/v1/health'].get.operationId, 'getHealth')
  assert.match(await (await get('/api/docs')).text(), /Swagger UI/)
})

test('深链接、同源地图检索和个人数据的匿名访问边界', async () => {
  assert.match(await (await get('/home/discover')).text(), /id="app"/)
  const config = await (await get('/api/v1/config')).json()
  assert.equal(typeof config.sample, 'boolean')
  assert.equal(typeof config.demo_enabled, 'boolean')
  if (!config.sample) assert.equal(config.demo_enabled, false)
  for (const endpoint of ['search', 'feed']) {
    const response = await fetch(origin + '/api/v1/discovery/' + endpoint, {
      method: 'POST', headers: { Origin: origin, 'Content-Type': 'application/json' },
      body: JSON.stringify({ limit: 2 }), signal: AbortSignal.timeout(8000),
    })
    assert.equal(response.status, 200)
    const { items } = await response.json()
    assert.ok(Array.isArray(items))
    if (endpoint === 'feed') {
      for (const row of items) {
        assert.ok(row.author.id)
        assert.equal(row.visibility, 'public')
        for (const count of [row.like_count, row.favorite_count, row.comment_count]) {
          assert.ok(Number.isInteger(count) && count >= 0)
        }
      }
    }
  }
  const mine = await fetch(origin + '/api/v1/records?scope=mine')
  assert.equal(mine.status, 401)
})
