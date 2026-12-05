"""raw-<brand>.json を正規化して site/data.js を作る。

- 素材表記(「本体: 53% 綿, 30% ポリエステル / リブ部分: ...」)を分解し、本体素材を [{n, p}] にする
- 「指定外繊維( ポリエステル )」のようにかっこ内に実体があれば、そちらで数える
- 解析できなかった表記は data/parse-misses.txt に書き出す(人が見て辞書を足す)
使い方: py -I scraper/build_data.py
"""
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "site", "data.js")

ALIASES = {
    "コットン": "綿", "綿": "綿", "オーガニックコットン": "綿",
    "麻": "麻", "亜麻": "麻", "リネン": "麻", "苧麻": "麻", "ラミー": "麻",
    "毛": "毛", "ウール": "毛", "毛(ウール)": "毛", "羊毛": "毛", "メリノウール": "毛", "ヤク": "毛", "アルパカ": "毛", "モヘヤ": "毛", "アンゴラ": "毛",
    "カシミヤ": "カシミヤ", "カシミア": "カシミヤ", "毛(カシミヤ)": "カシミヤ",
    "絹": "絹", "シルク": "絹",
    "レーヨン": "レーヨン", "ビスコース": "レーヨン",
    "リヨセル": "リヨセル", "テンセル™リヨセル": "リヨセル", "テンセル": "リヨセル", "テンセル™": "リヨセル", "リヨセル(テンセル™)": "リヨセル",
    "モダール": "モダール", "テンセル™モダール": "モダール",
    "キュプラ": "キュプラ", "アセテート": "アセテート", "トリアセテート": "アセテート",
    "ポリエステル": "ポリエステル", "再生ポリエステル": "ポリエステル", "リサイクルポリエステル": "ポリエステル",
    "ナイロン": "ナイロン", "ポリアミド": "ナイロン",
    "アクリル": "アクリル", "アクリル系": "アクリル", "モダクリル": "アクリル",
    "ポリウレタン": "ポリウレタン", "エラスタン": "ポリウレタン",
    "ポリプロピレン": "ポリプロピレン",
    "指定外繊維": "指定外繊維",
    "ダウン": "ダウン", "フェザー": "フェザー",
    "再生繊維(セルロース)": "レーヨン", "再生繊維": "レーヨン",
}
MAIN_LABELS = ("本体", "表地", "表側", "身生地", "身頃", "前身頃", "本体部分", "ボディ")
TOP_LABELS = ("表地", "裏地", "表側", "裏側", "リブ", "ポケット", "脇ポケット", "内ポケット", "胸ポケット", "別布", "衿", "袖口", "フード縁")
FILL_LABELS = ("中わた", "詰め物", "充てん", "中綿")
NOT_CLOTHES = re.compile(r"バッグ|スニーカー|サンダル|ブーツ|パンプス|ローファー|収納|傘|サングラス|ブランケット$|毛布|^チャーム\(|リング\d+P|(?<!ルーム)シューズ")
# 機能・シリーズとして見せないタグ(素材名の言い換え・分類用)
TAG_SKIP = {"合繊", "コットン", "コットン混", "織布", "ラウンジその他", "ルームウェアその他", "天然素材ショーツ", "ウール",
            "アクリル", "機能性素材", "スウェット", "デニム", "デニムジーンズ", "その他", "ポリエステル", "布帛", "合成皮革",
            "綿", "レーヨン", "ナイロン"}
GENDER = {"MEN": "メンズ", "WOMEN": "ウィメンズ", "UNISEX": "ユニセックス", "KIDS": "キッズ", "BABY": "ベビー"}
misses = []

# カテゴリ: 公式の分類名(breadcrumbs)と商品名から、ブランド共通の分類に寄せる。上から順に判定
CATEGORY_RULES = [
    ("ルームウェア", ("ルームウェア", "パジャマ", "ラウンジ", "ルームシューズ")),
    ("インナー・肌着", ("インナー", "肌着", "ブラ", "ショーツ(下着)", "ボクサー", "トランクス", "ブリーフ", "キャミソール", "タンクトップ")),
    ("ソックス・小物", ("ソックス", "靴下", "タイツ", "レギンス", "ストッキング", "グローブ", "手袋", "マフラー", "ストール", "帽子", "キャップ", "ビーニー")),
    ("アウター", ("ダウン", "コート", "ジャケット", "ブルゾン", "アウター", "パフテック", "ベスト", "ジレ", "パーカー(アウター)")),
    ("スカート・ワンピース", ("ワンピース", "スカート", "ドレス", "サロペット", "オールインワン")),
    ("パンツ", ("パンツ", "ジーンズ", "デニム", "ショートパンツ", "ショーツ", "スラックス", "チノ", "ジョガー", "スウェットパンツ")),
    ("フリース", ("フリース",)),
    ("スウェット・パーカ", ("スウェット", "パーカ", "フーディ")),
    ("ニット・カーディガン", ("ニット", "セーター", "カーディガン")),
    ("シャツ・ブラウス", ("ブラウス", "シャツ")),
    ("Tシャツ・カットソー", ("Tシャツ", "カットソー", "ポロシャツ", "T")),
]


# 商品名にはっきり書いてある形の名前は公式の分類より優先する(例: 「スウェットバギーパンツ」はパンツ)
NAME_FIRST = [
    ("スカート・ワンピース", r"スカート|(?<!レ)スコート|ワンピース|サロペット"),
    ("ソックス・小物", r"グローブ|手袋|マフラー|ストール|ソックス|靴下|タイツ|ビーニー|キャップ|ハット"),
    ("ルームウェア", r"パジャマ|ラウンジセット|ルームウェア"),
    ("アウター", r"(?<!ス)コート|ブルゾン|ダウンジャケット|ダウンベスト|ダウンパーカ|ジャケット(?!ワンピース)"),
    ("パンツ", r"パンツ|ジーンズ|ジョガー|スラックス|チノ"),
    ("ニット・カーディガン", r"カーディガン|セーター"),
]


def classify(detail, name, fallback):
    for cat, pat in NAME_FIRST:
        if re.search(pat, name):
            return cat
    bc = (detail or {}).get("breadcrumbs") or {}
    texts = [(bc.get("subcategory") or {}).get("locale", ""), (bc.get("category") or {}).get("locale", ""), name]
    for text in texts:
        if not text:
            continue
        for cat, words in CATEGORY_RULES:
            for w in words:
                if w == "T":
                    if re.search(r"T(シャツ)?$|Tシャツ|ティー", text):
                        return cat
                    continue
                if w == "シャツ" and re.search(r"Tシャツ|ポロシャツ|スウェットシャツ", text) and "ブラウス" not in text:
                    continue
                if w == "ブラ" and not re.search(r"ブラ(?!ウス)", text):
                    continue
                if w == "ドレス" and "ドレスシャツ" in text:
                    continue
                if w == "ダウン" and "ボタンダウン" in text and "ダウン" not in text.replace("ボタンダウン", ""):
                    continue
                if w in text:
                    return cat
    return fallback


def norm_name(raw):
    s = raw.strip().replace("（", "(").replace("）", ")").replace(" ", "").replace("　", "")
    m = re.match(r"^(.+?)\((.+?)\)$", s)
    if m:
        outer, inner = m.group(1), m.group(2)
        if outer == "指定外繊維" or outer not in ALIASES:
            if inner in ALIASES:
                return ALIASES[inner]
        s = outer
    if s in ALIASES:
        return ALIASES[s]
    for k in sorted(ALIASES, key=len, reverse=True):  # 「再生ポリエステル繊維」なども拾う
        if k in s:
            return ALIASES[k]
    return None


def parse_items(text):
    out = []
    for part in re.split(r"[,、，・]", text):
        part = part.strip(" 　/")
        if not part:
            continue
        m = re.match(r"^(\d+(?:\.\d+)?)\s*%\s*(.+)$", part)
        if m:
            pct, name = float(m.group(1)), m.group(2)
        else:
            m = re.match(r"^(.+?)\s*(\d+(?:\.\d+)?)\s*%$", part)
            if not m:
                continue
            name, pct = m.group(1), float(m.group(2))
        n = norm_name(name)
        if n is None:
            misses.append(name)
            n = "その他"
        out.append([n, pct])
    merged = {}
    for n, pct in out:
        merged[n] = merged.get(n, 0) + pct
    return [{"n": n, "p": round(pct)} for n, pct in sorted(merged.items(), key=lambda x: -x[1])]


LABEL_RE = re.compile(r"([^\s:,、，・/%\d\[\]]{1,20})\s*:")  # 「刺繍糸(柄部分):」のようにかっこを含む見出しも拾う


def parse_composition(comp):
    """戻り値: (本体素材, 中わた素材, 部位一覧)
    対応する表記の例:
      ユニクロ: 「本体: 53% 綿, 30% ポリエステル ( 30% リサイクル…を使用 )/ リブ部分: 73% 綿, 27% …」
      GU:       「[02LIGHT GRAY]本体:綿95%・レーヨン5%,リブ部分:綿76%・… または …」
    """
    if not comp:
        return [], [], []
    import unicodedata
    t = unicodedata.normalize("NFKC", comp).replace("<br>", "\n")
    # 「[表地]」「[中わた]」のような部位の見出しは「表地:」に直す(色の見出しは英数字を含むので残る)
    t = re.sub(r"\[([^\]\dA-Za-z,]{1,8})\]", r"\1:", t)
    # GU の「(表側)ポリエステル100%」「(ボーダー)ポリエステル75%」のような、区切りの直後のかっこ見出しも「表側:」に直す
    # (「指定外繊維( ポリエステル )」のように素材名の後ろのかっこは対象外)
    t = re.sub(r"(^|[,:\n])\s*\(([^()%\d]{1,10})\)", r"\1\2:", t)
    # 色ごとに組成が違う表記は最初の色の分だけ使う
    chunks = [c for c in re.split(r"\[[^\]]*\]", t) if re.search(r"\d\s*%", c)]
    t = chunks[0] if chunks else t
    t = re.split(r"または|のうちどちらか", t)[0]
    # 「以下どちらかの組成」で候補が行ごとに並ぶ表記は最初の候補だけ使う
    lines = [re.sub(r"^\s*\d{5,}(?:\s*,\s*\d{5,})*\s*:\s*", "", ln) for ln in t.split("\n") if re.search(r"\d\s*%", ln)]
    t = lines[0] if lines else t
    # 「(リサイクル…を100%使用)」のような注記を除く(入れ子なし前提で2回)
    for _ in range(2):
        t = re.sub(r"\([^()]*(?:%|使用|繊維)[^()]*\)", "", t)
    marks = list(LABEL_RE.finditer(t))
    raw_segs = []
    if not marks:
        raw_segs.append(("", t))
    else:
        if marks[0].start() > 0 and re.search(r"\d\s*%", t[: marks[0].start()]):
            raw_segs.append(("", t[: marks[0].start()]))
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(t)
            raw_segs.append((m.group(1), t[m.end():end]))
    # 「中わた: 本体: 90% ダウン」のように中身のない見出しは、次の見出しの親として引き継ぐ。
    # 親は「表地」「裏地」など最上位の見出しが出てくるまで続く
    segs, parent = [], ""
    for label, body in raw_segs:
        if label and any(label.startswith(k) for k in TOP_LABELS):
            parent = ""
        items = parse_items(body)
        full = f"{parent}/{label}" if parent and label else label
        if items:
            segs.append({"label": full, "items": items})
        elif label and not re.search(r"\d\s*%", body):
            parent = full
    if not segs:
        return [], [], []
    is_fill = lambda x: any(k in x["label"] for k in FILL_LABELS)  # noqa: E731
    main = next((x for x in segs if not is_fill(x) and x["label"].split("/")[0] in MAIN_LABELS), None) \
        or next((x for x in segs if not is_fill(x)), segs[0])
    fill = next((x for x in segs if is_fill(x)), None)
    return main["items"], (fill["items"] if fill else []), segs


DRYER_NG = re.compile(r"乾燥機[^。]{0,12}(避け|不可|禁止|使用しない|お控え)|タンブル?ラ?ー?乾燥[^。]{0,6}(禁止|不可|避け)")
DRYER_OK = re.compile(r"(乾燥機|タンブル?ラ?ー?乾燥)[^。]{0,6}(可|使用できます|使えます|OK)(?!能性)")


def parse_care(wash_raw, care_text):
    """洗濯表示を項目ごとに分ける。公式の表示に書かれていないものは None(=表示なし)にする。
    machine: "可" / "ネット" / "不可"  hand: True/False  dryer: "可" / "不可"  dry: "可" / "のみ" / "不可"
    """
    w = wash_raw or ""
    t = re.sub(r"<[^>]+>", " ", care_text or "")
    tokens = [x.split("]")[-1].strip() for x in re.split(r"[,、]", w)]  # 「[30 NATURAL] 洗濯機可」→ 色ラベルを外す
    tokens = [x for x in tokens if x]
    c = {"machine": None, "hand": False, "dryer": None, "dry": None}
    for x in tokens:
        if x.startswith("洗濯機"):
            c["machine"] = "不可" if "不可" in x else ("ネット" if "ネット" in x else "可")
        elif x.startswith("手洗い"):
            c["hand"] = "不可" not in x
        elif x in ("水洗い不可", "家庭での洗濯禁止", "家庭での洗濯不可"):
            c["machine"], c["hand"] = "不可", False
        elif x.startswith("乾燥機"):
            c["dryer"] = "不可" if "不可" in x else "可"
        elif x.startswith("ドライクリーニング"):
            c["dry"] = "不可" if "不可" in x else ("のみ" if x == "ドライクリーニング" or "のみ" in x else "可")
    if c["dry"] == "のみ":  # GU「ドライクリーニング」= 水洗い不可
        c["machine"], c["hand"] = "不可", False
    if c["machine"] is None and c["hand"]:
        c["machine"] = "不可"  # 手洗いのみ
    if c["machine"] == "可" and re.search(r"(洗濯|ランドリー)ネット", t):
        c["machine"] = "ネット"
    # 乾燥機は注意書きの文からも読む(GU は一覧の表示に乾燥機の項目が無い)
    if c["dryer"] is None:
        if DRYER_NG.search(t):
            c["dryer"] = "不可"
        elif DRYER_OK.search(t):
            c["dryer"] = "可"
    if c["machine"] == "不可" and not c["hand"]:
        c["dryer"] = c["dryer"] or "不可"  # 水洗いできない服は乾燥機も使わない
    return c


WM_FILE = os.path.join(ROOT, "scraper", "workman-items.json")
# ワークマンの公式分類のうち服でないもの(靴・道具・小物など)。収集結果の分類一覧を見て決めた
WM_NOT_CLOTHES = re.compile(r"靴|シューズ|ブーツ|サンダル|長靴|スニーカー|サポーター|バッグ|リュック|ポーチ|ケース|用品|工具|道具|テント|チェア|テーブル|"
                            r"寝袋|シュラフ|マット|ボトル|クッカー|ライト|ランタン|ベルト|膝当て|ヘルメット|メガネ|ゴーグル|マスク|傘|カバー|インソール|"
                            r"中敷|ソール|紐|雑貨|ケア|洗剤|スプレー|ファン|バッテリー|ヒーター|クッション|寝具|毛布|シート|タオル")
# 作業用の手袋・エプロン・使い捨て品なども比べる対象にしない
WM_NOT_CLOTHES_EXTRA = re.compile(r"背抜き|スベリ止め|合皮|PU手袋|耐油|ゴム手袋|使い捨て|耐切創|軍手|革手袋|エプロン|不織布|つなぎ|墜落|安全帯|反射ベスト|誘導灯|食品白衣|食品加工")
# 公式分類から決めるもの(下着は「パンツ」の語に引っ張られないよう先に決める)
WM_CAT_FIRST = [("インナー・肌着", r"ボクサーパンツ|トランクス|ショーツ|インナートップス|コンプレッション|カップ付きインナー|ブラジャー")]
WM_CAT_FALLBACK = [("アウター", r"レイン|ヤッケ|防水防寒")]
WM_GENDER = [("キッズ", r"キッズ|ジュニア|子供|こども"), ("ウィメンズ", r"レディース|ウィメンズ|女性|WOMEN|WOMAN"), ("メンズ", r"メンズ|MEN'?S|紳士")]


def wm_care_tokens(icons):
    """ワークマンの洗濯表示アイコンの名前を、ユニクロ式の語(parse_care が読む形)に直す"""
    out = []
    for a in icons:
        a = a.replace("　", " ")
        if a.startswith("洗濯機可能"):
            out.append("洗濯機可")
        elif a.startswith("手洗い"):
            out.append("手洗い可")
        elif "家庭" in a and "禁止" in a or a.startswith("洗濯処理禁止"):
            out.append("家庭での洗濯不可")
        elif "タンブル乾燥" in a:  # 例: 「低い温度でタンブル乾燥可能(排気温度上限60℃)」
            out.append("乾燥機不可" if "禁止" in a else "乾燥機可")
        elif "ドライクリーニング" in a:  # 例: 「石油系溶剤による弱いドライクリーニング可能」
            out.append("ドライクリーニング不可" if "禁止" in a else "ドライクリーニング可")
    return out


def wm_comp(text):
    """「本体(チャコール):綿75%・ポリエステル25%」のような行を GU 式の1行にする。色ごとの表記は最初の色だけ使う"""
    text = (text or "").replace("％", "%")
    lines = [re.sub(r"\s*※.*$", "", ln) for ln in text.split("\n") if "%" in ln and not ln.lstrip().startswith("※")]
    out, seen = [], set()
    for ln in lines:
        ln = re.sub(r"%\s*[(（][^)）]*[)）]", "%", ln)  # 「ナイロン80%(CORDURA®)」
        ln = re.sub(r"\s*(\d+)\s*%\s+(?=\S)", r"\1%・", ln)  # 「ポリエステル 95% ポリウレタン 5%」
        ln = re.sub(r"^\s*([^:：(（]{1,12})[(（][^)）]*[)）]\s*([:：])", r"\1\2", ln)  # 見出しの色名を外す
        label = re.split(r"[:：]", ln)[0] if re.search(r"[:：]", ln) else ""
        if label in seen:  # 2色目以降の同じ部位は使わない
            continue
        seen.add(label)
        out.append(ln)
    return ",".join(out)


def load_workman():
    if not os.path.exists(WM_FILE):
        return None
    raw = json.load(open(WM_FILE, encoding="utf-8"))
    out = []
    for it in raw["items"]:
        name, cat = it.get("name", ""), it.get("category", "")
        if not it.get("price") or WM_NOT_CLOTHES.search(cat) or WM_NOT_CLOTHES_EXTRA.search(cat + " " + name) or NOT_CLOTHES.search(name):
            continue
        comp = wm_comp(it.get("matText"))
        mats, fill, segs = parse_composition(comp)
        if not mats or abs(sum(m["p"] for m in mats) - 100) > 1:  # 混率が無い・合計が100%にならない商品は比べられないので載せない
            continue
        tokens = wm_care_tokens(it.get("wash") or [])
        notes = "\n".join(ln for ln in (it.get("matText") or "").split("\n") if ln.lstrip().startswith("※"))
        care = parse_care(", ".join(tokens), notes)
        g = next((gg for gg, pat in WM_GENDER if re.search(pat, name + " " + cat)), "")
        cat_site = (next((c for c, pat in WM_CAT_FIRST if re.search(pat, cat)), "")
                    or ("インナー・肌着" if re.search(r"インナー(?!ダウン|ベスト|ジャケット|フリース)", name) else "")
                    or classify({"breadcrumbs": {"subcategory": {"locale": cat}}}, name, "")
                    or next((c for c, pat in WM_CAT_FALLBACK if re.search(pat, cat)), ""))
        if not cat_site:
            continue
        out.append({
            "id": f"workman-{it['key']}", "b": "workman", "n": name, "g": g, "cat": cat_site,
            "tags": sorted(set(it.get("func") or [])), "p": int(it["price"]), "bp": int(it["price"]),
            "img": None, "imgs": {}, "url": it["url"],
            "col": [], "sz": [],  # 色・サイズは1ページ分しか読まないので全部は分からない。不完全な一覧は出さない
            "r": None, "rc": 0, "mat": mats, "fill": fill, "parts": segs, "comp": comp,
            "alt": len(re.findall(r"本体", it.get("matText") or "")) > 1,
            "wash": "、".join(a.replace("　", " ") for a in it.get("wash") or []),
            "pf": [],  # sale_fg の意味は未確認なので値下げとは表示しない
            "machine": care["machine"] in ("可", "ネット"), "hand": care["hand"], "care": care,
        })
    return raw.get("fetchedAt", ""), out


def main():
    src =sys.argv[sys.argv.index("--src") + 1] if "--src" in sys.argv else DATA  # 例: --src data/next
    products, meta = [], {}
    for fn in sorted(os.listdir(src)):
        if not (fn.startswith("raw-") and fn.endswith(".json")):
            continue
        raw = json.load(open(os.path.join(src, fn), encoding="utf-8"))
        brand, host = raw["brand"], raw["host"]
        meta[brand] = {"fetchedAt": raw["fetchedAt"], "count": 0}
        for rec in raw["items"]:
            it, d = rec["list"], rec.get("detail")
            if not d:  # 詳細(素材・洗濯表示)が取れていない商品は載せない
                continue
            pid, pg = it["productId"], it.get("priceGroup", "00")
            prices = it.get("prices") or {}
            base = (prices.get("base") or {}).get("value")
            promo = (prices.get("promo") or {}).get("value") or base
            if promo is None:
                continue
            if NOT_CLOTHES.search(it.get("name", "")):  # 服以外(バッグ・靴・収納)は載せない
                continue
            imgs = (it.get("images") or {}).get("main") or {}
            rep = it.get("representativeColorDisplayCode")
            img = (imgs.get(rep) or next(iter(imgs.values()), {})).get("image") if imgs else None
            hexmap = rec.get("hex") or raw.get("hex") or {}
            colors = []
            for c in it.get("colors") or []:
                colors.append([c.get("name", ""), hexmap.get(c.get("code")) or "#cccccc", c.get("displayCode"), c.get("filterCode") or ""])
            mats, fill, segs = parse_composition(d.get("composition"))
            wash = (d.get("washingInformation") or "").replace(",", ", ").replace(",  ", ", ")
            # GU は「洗濯機」「手洗い」「ドライクリーニング」の一語表記なので、ユニクロの書き方にそろえる
            wash = {"洗濯機": "洗濯機可", "手洗い": "手洗い可", "ドライクリーニング": "ドライクリーニングのみ(水洗い不可)",
                    "家庭での洗濯禁止": "家庭での洗濯不可"}.get(wash, wash)
            care = parse_care(d.get("washingInformation"), d.get("careInstruction"))
            rating = it.get("rating") or {}
            products.append({
                "id": f"{brand}-{pid}",
                "b": brand,
                "n": it.get("name", ""),
                "g": GENDER.get(it.get("genderCategory"), it.get("genderName") or ""),
                "cat": classify(d, it.get("name", ""), rec.get("category", "")),
                "tags": sorted({t["tagName"] for t in d.get("tags") or [] if t.get("group") in ("material", "function", "feature") and t.get("tagName") and t["tagName"] not in TAG_SKIP}),
                "p": int(promo),
                "bp": int(base) if base else int(promo),
                "img": img,
                "imgs": {k: v.get("image") for k, v in imgs.items()},
                "url": f"{host}/jp/ja/products/{pid}/{pg}",
                "col": colors,
                "sz": [s.get("name") for s in it.get("sizes") or [] if s.get("name")],
                "r": rating.get("average"),
                "rc": rating.get("count") or 0,
                "mat": mats,
                "fill": fill,
                "parts": segs,
                "comp": d.get("composition") or "",
                # 色や生産時期で組成が違う(公式に「どちらかの組成」「[色]ごとの組成」と書かれている)
                "alt": bool(re.search(r"どちらか|いずれか|または|\[[^\]]*\d[^\]]*\]", d.get("composition") or "")),
                "wash": wash,
                # 公式の価格表示(「11/12まで期間限定価格」「値下げ」など)。通常価格は一覧 API に無いので割引率は出せない
                "pf": [f.get("name") for f in ((it.get("representative") or {}).get("flags") or {}).get("priceFlags") or [] if f.get("name")],
                "machine": care["machine"] in ("可", "ネット"),
                "hand": care["hand"],
                "care": care,
            })
            meta[brand]["count"] += 1
    wm = load_workman()
    if wm:
        products += wm[1]
        meta["workman"] = {"fetchedAt": wm[0], "count": len(wm[1])}
    # 同名・同価格・同対象の商品(柄違い・限定色など)は1枚のカードにまとめる
    merged, order = {}, []
    for pr in products:
        key = (pr["b"], pr["n"], pr["g"], pr["p"], tuple((m["n"], m["p"]) for m in pr["mat"]))
        if key not in merged:
            pr["v"] = 1
            merged[key] = pr
            order.append(key)
            continue
        base = merged[key]
        base["v"] += 1
        names = {c[0] for c in base["col"]}
        base["col"] += [c for c in pr["col"] if c[0] not in names]
        base["sz"] += [z for z in pr["sz"] if z not in base["sz"]]
        if (pr["rc"] or 0) > (base["rc"] or 0):
            base["r"], base["rc"] = pr["r"], pr["rc"]
        base["tags"] = sorted(set(base["tags"]) | set(pr["tags"]))
    products = [merged[k] for k in order]
    for b in meta:
        meta[b]["count"] = sum(1 for pr in products if pr["b"] == b)
    data = {"generatedAt": __import__("time").strftime("%Y-%m-%d"), "brands": meta, "products": products}
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("/* 自動生成: scraper/build_data.py。手で編集しない */\nwindow.SN_DATA = ")
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    with open(os.path.join(DATA, "parse-misses.txt"), "w", encoding="utf-8") as f:
        for name in sorted(set(misses)):
            f.write(name + "\n")
    no_mat = sum(1 for p in products if not p["mat"])
    print(f"商品 {len(products)}件 / 素材なし {no_mat}件 / 未知の素材名 {len(set(misses))}種 → {OUT}")


if __name__ == "__main__":
    main()
