import type { PlacePhotoBinding } from './placePhotos'

// 只收录已核实地点身份、作者、许可及外链展示条件的照片。
// 使用来源 + POI ID 精确绑定；空目录保持数字标点，不查询或保存图片。
export const placePhotoCatalog: readonly PlacePhotoBinding[] = []
