# 🚀 快速开始指南

## 📋 系统要求

- **Node.js**: 16.x 或更高版本 ([下载](https://nodejs.org))
- **Python**: 3.9 或更高版本 ([下载](https://www.python.org))
- **浏览器**: Chrome、Edge、Firefox 最新版

## ⚡ 一键启动

### 方式1：使用启动脚本（推荐）

#### Windows 用户
```bash
# 启动后端（终端1）
start-backend.bat

# 启动前端（终端2）
start-frontend.bat
```

然后访问: http://localhost:3000

---

### 方式2：手动启动

#### 1️⃣ 启动后端服务
```bash
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

后端运行在: http://localhost:8000
API文档: http://localhost:8000/docs

#### 2️⃣ 启动前端应用
```bash
cd frontend
npm install
npm run dev
```

前端运行在: http://localhost:3000

---

## 📊 功能测试

### 测试后端逻辑
```bash
cd backend
python smoke_test.py
```

应该看到类似输出：
```
✓ AI桥型推荐 —— 共 4 个方案
✓ 静力分析 —— 最大弯矩 180000.0 kN·m
✓ 承载力验算 —— 全部合格 ✓
✓ 抗风分析 —— 通过 ✓
✓ 抗震分析 —— 通过 ✓
```

### 测试前端界面
1. 访问 http://localhost:3000
2. 填写项目信息（项目名称、位置）
3. 依次填写各步骤参数
4. 点击"开始智能设计"

---

## 🎯 核心功能演示

### 1. 参数输入
系统提供6步向导式输入：
- **项目信息**: 名称、位置、设计单位
- **桥梁基本参数**: 跨径、桥型、截面尺寸
- **材料参数**: 混凝土、钢筋、预应力
- **荷载参数**: 汽车、风、地震等
- **设计要求**: 规范、使用年限、经济约束
- **参数确认**: 汇总预览并启动设计

### 2. AI推荐桥型
输入跨径和基本参数后，AI会推荐3-5种适合的桥型方案，并给出：
- 综合得分（经济性、适用性、施工难度）
- 优缺点对比
- 预估造价
- 施工难度评级

### 3. 结构分析
系统执行完整的结构计算：
- **静力分析**: 恒载、活载、温度效应
- **承载力验算**: 抗弯、抗剪、抗扭、裂缝、挠度
- **抗风分析**: 静力抗风、颤振、涡振、抖振
- **抗震分析**: 反应谱法、时程分析
- **动力特性**: 自振频率、振型分析

---

## 🛠️ 常见问题

### Q1: 后端启动失败，提示模块未找到？
**A:** 确保安装了所有依赖：
```bash
cd backend
pip install -r requirements.txt
```

### Q2: 前端启动失败，npm install报错？
**A:** 尝试清除缓存重新安装：
```bash
cd frontend
rm -rf node_modules package-lock.json
npm install
```

### Q3: 访问 http://localhost:3000 显示无法连接？
**A:** 检查：
1. 前端是否成功启动（终端没有错误）
2. 端口3000是否被占用
3. 防火墙是否阻止了连接

### Q4: API调用失败，前端报CORS错误？
**A:** 确保后端运行在8000端口，前端会自动代理到后端

---

## 📂 项目结构

```
bridge-ai-designer/
├── frontend/              # React前端
│   ├── src/
│   │   ├── components/    # UI组件
│   │   │   ├── InputForm/ # 参数输入表单
│   │   │   ├── Analysis/  # 分析结果展示
│   │   │   └── Visualization/ # 3D可视化
│   │   ├── pages/         # 页面
│   │   ├── services/      # API服务
│   │   ├── constants/     # 常量定义
│   │   └── types/         # TypeScript类型
│   └── package.json
│
├── backend/               # FastAPI后端
│   ├── app/
│   │   ├── api/          # API路由
│   │   ├── models/       # 数据模型
│   │   ├── services/     # 业务逻辑
│   │   │   ├── analysis/     # 结构分析
│   │   │   ├── ai/           # AI推荐
│   │   │   └── optimization/ # 优化算法
│   │   └── data/         # 规范数据
│   └── requirements.txt
│
├── start-frontend.bat     # 前端启动脚本
├── start-backend.bat      # 后端启动脚本
└── README.md             # 项目说明
```

---

## 🎓 使用示例

### 示例1: 50米简支梁桥设计

**输入参数：**
- 跨径：50m
- 桥面宽度：12m（双车道）
- 主梁混凝土：C50
- 荷载等级：公路-Ⅰ级
- 抗震设防：7度

**预期输出：**
- AI推荐：连续梁桥（得分92.3）
- 预估造价：约1500万元
- 承载力验算：全部通过
- 安全储备：20%+

### 示例2: 120米连续梁桥设计

**输入参数：**
- 跨径布置：30+60+30m
- 桥面宽度：14.5m（四车道）
- 预应力钢绞线：1860级 Φs15.2
- 基本风速：28m/s
- 抗震设防：8度

**预期输出：**
- AI推荐：预应力混凝土连续梁桥
- 预估造价：约3600万元
- 颤振临界风速：60.4m/s（安全系数2.16）
- 地震响应：满足8度设防要求

---

## 📞 技术支持

如有问题，请查阅：
- **API文档**: http://localhost:8000/docs
- **项目README**: 查看完整功能说明

---

## 📝 开发说明

### 添加新的分析模块
1. 在 `backend/app/services/analysis/` 创建新模块
2. 在 `backend/app/api/analysis.py` 注册API端点
3. 在前端 `src/components/Analysis/` 创建结果展示组件

### 修改参数选项
编辑 `frontend/src/constants/options.ts`

### 自定义规范参数
编辑 `backend/app/data/standards/`（需创建）

---

## 🎉 下一步

✅ **当前已完成**：
- 完整的参数输入界面（6步向导）
- AI桥型推荐引擎
- 静力分析 + 承载力验算
- 抗风分析（静力+动力）
- 抗震分析（反应谱+时程）
- 动力特性分析

🚧 **后续可扩展**：
- 3D桥梁模型实时预览
- 施工过程动画仿真
- 参数优化算法
- 报告自动生成（PDF/Word）
- BIM模型导出
- 多用户协作功能

---

**祝你使用愉快！🌉**
