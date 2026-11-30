import assert from 'node:assert/strict'
import { test } from 'node:test'
import { formatTransportMode, formatSegmentDuration, formatRouteDetails, routeCompletionStatus, formatWeather } from '../src/itineraryFormat.ts'

const segment = { from_place_id: 'P1', to_place_id: 'P2', mode: '步行', estimated_minutes: 99 }
const route = {
  status: 'ok', source: 'amap', queried_at: '2026-11-26T06:30:00+00:00',
  distance_meters: 180, duration_seconds: 121, parts: [], failure_reason: null,
}

test('成功路线按秒取整并显示距离、来源及北京时间', () => {
  const value = { ...segment, route }
  assert.equal(formatSegmentDuration(value), '预计 3 分钟 · 约 180 米')
  assert.equal(formatRouteDetails(value), '来源：高德；查询时间：2026-11-26 14:30（北京时间）')
  assert.equal(formatSegmentDuration({ ...segment, route: { ...route, distance_meters: 1250 } }),
    '预计 3 分钟 · 约 1.3 公里')
})

test('失败显示不可用及原因，隐藏残留分钟', () => {
  const value = { ...segment, route: { ...route, status: 'failed', distance_meters: null,
    duration_seconds: null, failure_reason: '公交查询缺少可靠城市编码，未查询路线' } }
  assert.equal(formatSegmentDuration(value), '该段路线不可用')
  assert.equal(formatRouteDetails(value), '公交查询缺少可靠城市编码，未查询路线')
})

test('旧行程显示未查询，不展示原估计或伪造来源', () => {
  for (const route of [undefined, null]) {
    assert.equal(formatSegmentDuration({ ...segment, route }), '该段路线未查询')
    assert.equal(formatRouteDetails({ ...segment, route }), '')
    assert.equal(formatSegmentDuration({ ...segment, route, estimated_minutes: null }), '该段路线未查询')
  }
})


test('所有行程的旧交通别名统一展示驾车', () => {
  for (const mode of ['打车', '出租车', ' TAXI ', '驾车']) assert.equal(formatTransportMode(mode), '驾车')
  assert.equal(formatTransportMode('公共交通'), '公共交通')
})


test('路线总状态区分全部成功、部分失败、旧数据与无需连接', () => {
  const status = (segments) => routeCompletionStatus({ daily_plans: [{ transport_segments: segments }] })
  assert.equal(status([]), '行程活动之间无需交通路线')
  assert.equal(status([{ ...segment, route }]), '交通路线已完成（1 段）')
  assert.match(status([segment]), /未完成（0\/1/)
  assert.match(status([{ ...segment, route }, { ...segment, route: { status: 'failed' } }]), /未完成（1\/2/)
})


test('天气展示去掉时段前缀并转换中文，未知英文不猜测', () => {
  const weather = { available: true, min_temp_c: 2, max_temp_c: 13 }
  assert.equal(formatWeather({ ...weather, condition: '0 时段预报：Clear' }), '晴，2°C ～ 13°C')
  assert.equal(formatWeather({ ...weather, condition: 'Light rain' }), '小雨，2°C ～ 13°C')
  assert.equal(formatWeather({ ...weather, condition: '晴' }), '晴，2°C ～ 13°C')
  assert.equal(formatWeather({ ...weather, condition: 'Unrecognized weather' }), '天气状况未知，2°C ～ 13°C')
  assert.equal(formatWeather({ available: false }), '暂无可用预报')
})
