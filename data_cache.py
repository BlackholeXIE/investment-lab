# -*- coding: utf-8 -*-
"""
本地数据缓存系统 — 东方财富妙想 API → 本地 CSV
用法:
  python data_cache.py update     # 今日行情快照 (27支)
  python data_cache.py history    # 拉历史日线 (补齐缓存)
  python data_cache.py rotation   # 轮动分析 (使用缓存数据)
  python data_cache.py status     # 查看缓存状态
"""
import sys, io, os, json, time, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

import pandas as pd
import numpy as np
import requests
from datetime import datetime
from pathlib import Path

API_KEY = "mkt_pRQn-Rh7PQUmiX_Xc6r23eYaB3pt2zobknRW3vNoO9s"
API_URL = "https://mkapi2.dfcfs.com/finskillshub/api/claw/query"
ZIXUAN_URL = "https://mkapi2.dfcfs.com/finskillshub/api/claw/self-select/get"
HEADERS = {"Content-Type": "application/json", "apikey": API_KEY}

DATA_DIR = Path(os.path.expanduser("~/.openclaw/workspace/data"))
DAILY_DIR = DATA_DIR / "daily"
HIST_DIR = DATA_DIR / "historical"
ROTATION_DIR = DATA_DIR / "rotation"
CACHE_META = DATA_DIR / "cache_meta.json"

POOL = {
    '688012': '中微公司', '688072': '拓荆科技', '002371': '北方华创',
    '688361': '中科飞测', '600584': '长电科技', '688037': '芯源微',
    '688820': '盛合晶微', '688808': '联讯仪器',
    '688041': '海光信息', '688008': '澜起科技', '688047': '龙芯中科',
    '300672': '国科微',   '300077': '国民技术',
    '601208': '东材科技', '301217': '铜冠铜箔', '301377': '鼎泰高科',
    '300476': '胜宏科技', '002636': '金安国纪', '002859': '洁美科技',
    '688807': '优迅股份', '688809': '强一股份',
    '600667': '太极实业', '600186': '莲花控股',
    '688048': '长光华芯', '002916': '深南电路',
    '601869': '长飞光纤', '300806': '斯迪克',
}

HOLDINGS = {
    '300476': {'name': '胜宏科技', 'ratio': 94.3, 'cost': 299.13},
    '688361': {'name': '中科飞测', 'ratio': 25.9, 'cost': 205.65},
    '688048': {'name': '长光华芯', 'ratio': 14.3, 'cost': 392.43},
    '688820': {'name': '盛合晶微', 'ratio': 6.8,  'cost': 168.25},
    '002916': {'name': '深南电路', 'ratio': 3.6,  'cost': 424.79},
}

def ensure_dirs():
    for d in [DAILY_DIR, HIST_DIR, ROTATION_DIR]:
        d.mkdir(parents=True, exist_ok=True)

def parse_price(val):
    if val is None: return None
    s = str(val).replace('元','').replace(',','').replace(' ','').strip()
    if s in ('-', '--', ''): return None
    try: return float(s)
    except: return None

# ═══ 1. 每日行情快照 ═══

def daily_update():
    ensure_dirs()
    today = datetime.now().strftime('%Y-%m-%d')
    filepath = DAILY_DIR / f'{today}.csv'
    print(f'[{today}] 获取实时行情...')

    try:
        resp = requests.post(ZIXUAN_URL, headers=HEADERS,
                             json={"query": "查询我的自选股列表"}, timeout=15)
        data = resp.json()

        items = data.get('data',{}).get('allResults',{}).get('result',{}).get('dataList',[])
        if not items:
            print(f'  数据为空, 检查接口响应')
            return False

        rows = []
        for s in items:
            code = str(s.get('SECURITY_CODE', ''))
            if not code or code not in POOL:
                continue

            amount_raw = str(s.get('010000_TRADING_VOLUMES<70>{'+today+'}', '0'))
            amount = float(amount_raw.replace('亿','').replace('万','')) if '亿' in amount_raw else float(amount_raw.replace('万',''))
            volume_raw = str(s.get('010000_VOLUME<70>{'+today+'}', '0'))
            volume = float(volume_raw.replace('亿','').replace('万','')) if '亿' in volume_raw else float(volume_raw.replace('万',''))

            rows.append({
                'code': code, 'name': POOL[code],
                'price': s.get('NEWEST_PRICE', 0),
                'pct_chg': s.get('CHG', 0),
                'volume': volume, 'amount': amount,
                'time': datetime.now().strftime('%H:%M'),
            })

        df = pd.DataFrame(rows)
        df.to_csv(filepath, index=False, encoding='utf-8-sig')
        print(f'  已保存: {filepath} ({len(rows)}支)')

        meta = read_meta()
        meta['last_daily'] = today
        meta['daily_count'] = meta.get('daily_count', 0) + 1
        write_meta(meta)
        return True
    except Exception as e:
        print(f'  错误: {e}')
        return False

# ═══ 2. 历史日线缓存 ═══

def update_history():
    ensure_dirs()
    SZ = [c for c in POOL if c.startswith('30') or c.startswith('00')]
    SH = [c for c in POOL if c.startswith('60') or c.startswith('68')]
    total = 0

    for label, codes in [('深交所', SZ), ('上交所', SH)]:
        for i in range(0, len(codes), 5):
            batch = codes[i:i+5]
            names = [POOL[c] for c in batch]
            q = '查询' + ','.join(names) + '近60日每日收盘价'
            print(f'  [{label}] {",".join(names)}...')
            time.sleep(2)

            try:
                resp = requests.post(API_URL, headers=HEADERS, json={"toolQuery": q}, timeout=30)
                result = resp.json()
                if not result.get('success'):
                    continue
                dto_list = result.get('data',{}).get('data',{}).get('searchDataResultDTO',{}).get('dataTableDTOList',[])
                for dto in dto_list:
                    table = dto.get('table', {})
                    hdrs = table.get('headName', [])
                    for code in batch:
                        name = POOL[code]
                        sk = None
                        for k in table:
                            if k not in ('headName','headNameSub') and name in str(k):
                                sk = k; break
                        if not sk: continue
                        vals = table.get(sk, [])
                        prices = [parse_price(v) for v in vals]
                        if len(prices) == len(hdrs) and any(p is not None for p in prices):
                            records = []
                            for j, ds in enumerate(hdrs):
                                m = re.search(r'(\d{4}-\d{2}-\d{2})', str(ds))
                                if m and prices[j] is not None:
                                    records.append({'date': m.group(1), 'close': prices[j]})
                            if records:
                                pd.DataFrame(records).sort_values('date').to_csv(
                                    HIST_DIR / f'{code}.csv', index=False, encoding='utf-8-sig')
                                total += 1
                                print(f'    v {name}: {len(records)}天')
            except Exception as e:
                print(f'    x {e}')

    meta = read_meta()
    meta['last_history_update'] = datetime.now().strftime('%Y-%m-%d')
    meta['history_count'] = total
    write_meta(meta)
    print(f'\n  历史缓存更新完成: {total}支')

# ═══ 3. 轮动分析 ═══

def load_hist(code):
    f = HIST_DIR / f'{code}.csv'
    if not f.exists(): return None
    df = pd.read_csv(f, encoding='utf-8-sig')
    df['date'] = pd.to_datetime(df['date'])
    return df.sort_values('date').reset_index(drop=True)

def load_snapshot():
    files = sorted(DAILY_DIR.glob('*.csv'), reverse=True)
    if not files: return None
    return pd.read_csv(files[0], encoding='utf-8-sig')

def rotation_analysis():
    print(f'\n{"="*60}')
    print(f'  轮动分析 ({datetime.now().strftime("%Y-%m-%d %H:%M")})')
    print(f'  ─── 本地缓存数据 ───')
    print(f'{"="*60}')

    all_data = {}
    for c in POOL:
        df = load_hist(c)
        if df is not None and len(df) > 5: all_data[c] = df

    snap = load_snapshot()
    spot = {}
    if snap is not None:
        for _, r in snap.iterrows(): spot[str(r['code'])] = r['price']

    print(f'\n  缓存命中: {len(all_data)}/{len(POOL)}')
    if not all_data: print('  无缓存, 请先运行: python data_cache.py history'); return

    rr = []
    for code, df in all_data.items():
        name = POOL[code]; df = df.sort_values('date').reset_index(drop=True); n = len(df)
        if n < 5: continue
        price = float(spot.get(code, df['close'].iloc[-1]))
        mom = {}
        for d, l in [(5,'5d'),(10,'10d'),(20,'20d'),(30,'30d'),(60,'60d')]:
            if n >= d: mom[l] = (price / df['close'].iloc[-d] - 1) * 100
        dd = (df['close'].iloc[-min(n,60):] / df['close'].iloc[-min(n,60):].cummax() - 1).min() * 100 if n >= 20 else 0
        sc = sum((mom.get(k,0) or 0)*w for k,w in [('5d',0.35),('10d',0.25),('20d',0.20),('30d',0.12),('60d',0.08)])
        if dd < -15: sc *= 0.85
        rr.append({'code':code,'name':name,'price':price,'holding':'*' if code in HOLDINGS else '',
                   'm5':mom.get('5d'),'m20':mom.get('20d'),'score':round(sc,2),'max_dd':round(dd,2)})

    df_r = pd.DataFrame(rr).sort_values('score', ascending=False).reset_index(drop=True)
    df_r['rank'] = range(1, len(df_r)+1)
    def f(v): return f'{v:+.1f}%' if v is not None else 'N/A'

    print(f'\n  排 {"代码":>7} {"名称":<7} {"最新价":>8} {"5日":>8} {"20日":>8} {"得分":>7} {"回撤":>8}')
    print('  ' + '-'*65)
    for _, r in df_r.iterrows():
        print(f'  {r["rank"]:>2} {r["code"]:>7} {r["name"]:<6}{r["holding"]} {r["price"]:>8.2f} {f(r["m5"]):>8} {f(r["m20"]):>8} {r["score"]:>+7.1f} {r["max_dd"]:>+7.1f}%')

    print(f'\n  >> 第一梯队 (买入):')
    for _, r in df_r.head(5).iterrows():
        print(f'    {r["name"]}({r["code"]}) 得分{r["score"]:+.1f}')
    print(f'\n  >> 弱势 (减仓/回避):')
    for _, r in df_r.tail(8).iterrows():
        t = ' [持有]' if r['holding'] else ''
        print(f'    {r["name"]}({r["code"]}) 得分{r["score"]:+.1f} 回撤{r["max_dd"]:.1f}%{t}')
    print(f'\n  >> 持仓:')
    for c, info in HOLDINGS.items():
        r = df_r[df_r['code']==c]
        if r.empty: print(f'    {info["name"]}: 无数据'); continue
        r = r.iloc[0]
        pl = (r['price']/info['cost']-1)*100
        print(f'    {info["name"]} 盈亏{pl:+.1f}% | 排名{r["rank"]}/{len(df_r)} | 得分{r["score"]:+.1f}')

    out = ROTATION_DIR / f'rotation_{datetime.now().strftime("%Y%m%d_%H%M")}.csv'
    df_r.to_csv(out, index=False, encoding='utf-8-sig')
    print(f'\n  已保存: {out}')

# ═══ 4. 元数据 ═══

def read_meta():
    if CACHE_META.exists():
        with open(CACHE_META, encoding='utf-8') as f: return json.load(f)
    return {'daily_count': 0}

def write_meta(m):
    CACHE_META.parent.mkdir(parents=True, exist_ok=True)
    with open(CACHE_META, 'w', encoding='utf-8') as f: json.dump(m, f, ensure_ascii=False, indent=2)

def show_status():
    ensure_dirs(); meta = read_meta()
    daily = sorted(DAILY_DIR.glob('*.csv'), reverse=True)
    hist = list(HIST_DIR.glob('*.csv'))
    print(f'\n{"="*60}\n  数据缓存状态\n{"="*60}')
    print(f'\n  每日快照: {len(daily)} 天')
    for f in daily[:5]:
        df = pd.read_csv(f, encoding='utf-8-sig')
        print(f'    {f.stem}: {len(df)}支')
    print(f'\n  历史日线: {len(hist)}支')
    for f in sorted(hist):
        df = pd.read_csv(f, encoding='utf-8-sig')
        name = POOL.get(f.stem, '?')
        print(f'    {name}({f.stem}): {len(df)}天')
    print(f'\n  上次每日更新: {meta.get("last_daily","从未")}')
    print(f'  上次历史更新: {meta.get("last_history_update","从未")}')

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(0)
    cmd = sys.argv[1]
    if cmd == 'update': daily_update()
    elif cmd == 'history': update_history()
    elif cmd == 'rotation': rotation_analysis()
    elif cmd == 'status': show_status()
    else: print(f'未知: {cmd}')
