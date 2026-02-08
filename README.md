# beancount-make

从支付宝/蚂蚁花呗账单自动生成 [beancount](https://beancount.github.io/) 记账记录。

## 功能

- **智能分类**：读取已有 beancount 账本，学习 payee → 费用科目 的映射规则（精确匹配 + 模糊匹配）
- **CSV 导入**：解析支付宝导出的 CSV 交易记录，自动生成 beancount 条目
- **OCR 识别**：通过 OCR 读取花呗账单截图，提取交易信息并生成记账记录
- **灵活配置**：支持自定义账户名、默认科目、仅筛选花呗交易等

## 安装

```bash
pip install -e .
```

### OCR 引擎（可选）

如果需要使用 OCR 功能识别账单截图，需额外安装一种 OCR 引擎：

```bash
# 推荐：PaddleOCR（中文识别效果好）
pip install -e ".[ocr-paddle]"

# 或者：Tesseract（更轻量）
pip install -e ".[ocr-tesseract]"
sudo apt install tesseract-ocr tesseract-ocr-chi-sim
```

## 使用方法

### 1. 从支付宝 CSV 导入

从支付宝 App 导出交易记录 CSV 文件，然后运行：

```bash
# 基本用法：解析 CSV 并输出到终端
beancount-make alipay-csv alipay_record.csv

# 指定已有账本用于自动分类，输出到文件
beancount-make alipay-csv alipay_record.csv \
    --history main.beancount \
    --output output.bean

# 仅导入花呗支付的交易
beancount-make alipay-csv alipay_record.csv \
    --huabei-only \
    --history ~/accounting/main.beancount \
    -o huabei.bean

# 可加载多个历史文件
beancount-make alipay-csv bills.csv \
    -H 2023.beancount -H 2024.beancount \
    -o output.bean
```

### 2. 从账单截图 OCR 导入

对花呗账单页面截图，然后运行：

```bash
# 自动选择 OCR 引擎
beancount-make alipay-ocr bill_screenshot.png \
    --history main.beancount \
    -o output.bean

# 指定 PaddleOCR 引擎
beancount-make alipay-ocr bill.png --engine paddle

# 指定年份（账单只显示月/日时）
beancount-make alipay-ocr bill.png --year 2024
```

### 3. 查看学习到的规则

```bash
beancount-make learn main.beancount
```

输出示例：
```
Loaded 1523 transactions
Known payees: 86
Known narration keywords: 234

Top payee -> account mappings:
  美团外卖 -> Expenses:Food:Delivery (89x)
  淘宝 -> Expenses:Shopping:Online (45x)
  滴滴出行 -> Expenses:Transport:Taxi (32x)
  ...
```

## 支付宝 CSV 导出方法

1. 打开支付宝 App → 我的 → 账单
2. 点击右上角「...」→ 开具交易流水证明
3. 选择时间范围，申请后会发送 CSV 文件到邮箱
4. 下载 CSV 文件后即可使用本工具导入

## 生成的 beancount 格式

```beancount
2024-01-15 * "淘宝" "购买日用品"
  Expenses:Shopping:Online  99.00 CNY
  Liabilities:Alipay:Huabei

2024-01-16 * "美团外卖" "午餐"
  Expenses:Food:Delivery  25.50 CNY
  Liabilities:Alipay:Huabei
```

## 项目结构

```
beancount_make/
├── cli.py          # CLI 命令行入口
├── models.py       # 数据模型
├── history.py      # beancount 历史文件解析与规则学习
├── matcher.py      # 模糊匹配引擎（精确/子串/模糊）
├── alipay.py       # 支付宝 CSV 解析
├── ocr.py          # OCR 引擎封装与账单文本解析
└── generator.py    # beancount 条目生成
```
