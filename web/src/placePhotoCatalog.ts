import type { PlacePhotoBinding } from './placePhotos'

// 只收录已核实地点身份、作者、许可及外链展示条件的照片。
// 使用来源 + POI ID 精确绑定；空目录保持数字标点，不查询或保存图片。
export const placePhotoCatalog: readonly PlacePhotoBinding[] = [
  {
    // 青岛栈桥景区，太平路12号；核对业务地点身份后精确绑定。
    // Commons文件说明：青岛栈桥；未裁切，仅由来源提供缩略图。
    placeSource: 'amap',
    placeId: 'B0FFG19SSX',
    photos: [{
      imageUrl: 'https://commons.wikimedia.org/w/index.php?title=Special:Redirect/file/20240729_Zhanqiao_01.jpg&width=320',
      sourcePageUrl: 'https://commons.wikimedia.org/wiki/File:20240729_Zhanqiao_01.jpg',
      author: 'Windmemories',
      license: 'CC BY-SA 4.0',
      licenseUrl: 'https://creativecommons.org/licenses/by-sa/4.0/',
    }],
  },
]
