// 与 API_CONTRACT.md 及 core/trip_models.py 对齐的响应类型。
// 时间字段由后端 jsonable_encoder 输出为 "HH:MM:SS"；日期为 "YYYY-MM-DD"。

export interface Place {
  place_id: string
  name: string
  address: string
  latitude: number
  longitude: number
  source: string
  queried_at: string
  citycode?: string | null
}

export interface WeatherSnapshot {
  forecast_date: string
  condition: string | null
  min_temp_c: number | null
  max_temp_c: number | null
  available: boolean
  source: string
  queried_at: string
}

export interface Activity {
  place_id: string
  description: string
  start_time: string
  end_time: string
}

export interface RoutePart {
  mode: string
  positions: [number, number][]
}

export interface RouteSnapshot {
  status: 'ok' | 'failed'
  source: string
  queried_at: string
  distance_meters: number | null
  duration_seconds: number | null
  parts: RoutePart[]
  failure_reason: string | null
  failure_kind?: 'no_route' | 'blocked' | 'unavailable' | null
}

export interface TransportSegment {
  from_place_id: string
  to_place_id: string
  mode: string
  estimated_minutes: number | null
  route?: RouteSnapshot | null
}

export interface DailyPlan {
  day_number: number
  plan_date: string
  weather: WeatherSnapshot
  activities: Activity[]
  transport_segments: TransportSegment[]
  estimated_cost_cny: number | null
  cost_basis: string | null
}

export interface TripRequestData {
  destination: string
  start_date: string
  days: number
  travelers: number
  budget_cny: number | null
  preferences: string[]
}

// map_days：由后端 build_map_days 生成。position 与 positions 均为 [经度, 纬度]。
export interface MapStop {
  order: number
  place_id: string
  name: string
  position: [number, number]
}

export interface MapLine {
  kind: string
  label: string
  positions: [number, number][]
}

export interface MapDay {
  day_number: number
  plan_date: string
  stops: MapStop[]
  line: MapLine
  segments?: MapSegment[]
}

export interface MapSegment {
  from_order: number
  to_order: number
  kind: 'route_snapshot' | 'place_order_schematic'
  parts: RoutePart[]
  fallback_positions: [number, number][]
}

export interface Itinerary {
  request: TripRequestData
  places: Place[]
  daily_plans: DailyPlan[]
  estimated_total_cny: number | null
  generated_at: string
  web_evidence?: string
  material_snapshot?: MaterialSnapshot | null
}

export interface MaterialSource {
  kind: 'saved' | 'search'
  title: string
  text: string
  url: string
}

export interface MaterialSnapshot {
  sources: Record<string, MaterialSource>
  activities: { date: string; place: string; description: string; start_time: string; citation_ids: string[] }[]
}
