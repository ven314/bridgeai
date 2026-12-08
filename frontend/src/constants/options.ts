// 桥梁类型
export const BRIDGE_TYPES = {
  SIMPLY_SUPPORTED: '简支梁桥',
  CONTINUOUS: '连续梁桥',
  RIGID_FRAME: '刚构桥',
  CABLE_STAYED: '斜拉桥',
  SUSPENSION: '悬索桥',
  ARCH: '拱桥',
} as const

export const BRIDGE_TYPE_OPTIONS = Object.entries(BRIDGE_TYPES).map(([key, value]) => ({
  label: value,
  value: key,
}))

// 梁型
export const GIRDER_TYPES = {
  T_BEAM: 'T梁',
  BOX_SINGLE: '单箱单室箱梁',
  BOX_DOUBLE: '单箱双室箱梁',
  BOX_TRIPLE: '单箱三室箱梁',
  I_BEAM: '工字梁',
  STEEL_TRUSS: '钢桁架',
} as const

export const GIRDER_TYPE_OPTIONS = Object.entries(GIRDER_TYPES).map(([key, value]) => ({
  label: value,
  value: key,
}))

// 桥墩类型
export const PIER_TYPES = {
  COLUMN: '柱式墩',
  THIN_WALL: '薄壁墩',
  HOLLOW: '空心墩',
  SOLID: '实体墩',
} as const

export const PIER_TYPE_OPTIONS = Object.entries(PIER_TYPES).map(([key, value]) => ({
  label: value,
  value: key,
}))

// 桥台类型
export const ABUTMENT_TYPES = {
  GRAVITY: '重力式桥台',
  LIGHT: '轻型桥台',
  FRAME: '框架式桥台',
} as const

export const ABUTMENT_TYPE_OPTIONS = Object.entries(ABUTMENT_TYPES).map(([key, value]) => ({
  label: value,
  value: key,
}))

// 基础类型
export const FOUNDATION_TYPES = {
  SPREAD: '扩大基础',
  PILE: '桩基础',
  CAISSON: '沉井基础',
} as const

export const FOUNDATION_TYPE_OPTIONS = Object.entries(FOUNDATION_TYPES).map(([key, value]) => ({
  label: value,
  value: key,
}))

// 混凝土强度等级
export const CONCRETE_GRADES = ['C25', 'C30', 'C35', 'C40', 'C45', 'C50', 'C55', 'C60'] as const

export const CONCRETE_GRADE_OPTIONS = CONCRETE_GRADES.map(grade => ({
  label: grade,
  value: grade,
}))

// 钢筋等级
export const REBAR_GRADES = ['HRB400', 'HRB500', 'HRBF400', 'HRBF500'] as const

export const REBAR_GRADE_OPTIONS = REBAR_GRADES.map(grade => ({
  label: grade,
  value: grade,
}))

// 预应力钢材等级
export const PRESTRESS_STEEL_GRADES = {
  STRAND_1860: '钢绞线1860级',
  STRAND_1960: '钢绞线1960级',
} as const

export const PRESTRESS_STEEL_GRADE_OPTIONS = Object.entries(PRESTRESS_STEEL_GRADES).map(([key, value]) => ({
  label: value,
  value: key,
}))

// 预应力钢材规格
export const PRESTRESS_STEEL_SPECS = {
  'Φs15.2': 'Φs15.2',
  'Φs15.7': 'Φs15.7',
  'Φj21.6': 'Φj21.6',
} as const

export const PRESTRESS_STEEL_SPEC_OPTIONS = Object.entries(PRESTRESS_STEEL_SPECS).map(([key, value]) => ({
  label: value,
  value: key,
}))

// 结构钢等级
export const STRUCTURAL_STEEL_GRADES = ['Q345', 'Q370', 'Q420'] as const

export const STRUCTURAL_STEEL_GRADE_OPTIONS = STRUCTURAL_STEEL_GRADES.map(grade => ({
  label: grade,
  value: grade,
}))

// 荷载等级
export const LOAD_GRADES = {
  HIGHWAY_I: '公路-Ⅰ级',
  HIGHWAY_II: '公路-Ⅱ级',
  URBAN_A: '城-A级',
  URBAN_B: '城-B级',
} as const

export const LOAD_GRADE_OPTIONS = Object.entries(LOAD_GRADES).map(([key, value]) => ({
  label: value,
  value: key,
}))

// 地面粗糙度
export const TERRAIN_CATEGORIES = {
  A: 'A类 (近海/海岛/湖岸)',
  B: 'B类 (田野/乡村)',
  C: 'C类 (城市郊区)',
  D: 'D类 (城市中心)',
} as const

export const TERRAIN_CATEGORY_OPTIONS = Object.entries(TERRAIN_CATEGORIES).map(([key, value]) => ({
  label: value,
  value: key,
}))

// 抗震设防烈度
export const SEISMIC_INTENSITIES = ['6', '7', '8', '9'] as const

export const SEISMIC_INTENSITY_OPTIONS = SEISMIC_INTENSITIES.map(intensity => ({
  label: `${intensity}度`,
  value: intensity,
}))

// 场地类别
export const SITE_CATEGORIES = {
  I: 'Ⅰ类 (岩石)',
  II: 'Ⅱ类 (中硬土)',
  III: 'Ⅲ类 (中软土)',
  IV: 'Ⅳ类 (软弱土)',
} as const

export const SITE_CATEGORY_OPTIONS = Object.entries(SITE_CATEGORIES).map(([key, value]) => ({
  label: value,
  value: key,
}))

// 设计地震分组
export const SEISMIC_GROUPS = {
  FIRST: '第一组',
  SECOND: '第二组',
  THIRD: '第三组',
} as const

export const SEISMIC_GROUP_OPTIONS = Object.entries(SEISMIC_GROUPS).map(([key, value]) => ({
  label: value,
  value: key,
}))

// 环境类别
export const ENVIRONMENT_CATEGORIES = {
  I: 'Ⅰ类 (正常环境)',
  II: 'Ⅱ类 (冻融/海风)',
  III: 'Ⅲ类 (除冰盐/海水)',
  IV: 'Ⅳ类 (化工侵蚀)',
} as const

export const ENVIRONMENT_CATEGORY_OPTIONS = Object.entries(ENVIRONMENT_CATEGORIES).map(([key, value]) => ({
  label: value,
  value: key,
}))

// 航道等级
export const WATERWAY_GRADES = ['Ⅰ', 'Ⅱ', 'Ⅲ', 'Ⅳ', 'Ⅴ', 'Ⅵ', 'Ⅶ'] as const

export const WATERWAY_GRADE_OPTIONS = WATERWAY_GRADES.map(grade => ({
  label: `${grade}级`,
  value: grade,
}))

// 施工方法
export const CONSTRUCTION_METHODS = {
  CAST_IN_SITU: '支架现浇',
  CANTILEVER: '悬臂浇筑',
  PRECAST: '预制拼装',
  INCREMENTAL_LAUNCHING: '顶推法',
  ROTATION: '转体法',
} as const

export const CONSTRUCTION_METHOD_OPTIONS = Object.entries(CONSTRUCTION_METHODS).map(([key, value]) => ({
  label: value,
  value: key,
}))

// 设计使用年限
export const DESIGN_LIFE_OPTIONS = [
  { label: '50年', value: 50 },
  { label: '100年', value: 100 },
]

// 安全等级
export const SAFETY_GRADE_OPTIONS = [
  { label: '一级', value: 1 },
  { label: '二级', value: 2 },
  { label: '三级', value: 3 },
]

// 设计规范
export const DESIGN_CODES = {
  JTG_D60: '《公路桥涵设计通用规范》JTG D60-2015',
  JTG_3362: '《公路钢筋混凝土及预应力混凝土桥涵设计规范》JTG 3362-2018',
  CJJ_11: '《城市桥梁设计规范》CJJ 11-2011',
  TB_10002: '《铁路桥涵设计规范》TB 10002-2017',
  JTG_3360: '《公路桥梁抗风设计规范》JTG/T 3360-01-2018',
  JTG_2231: '《公路桥梁抗震设计规范》JTG/T 2231-01-2020',
} as const

export const DESIGN_CODE_OPTIONS = Object.entries(DESIGN_CODES).map(([key, value]) => ({
  label: value,
  value: key,
}))
