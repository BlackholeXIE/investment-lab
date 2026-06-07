# ============================================================
# 半导体动量轮动 v1 — 阿勋 | 2026-06-04
# 数据: akshare.stock_zh_a_spot()
# ============================================================

import pandas as pd
import numpy as np
import akshare as ak
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# ─── 股票池 ───────────────────────────────────────────────
POOL = {
    'sh688012': '中微公司', 'sh688072': '拓荆科技', 'sz002371': '北方华创',
    'sh688361': '中科飞测', 'sh600584': '长电科技', 'sh688037': '芯源微',
    'sh688820': '盛合晶微', 'sh688808': '联讯仪器',
    'sh688041': '海光信息', 'sh688008': '澜起科技', 'sh688047': '龙芯中科',
    'sz300672': '国科微',   'sz300077': '国民技术',
    'sh601208': '东材科技', 'sz301217': '铜冠铜箔', 'sz301377': '鼎泰高科',
    'sz300476': '胜宏科技', 'sz002636': '金安国纪', 'sz002859': '洁美科技',
    'sh688807': '优迅股份', 'sh688809': '强一股份',
    'sh600667': '太极实业', 'sh600186': '莲花控股',
    'sh688048': '长光华芯', 'sz002916': '深南电路',
    'sh601869': '长飞光纤', 'sz300806': '斯迪克',
}

# 纯代码映射 (无前缀)
CODE_MAP = {k.replace('sh','').replace('sz',''): v for k, v in POOL.items()}

PORTFOLIO = {
    '300476': {'name': '胜宏科技', 'ratio': 94.3, 'cost': 299.13},
    '688361': {'name': '中科飞测', 'ratio': 25.9, 'cost': 205.65},
    '688048': {'name': '长光华芯', 'ratio': 14.3, 'cost': 392.43},
    '688820': {'name': '盛合晶微', 'ratio': 6.8,  'cost': 168.25},
    '002916': {'name': '深南电路', 'ratio': 3.6,  'cost': 424.79},
}

print('=' * 60)
print('  半导体动量轮动策略 v1')
print(f'  运行: {datetime.now().strftime("%Y-%m-%d %H:%M")}')
print('=' * 60)

# ─── 获取全市场行情 ─────────────────────────────────────
print('\n  获取行情中(约30秒,请稍候)...')
df_all = ak.stock_zh_a_spot()
print(f'  全市场 {len(df_all)} 支股票')

# ─── 筛选股票池 ──────────────────────────────────────────
df_pool = df_all[df_all['代码'].isin(list(POOL.keys()))].copy()
print(f'  池中获取 {len(df_pool)} 支')

# 类型转换
for col in ['最新价', '涨跌幅', '涨跌额', '成交量', '成交额']:
    df_pool[col] = pd.to_numeric(df_pool[col], errors='coerce')
df_all['最新价'] = pd.to_numeric(df_all['最新价'], errors='coerce')

# ─── 动量评分 ────────────────────────────────────────────
# 使用可用字段: 涨跌幅 + 成交额(替代量比)
df_pool['成交额排名'] = df_pool['成交额'].rank(pct=True)
df_pool['动量得分'] = (
    df_pool['涨跌幅'].rank(pct=True) * 0.6 +
    df_pool['成交额排名'] * 0.4
)

df_pool = df_pool.sort_values('动量得分', ascending=False).reset_index(drop=True)

# ─── 全池排名 ────────────────────────────────────────────
print('\n  股票池动量排名:')
print(f'  {"排名":>3}  {"代码":>6}  {"名称":<8}  {"最新价":>7}  {"涨跌幅":>7}  {"得分":>5}')
print('  ' + '-' * 50)
for i, (_, row) in enumerate(df_pool.iterrows()):
    code_short = row['代码'].replace('sh','').replace('sz','')
    print(f'  {i+1:>3}  {code_short:>6}  {row["名称"]:<8}  '
          f'{row["最新价"]:>7.2f}  {row["涨跌幅"]:>+6.2f}%  '
          f'{row["动量得分"]:>4.2f}')

# ─── 轮动建议 ────────────────────────────────────────────
top_n = min(5, len(df_pool))
selected = df_pool.head(top_n)
weight = round(100.0 / top_n, 1)

print(f'\n  轮动建仓 (前{top_n}名等权):')
print(f'  {"代码":>6}  {"名称":<8}  {"最新价":>6}  {"仓位":>5}')
print('  ' + '-' * 32)
for _, row in selected.iterrows():
    code_short = row['代码'].replace('sh','').replace('sz','')
    print(f'  {code_short:>6}  {row["名称"]:<8}  {row["最新价"]:>6.2f}  {weight:>4.1f}%')

# ─── 当前持仓诊断 ────────────────────────────────────────
print('\n' + '=' * 60)
print('  当前持仓诊断')
print('=' * 60)

# 今天的胜宏价格
shenghong = df_all[df_all['代码'] == 'sz300476']
if not shenghong.empty:
    print(f'  胜宏科技实时: {float(shenghong["最新价"].iloc[0]):.2f}')

for code, info in PORTFOLIO.items():
    # 构造带前缀的代码
    if code.startswith('6'):
        prefixed = 'sh' + code
    else:
        prefixed = 'sz' + code

    row = df_all[df_all['代码'] == prefixed]
    if row.empty:
        print(f'\n  [{code}] {info["name"]}: 未查到')
        continue

    curr_price = float(row['最新价'].iloc[0])
    chg_pct = float(row['涨跌幅'].iloc[0])
    cost = info['cost']
    pnl_pct = (curr_price - cost) / cost * 100

    if pnl_pct > 5: flag = 'OK'
    elif pnl_pct > -5: flag = '--'
    else: flag = '!!'

    print(f'\n  [{code}] {info["name"]}  持仓 {info["ratio"]:.1f}%')
    print(f'    成本 {cost:.2f} -> 现价 {curr_price:.2f}  ({chg_pct:+.2f}%)')
    print(f'    累计盈亏: {pnl_pct:+.2f}%  {flag}')

    if pnl_pct <= -10:
        print(f'    -> 止损触发! 建议平仓')
    elif pnl_pct >= 25:
        print(f'    -> 浮盈{pnl_pct:.1f}%, 考虑移动止盈')
    elif pnl_pct <= -5:
        print(f'    -> 亏损{pnl_pct:.1f}%, 接近止损线')

    if code == '300476' and info['ratio'] > 60:
        print(f'    -> 仓位{info["ratio"]:.1f}% 严重超重, 建议减仓!')

# ─── 集中度警告 ──────────────────────────────────────────
max_ratio = max(v['ratio'] for v in PORTFOLIO.values())
top_holding = [k for k, v in PORTFOLIO.items() if v['ratio'] == max_ratio][0]
top_name = PORTFOLIO[top_holding]['name']

print(f'\n  集中度警告')
print(f'  最大仓位: {top_name} {max_ratio:.1f}%')
if max_ratio > 60:
    print(f'  风险等级: 高 - 强烈建议分散配置')
else:
    print(f'  风险等级: 可控')

print('\n' + '=' * 60)
