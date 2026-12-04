import assert from 'node:assert/strict'
import { test } from 'node:test'
import { analyzePlanMaterials } from '../src/materialApi.ts'

test('显式分析传入当前旅程及两阶段限定额度，不额外请求', async () => {
  const original = globalThis.fetch
  const calls = []
  const result = { relevance_calls: 3, pair_calls: 3, count: { independent_count: null, reason: 'relation_conflict' } }
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init })
    return new Response(JSON.stringify(result), { status: 200 })
  }
  try {
    const trip = { destination: '青岛', start_date: '2026-12-10', days: '3' }
    const before = structuredClone(trip)
    assert.deepEqual(await analyzePlanMaterials('trip-a', trip), result)
    assert.equal(calls.length, 1)
    assert.equal(calls[0].url, '/api/materials/analyze')
    assert.equal(calls[0].init.method, 'POST')
    assert.deepEqual(JSON.parse(calls[0].init.body), { plan_id: 'trip-a', trip,
      max_relevance_calls: 3, max_pair_calls: 3,
      max_relevance_input_chars: 20000, max_relevance_output_chars: 4000,
      max_pair_input_chars: 20000, max_pair_output_chars: 4000,
      max_coverage_calls: 1, max_coverage_input_chars: 20000, max_coverage_output_chars: 4000 })
    assert.deepEqual(trip, before)
  } finally { globalThis.fetch = original }
})

test('分析失败保留服务提示，非JSON错误提供状态码，不自动重试', async () => {
  const original = globalThis.fetch
  let calls = 0
  globalThis.fetch = async () => { calls++; return new Response('{"detail":"资料分析服务不可用"}', { status: 502 }) }
  try {
    await assert.rejects(analyzePlanMaterials('a', {}), /资料分析服务不可用/)
    assert.equal(calls, 1)
    globalThis.fetch = async () => { calls++; return new Response('unavailable', { status: 503 }) }
    await assert.rejects(analyzePlanMaterials('a', {}), /503/)
    assert.equal(calls, 2)
  } finally { globalThis.fetch = original }
})
