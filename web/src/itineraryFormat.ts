// 展示用的纯函数。未知值一律显示为明确的“未知”文案，不编造数值。

import type { Activity, DailyPlan, Itinerary, Place, TransportSegment, WeatherSnapshot } from './types'

// "09:30:00" 或 "09:30" -> "09:30"
export function formatTime(value: string): string {
  return value.slice(0, 5)
}

export function formatTimeRange(activity: Activity): string {
  return `${formatTime(activity.start_time)}–${formatTime(activity.end_time)}`
}

export function placeNameById(places: Place[], placeId: string): string {
  return places.find((place) => place.place_id === placeId)?.name ?? '未知地点'
}

export function formatWeather(weather: WeatherSnapshot): string {
  if (!weather.available) return '暂无可用预报'
  const raw = (weather.condition ?? '').replace(/^\d+\s*时段预报[：:]\s*/, '').trim()
  const translations: Record<string, string> = {
    clear: '晴', sunny: '晴', 'partly cloudy': '多云', cloudy: '多云', overcast: '阴',
    mist: '薄雾', fog: '雾', 'freezing fog': '冻雾',
    'light rain': '小雨', 'moderate rain': '中雨', 'heavy rain': '大雨',
    'light drizzle': '毛毛雨', drizzle: '毛毛雨', 'patchy rain possible': '局部可能有雨',
    'patchy rain nearby': '附近局部有雨', 'light rain shower': '小阵雨',
    'moderate or heavy rain shower': '中到大阵雨', 'torrential rain shower': '暴雨',
    'light snow': '小雪', 'moderate snow': '中雪', 'heavy snow': '大雪',
    'patchy snow possible': '局部可能有雪', blizzard: '暴风雪',
    'light sleet': '小雨夹雪', 'moderate or heavy sleet': '中到大雨夹雪',
    'thundery outbreaks possible': '可能有雷雨', 'thundery outbreaks in nearby': '附近可能有雷雨',
    'patchy light rain with thunder': '局部小雷雨', 'moderate or heavy rain with thunder': '中到大雷雨',
  }
  const condition = translations[raw.toLowerCase()] ?? (/[a-z]/i.test(raw) ? '天气状况未知' : raw || '天气状况未知')
  return `${condition}，${weather.min_temp_c}°C ～ ${weather.max_temp_c}°C`
}

export function formatCost(cost: number | null): string {
  return cost === null ? '费用未知' : `约 ¥${cost}`
}

export function formatSegmentDuration(segment: TransportSegment): string {
  const route = segment.route
  if (route?.status === 'failed') return '该段路线不可用'
  if (route?.status === 'ok' && route.duration_seconds !== null) {
    const distance = route.distance_meters
    const distanceText = distance === null ? '' : distance < 1000
      ? ` · 约 ${distance} 米`
      : ` · 约 ${Number((distance / 1000).toFixed(1))} 公里`
    return `预计 ${Math.ceil(route.duration_seconds / 60)} 分钟${distanceText}`
  }
  return '该段路线未查询'
}

export function formatRouteDetails(segment: TransportSegment): string {
  const route = segment.route
  if (!route || route.status !== 'ok') return route?.failure_reason ?? ''
  const source = route.source === 'amap' ? '高德' : route.source
  const date = new Date(route.queried_at)
  const timestamp = Number.isNaN(date.getTime()) ? '未知' : new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(date)
  return `来源：${source}；查询时间：${timestamp}（北京时间）`
}

// 总费用为 null 时，无法判断是否符合预算。
export function budgetStatus(itinerary: Itinerary): string {
  const { estimated_total_cny: total } = itinerary
  const budget = itinerary.request.budget_cny
  if (total === null) return '总费用未知，无法判断是否符合预算'
  if (budget === null) return `预计总费用约 ¥${total}（未设置预算）`
  return total > budget
    ? `预计总费用约 ¥${total}，超出预算 ¥${budget}`
    : `预计总费用约 ¥${total}，预算 ¥${budget} 以内`
}

export function describeDay(day: DailyPlan): string {
  return `第 ${day.day_number} 天 · ${day.plan_date}`
}

export function routeCompletionStatus(itinerary: Itinerary): string {
  const segments = itinerary.daily_plans.flatMap((day) => day.transport_segments)
  if (!segments.length) return '行程活动之间无需交通路线'
  const completed = segments.filter((segment) => segment.route?.status === 'ok').length
  return completed === segments.length ? `交通路线已完成（${completed} 段）`
    : `交通路线未完成（${completed}/${segments.length} 段可用）；缺失或失败段不显示连线`
}


export function formatTransportMode(mode: string): string {
  return ['打车', '出租车', 'taxi'].includes(mode.trim().toLowerCase()) ? '驾车' : mode
}
