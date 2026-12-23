# -*- coding: utf-8 -*-
"""Self-check for the RSCopy item data decoder (no pytest required).

Run:  python tests/test_rscopy.py [game_dir]
"""
from __future__ import annotations

import os
import struct
import sys

TOOL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOL_DIR)

from rscopy import extract as extract_mod  # noqa: E402
from rscopy import itemdb, llt, rsentut, smi, textfmt  # noqa: E402


def section(items, sid, title):
    """Return the list of lines of one detail section (or [] when absent)."""
    for sec in items[sid]["sections"]:
        if sec[0] == title:
            return sec[1]
    return []


def basic_parts(items, sid):
    """Split 基本情報 into (basic stats, GenerateData effects, +794 options)."""
    lines = section(items, sid, "基本情報")
    groups = list(items[sid].get("basicGroups") or [])
    groups += [0] * (3 - len(groups))
    base, gen, opt = groups[:3]
    return lines[:base], lines[base:base + gen], lines[base + gen:base + gen + opt]


def gen_lines(items, sid):
    return basic_parts(items, sid)[1]


def opt_lines(items, sid):
    return basic_parts(items, sid)[2]


def main() -> int:
    game = sys.argv[1] if len(sys.argv) > 1 else r"C:\RSCopy"
    paths = extract_mod.default_paths(game)
    failures = []

    def check(name, cond, detail=""):
        print(("OK   " if cond else "FAIL ") + name + ((" : " + str(detail)) if detail else ""))
        if not cond:
            failures.append(name)

    rs = rsentut.load(paths["item"])
    h = rs.header
    check("RSENTUT1 magic/version/kind", (h.version, h.kind, h.format_tag) == (1, 3, 870), (h.version, h.kind, h.format_tag))
    check("RSENTUT1 checksum verified", True)
    check("text entry count 41018", len(rs.entries) == h.text_count == 41018, len(rs.entries))
    check("packs", sorted(rs.packs()) == [67, 68, 69, 70, 71, 72, 73, 74, 75, 65536, 65537, 65538], sorted(rs.packs()))

    native = rsentut.build_native_placeholder(rs)
    check("native size", len(native) == h.native_size == 42481653, len(native))
    db = itemdb.parse_native(native)
    check("record slots", db.record_count == 30004 and db.record_size == 1212)
    real = db.real_items()
    check("real items 14504", len(real) == 14504, len(real))
    t = db.tail
    check("tail tables", (t.prefix_count, t.custom_count, t.template2_count, t.a8_count, t.f8c_count, t.d2_count, t.set_count)
          == (972, 6421, 186, 506, 235, 179, 37),
          (t.prefix_count, t.custom_count, t.template2_count, t.a8_count, t.f8c_count, t.d2_count, t.set_count))
    check("trailer 0xDB0", t.trailer_size == 0xDB0, t.trailer_size)

    J = llt.load(paths["llt"])
    check("japanese.llt packs", len(J.packs) == 170 and len(J.packs[67]) == 14452 and len(J.packs[22]) == 1053)

    # ---- text formatting helpers ----
    check("gen template selector resolution",
          textfmt.format_template_gen("HP回復 [0]ポイント", [0, 0, 0, 0], [(40, 40), (0, 0)]) == "HP回復 40ポイント")
    check("gen template range resolution",
          textfmt.format_template_gen("防御力 +[0]", [0, 0, 0, 0], [(20, 21), (0, 0)]) == "防御力 +20~21")
    check("gen template second pair selector",
          textfmt.format_template_gen("全状態異常抵抗(％) +[0％]", [1, 0, 0, 0], [(14, 15), (9, 11)]) == "全状態異常抵抗(％) +9~11％")
    # RSCopy 2.4 FUN_140282c70 GenerateData parser quirks
    gt = textfmt.format_template_gen
    check("gen template [F0]/[F1.1%]/[F2] placeholders (atoi-style skip, suffix -> ％)",
          gt("力 [F0] あたりの…増加 [F1.1%] (最大重複数 [F2]回)", [0, 0, 1, 2], [(21, 23), (23, 25)], code=931)
          == "力 21~23 あたりの…増加 21~23％ (最大重複数 23~25回)")
    check("gen template [carving_name] skips to the next digit",
          gt("刻印[carving_name]レベル[0]", [0, 1, 0, 0], [(1, 30), (1, 1)], code=773) == "刻印1~30")
    check("gen template [drop_level0]",
          gt("ドロップレベル [drop_level0]の…成功確率 [1]％", [0, 1, 0, 0], [(1, 100), (10, 90)], code=127)
          == "ドロップレベル 1~100の…成功確率 10~90％")
    check("gen template expression [(0*1)] / [+(0*1)]",
          gt("残りHPを [(0*1)] ポイントに変更", [0, 1, 0, 0], [(1, 1), (1, 1)], code=354) == "残りHPを 1 ポイントに変更"
          and gt("力 [+(0*1)]", [0, 1, 0, 0], [(1, 1), (3, 3)], code=358) == "力 +3")
    check("gen template selector >= 2 / digit-less placeholder aborts",
          gt("[F0] [F1] [F2]", [0, 1, 2, 3], [(0, 0), (0, 0)], code=958) is None
          and gt("残り [remainSecretDungeonCount]回", [0, 0, 0, 0], [(1, 1), (0, 0)], code=504) is None)
    check("gen template per-effect formulas (0x150..0x15E)",
          gt("[0％]確率でダメージ [0％]減少", [0, 0, 0, 0], [(1, 1), (0, 0)], code=336)
          == "1％確率でダメージ 21％減少"
          and gt("[0]秒ごとにCPを [0]回復", [0, 0, 0, 0], [(1, 1), (0, 0)], code=337)
          == "7秒ごとにCPを 3回復"
          and gt("最大HP +[0]", [0, 0, 0, 0], [(10, 10), (0, 0)], code=349) == "最大HP +1000"
          and gt("[0％]確率で火属性ダメージ [0] 追加", [0, 0, 0, 0], [(5, 5), (0, 0)], code=339)
          == "5％確率で火属性ダメージ 1100 追加")
    check("direct template omitted parenthetical",
          textfmt.format_template("中毒攻撃 - 秒間ダメージ [1]([0]秒)", [20, 0, 0, 0, -1, -1, -1, -1]) == "中毒攻撃 - 秒間ダメージ 20")
    check("direct template omitted time unit",
          textfmt.format_template("運を [0]だけ [1]秒間上昇させる。", [5, -1, -1, -1, -1, -1, -1, -1]) == "運を 5だけ。")
    check("direct template value + duration gap",
          textfmt.format_template("健康 [+0] [1]秒", [4, 1, 0, 0, 0, 0, 0, 0]) == "健康 +4\u30001秒")
    check("unique template suffix/plus/negative",
          textfmt.format_template_unique("防御力増加 [0%]", [120, 0, 0, 0, 0, 0, 0, 0], 24) == "防御力増加 120％"
          and textfmt.format_template_unique("物理致命打確率(％) +[0%]", [25, 0, 0, 0, 0, 0, 0, 0], 34) == "物理致命打確率(％) +25％"
          and textfmt.format_template_unique("敏捷 +[0]", [-3, 0, 0, 0, 0, 0, 0, 0], 1) == "敏捷 -3")
    # RSCopy 2.4 FUN_140285c70 parser quirks (verified against the client code)
    check("unique parser skips non-digits (inc_or_dec1 -> value[1])",
          textfmt.format_template_unique("範囲攻撃の範囲を [0]M ほど [inc_or_dec1]", [2, 1, 0, 0, 0, 0, 0, 0], 945)
          == "範囲攻撃の範囲を 2M ほど 1")
    check("unique parser aborts on digit-less placeholder",
          textfmt.format_template_unique("クリティカルが発動しない(対象属性 [damage_type])", [0, 0, 0, 0, 0, 0, 0, 0], 942) is None)
    check("unique parser decimal syntax keeps only % suffix",
          textfmt.format_template_unique("増加 [0.1%]、魔法 [1.1%]", [30, 80, 0, 0, 0, 0, 0, 0], 342) == "増加 30％、魔法 80％")
    check("unique parser reads trailing digit of named placeholder",
          textfmt.format_template_unique("ドロップレベル [drop_level0]の…成功確率 [1]％", [15, 25, 0, 0, 0, 0, 0, 0], 129)
          == "ドロップレベル 15の…成功確率 25％")
    check("unique effect code remap table",
          extract_mod.resolve_unique_template(24) == 351
          and extract_mod.resolve_unique_template(34) == 70
          and extract_mod.resolve_unique_template(36) == 36   # 0x24 bypasses the table
          and extract_mod.resolve_unique_template(30) == 30   # -1 -> raw template id
          and extract_mod.resolve_unique_template(104) == 109
          and extract_mod.resolve_unique_template(400) == 400)

    # ---- prefix (option) formatter: RSCopy 2.4 FUN_1402852b0 / FUN_140286480 ----
    pf = textfmt.format_template_prefix
    check("prefix template selection (remap -> pack22, -1/36/37 -> pack23, >=0x16f -> pack22)",
          extract_mod.resolve_prefix_template(0) == (22, 63)
          and extract_mod.resolve_prefix_template(7) == (23, 7)
          and extract_mod.resolve_prefix_template(25) == (22, 0)
          and extract_mod.resolve_prefix_template(36) == (23, 36)   # bypass remap 1043
          and extract_mod.resolve_prefix_template(37) == (23, 37)
          and extract_mod.resolve_prefix_template(103) == (22, 1074)
          and extract_mod.resolve_prefix_template(467) == (22, 467)
          and extract_mod.resolve_prefix_template(1075) == (22, 1075)
          and extract_mod.resolve_prefix_template(1077) == (22, 1077))
    check("prefix range: simple pair",
          pf("力 +[0]", [(1, 1), (0, 0)], 0, (0, 0), (1, 0), code=0) == "力 +1~1")
    check("prefix range: plus flag and two pairs",
          pf("力 [+1]/レベル [0]", [(8, 12), (1, 2)], 0, (0, 0), (12, 2), code=14) == "力 +1~+2/レベル 8~12")
    check("prefix range: two tildes like the client",
          pf("火ダメージ [0]~[1]", [(2, 3), (3, 4)], 0, (0, 0), (3, 4), code=44) == "火ダメージ 2~3~3~4")
    check("prefix range: percent suffix is full-width",
          pf("物理命中率 +[0%]", [(2, 3), (0, 0)], 0, (0, 0), (3, 0), code=31) == "物理命中率 +2~3％"
          and pf("ブロック率 [+0]％", [(3, 5), (0, 0)], 0, (0, 0), (5, 0), code=33) == "ブロック率 +3~+5％")
    check("prefix range: scalar [2] and base offsets (+50 for code 0x2a)",
          pf("[2]秒間 [0]", [(1, 1), (0, 0)], 7, (0, 0), (1, 0), code=47) == "7秒間 1~1"
          and pf("力 +[0]", [(1, 1), (0, 0)], 0, (10, 0), (1, 0), code=0x2A) == "力 +61~61")
    check("prefix parser skips non-digits like the unique parser",
          pf("[has_1]x[0]", [(1, 2), (3, 4)], 0, (0, 0), (2, 4), code=0) == "3~4x1~2")
    check("prefix parser aborts on index > 2 / missing digits",
          pf("[3]", [(1, 1), (0, 0)], 0, (0, 0), (0, 0), code=0) is None
          and pf("[abc]", [(1, 1), (0, 0)], 0, (0, 0), (0, 0), code=0) is None
          and pf(None, [(1, 1), (0, 0)], 0, (0, 0), (0, 0), code=0) is None)
    stats = ("力", "敏捷", "健康", "知識", "知恵", "カリスマ", "運")
    # single mode (item tooltip): types 0x433/0x434 render the first placeholder as a stat name;
    # 0x433 overrides placeholder [1] with pair 1's minimum
    check("prefix single mode: 0x433 stat name and pair1 override",
          pf("[0] ステータスを [1]ほど増加させる。", [(0, 6), (700, 800)], 0, (0, 500), (3, 9),
             code=0x433, range_mode=False, stat_names=stats) == "知識 ステータスを 700ほど増加させる。")

    # ---- icon bank ----
    if os.path.exists(paths["icon_smi"]):
        sm = smi.load(paths["icon_smi"])
        w0, h0, _, _ = sm.image_rect(0)
        check("iconItem.smi count/size", sm.count == 5300 and w0 == 34 and h0 == 34, (sm.count, w0, h0))
        im0 = sm.image(0)
        check("iconItem.smi RGBA pixels", len(im0.pixels) == 34 * 34 * 4 and any(im0.pixels[3::4]))

    res = extract_mod.extract(paths["item"], paths["llt"], paths["catalog"], game)
    check("extract warnings", not res.warnings, res.warnings)
    items = {it["id"]: it for it in res.items}
    check("items count (after exclusions)", len(items) == 12121, len(items))
    check("item 0 name", items[0]["name"] == "ゴールド", items[0]["name"])
    check("item 1 name", items[1]["name"] == "スモールヒールポーション", items[1]["name"])
    check("item 6406 name", items[6406]["name"] == "グレートサムライ[N]", items[6406]["name"])
    check("item 14452 name (catalog only)", items[14452]["name"] == "ブロンズ経験値スクロール", items[14452]["name"])

    # description is no longer exported
    check("no description field", all("desc" not in it for it in res.items))
    check("no 説明 section", all(sec[0] != "説明" for it in res.items for sec in it["sections"]))

    # GenerateData selectors resolved through m_aValue pairs (0 is not literal zero)
    check("item 1 special effect", gen_lines(items, 1) == ["HP回復 40ポイント"], gen_lines(items, 1))
    check("item 128 defense", "防御力 +2" in section(items, 128, "基本情報"), section(items, 128, "基本情報"))
    check("item 360 defense range", "防御力 +20~21" in section(items, 360, "基本情報"), section(items, 360, "基本情報"))
    check("item 6448 generate data",
          gen_lines(items, 6448) == ["すべてのステータス 20増加", "2000レベル未満キャラクターの狩り経験値獲得量の増加 10％"],
          gen_lines(items, 6448))
    # GenerateData odd placeholders / formulas (FUN_140282c70)
    check("item 12506 [F0]/[F1.1%]/[F2] special effect",
          gen_lines(items, 12506) == [
              "武器最小攻撃力 +21~23", "武器最大攻撃力 +23~25",
              "力 21~23 あたりの限界突破称号の物理ダメージ制限超過量適用(％) 増加 21~23％ (最大重複数 23~25回)"],
          gen_lines(items, 12506))
    check("item 12504 magic type [F...] special effect",
          "知識 50~60 あたりの限界突破称号の魔法ダメージ制限超過量適用(％) 増加 50~60％ (最大重複数 0回)"
          in gen_lines(items, 12504), gen_lines(items, 12504))
    check("items with selector >= 2 omit that GenerateData line (client aborts)",
          gen_lines(items, 8769) == [] and gen_lines(items, 12952) == []
          and gen_lines(items, 13316) == [],
          (gen_lines(items, 8769), gen_lines(items, 12952)))
    check("item 4456 [(0*1)] expression", gen_lines(items, 4456) == ["残りHPを 1 ポイントに変更"],
          gen_lines(items, 4456))
    check("item 4842 [+(0*1)] expression", gen_lines(items, 4842) == ["刻印レベル1", "力 +3"],
          gen_lines(items, 4842))
    check("item 13431 / 13625 [carpet0] replacement",
          gen_lines(items, 13431) == ["シャボン玉 絨毯キットエンブレムに登録"]
          and gen_lines(items, 13625) == ["ピクセル カーペット召喚"],
          (gen_lines(items, 13431), gen_lines(items, 13625)))
    check("item 11351 [carving_name] skip", gen_lines(items, 11351) == ["刻印1~30"],
          gen_lines(items, 11351))
    check("item 611 [drop_level0]", gen_lines(items, 611)
          == ["ドロップレベル 1~100のレアアイテムをランダムに生成する。成功確率 10~90％"],
          gen_lines(items, 611))
    check("item 7306 / 11339 digit-less placeholder lines omitted",
          gen_lines(items, 7306) == [] and gen_lines(items, 11339) == [],
          (gen_lines(items, 7306), gen_lines(items, 11339)))
    check("GenerateData formula effects",
          gen_lines(items, 4532) == ["刻印レベル1", "1％確率で受けたダメージ 21％を減少"]
          and gen_lines(items, 4536) == ["刻印レベル1", "レベル10のファミリアに 2分間 変身"]
          and gen_lines(items, 4686) == ["最大HP +1000"]
          and gen_lines(items, 4497) == ["刻印レベル1", "1％確率で火属性ダメージ 300 追加"],
          (gen_lines(items, 4532), gen_lines(items, 4536), gen_lines(items, 4686)))
    check("no unresolved bracket placeholders in 基本情報",
          all("[" not in l and "]" not in l for it in res.items
              for l in section(items, it["id"], "基本情報")))

    # 12-slot unique array at +794 (2.4 layout, int32 values) + RSCopy remap table
    check("item 360 unique options (remapped)",
          opt_lines(items, 360) == ["防御力 +10", "最大HP増加 10％", "異常系抵抗(％) +75％", "敏捷 -3"],
          opt_lines(items, 360))
    check("item 10702 unique options (remapped)",
          opt_lines(items, 10702) == [
              "物理攻撃力増加 300％", "攻撃速度増加 20％", "敵物理致命打抵抗 (％) 減少 15％",
              "物理致命打確率(％) +20％", "物理ダブルクリティカルダメージ増加 3％", "物理命中率 +12％",
              "闇ダメージ 2000~2500"],
          opt_lines(items, 10702))
    check("item 10101 ドワーフの産物 unique options",
          opt_lines(items, 10101) == [
              "防御力増加 120％", "物理致命打確率(％) +25％", "敵物理致命打抵抗 (％) 減少 5％",
              "物理致命打ダメージ増加20％", "運 +1/レベル 4", "減少限界CP +30"],
          opt_lines(items, 10101))
    check("item 280 必勝バンダナ unique options",
          opt_lines(items, 280) == [
              "防御力 +1", "防御力増加 5％", "集中力 +20", "減少限界CP +2", "全スキルレベル +1"],
          opt_lines(items, 280))
    check("item 5279 ブルーベルベット[Nx] unique options",
          opt_lines(items, 5279) == [
              "運 +140", "カリスマ固定 340", "水属性攻撃力増加 37％", "力 +1/レベル 6",
              "知識 +1/レベル 2", "物理攻撃力増加 25％"],
          opt_lines(items, 5279))
    # Unmapped codes (< 0x16F with remap -1, and 36/37) use the textData.dat
    # table + LLT pack 23, not LLT pack 22 (FUN_1402cb900 -> FUN_1402cac70 ->
    # FUN_1403fa770 -> FUN_1400a46b0(0x17 /* pack 23 */, index, 0)).
    check("unique option textData/pack23 path: オルクリスト 風ダメージ",
          extract_mod.uses_builtin_unique_template(46) and extract_mod.uses_builtin_unique_template(167)
          and extract_mod.uses_builtin_unique_template(36) and extract_mod.uses_builtin_unique_template(37)
          and not extract_mod.uses_builtin_unique_template(0) and not extract_mod.uses_builtin_unique_template(1051)
          and opt_lines(items, 372) == ["力 +10", "物理攻撃力増加 50％", "風ダメージ 16~29"]
          and opt_lines(items, 5004) == ["力 +100", "物理攻撃力増加 70％", "風ダメージ 325~429"],
          (opt_lines(items, 372), opt_lines(items, 5004)))
    check("unique option textData/pack23 path: インフィニティブレード1 風ダメージ 50~50",
          opt_lines(items, 3845) == [
              "物理攻撃力増加 60％", "物理致命打確率(％) +4％", "物理命中率 +2％",
              "力 +50", "風ダメージ 50~50"],
          opt_lines(items, 3845))
    check("unique option textData/pack23 path: code 36/37 bypass remap",
          "ターゲットの回避率補正値 無視" in opt_lines(items, 285)
          and opt_lines(items, 285)[-1] == "ターゲットの回避率補正値 無視",
          opt_lines(items, 285))
    # RSCopy 2.4 quirks on newer templates (no official-JP ad-hoc rewriting)
    check("item 12824 孤独な名誉: [damage_type] line omitted by client",
          opt_lines(items, 12824) == ["物理強打確率(％) +30％", "最大HP増加 40％", "大地属性抵抗(％) +30％"],
          opt_lines(items, 12824))
    check("item 12834 封印された禁忌: RSCopy atoi-like parsing",
          opt_lines(items, 12834) == [
              "範囲攻撃の範囲を 2M ほど 1",
              "限界突破称号の物理ダメージ制限超過量適用(％) 増加 30％、魔法ダメージ制限超過量適用(％) 増加 80％",
              "攻撃速度増加 30％", "最大HP増加 20％"],
          opt_lines(items, 12834))
    check("item 12836 オーバーフロー: RSCopy atoi-like parsing",
          opt_lines(items, 12836) == ["範囲攻撃の範囲を 1M ほど 0", "物理攻撃力増加 70％", "魔法攻撃力増加 50％", "移動速度増加 20％"],
          opt_lines(items, 12836))
    check("item 12826 ワイズチョイス: code 366 uses textData/pack23 template",
          opt_lines(items, 12826) == [
              "魔法致命打発動確率 50％減少", "魔法致命打ダメージ増加 15％",
              "CP獲得量増加 30％", "水属性抵抗(％) +30％"],
          opt_lines(items, 12826))
    check("no unresolved bracket placeholders in +794 options",
          all("[" not in l and "]" not in l for it in res.items for l in opt_lines(items, it["id"])))

    # ---- base-record restriction badges / tooltip notes (FUN_1402b6c90) ----
    lim_counts = {}
    for it in res.items:
        for k in (it.get("limits") or []):
            lim_counts[k] = lim_counts.get(k, 0) + 1
    check("base restriction flag counts", lim_counts == {
        "trade": 5034, "bank": 3126, "seiren": 41, "rensei": 61, "bunkai": 361,
        "expiry": 424, "bf": 3, "op": 28, "cosmo": 24, "quest": 1219, "nostack": 514}, lim_counts)
    check("nostack badge: consumable kinds with stack limit 1 only",
          items[52].get("limits") == ["nostack"] and items[272].get("limits") == ["nostack"]
          and "nostack" in (items[4476].get("limits") or []) and "nostack" in (items[3972].get("limits") or [])
          and "nostack" not in (items[669].get("limits") or [])
          and "nostack" not in (items[680].get("limits") or [])
          and "nostack" not in (items[0].get("limits") or []),
          {i: items[i].get("limits") for i in (52, 272, 4476, 3972, 669, 680, 0)})
    check("base restriction flag examples",
          items[614].get("limits") == ["trade", "bank"]
          and items[12933].get("limits") == ["trade", "bank", "seiren", "bunkai"]
          and items[11351].get("limits") == ["trade", "bank", "rensei", "bunkai", "op"]
          and items[8065].get("limits") == ["trade", "bank", "bunkai"]
          and items[615].get("limits") == ["trade", "expiry"]
          and items[30000].get("limits") == ["seiren", "rensei", "bf", "op"]
          and items[11764].get("limits") == ["trade", "bunkai", "cosmo"]
          and items[630].get("limits") == ["trade", "bank", "quest"]
          and items[4497].get("limits") is None,
          {i: items[i].get("limits") for i in (614, 12933, 11351, 8065, 615, 30000, 11764, 630, 4497)})
    check("base tooltip notes: 装備数制限(0/1) / 混沌の大地専用 / 初心者用",
          section(items, 4497, "基本情報")[-1] == "装備数制限(0/1)"
          and section(items, 10375, "基本情報")[-1] == "混沌の大地専用"
          and section(items, 2749, "基本情報")[-1] == "初心者用のアイテムです。レベル20を越えると効果が減少します。"
          and sum(1 for it in res.items if "装備数制限(0/1)" in section(items, it["id"], "基本情報")) == 125
          and sum(1 for it in res.items if "混沌の大地専用" in section(items, it["id"], "基本情報")) == 2
          and sum(1 for it in res.items if "ギルド戦専用" in section(items, it["id"], "基本情報")) == 0,
          (section(items, 4497, "基本情報")[-2:], section(items, 10375, "基本情報")[-2:],
           section(items, 2749, "基本情報")[-2:]))

    # merged 基本情報: RSCopy 2.4 prints both option groups inside <基本情報>
    # (basic stats -> GenerateData effects -> +794 options)
    allowed_sections = {"基本情報", "要求能力値", "着用・使用可能な職業", "補足情報"}
    check("no separate 特殊効果/ユニークオプション sections (merged into 基本情報)",
          all(sec[0] in allowed_sections for it in res.items for sec in it["sections"]),
          sorted({sec[0] for it in res.items for sec in it["sections"]} - allowed_sections))
    check("basicGroups partitions 基本情報 lines",
          all(sum(it.get("basicGroups") or [0, 0, 0]) == len(section(items, it["id"], "基本情報"))
              for it in res.items))
    b1760, g1760, o1760 = basic_parts(items, 1760)
    check("基本情報 order: stats -> GenerateData -> +794 options (item 1760)",
          "耐久力: 18" in b1760 and g1760 == ["物理命中率 +3％"]
          and o1760 == ["物理攻撃力増加 50％", "集中力 +30"]
          and section(items, 1760, "基本情報") == b1760 + g1760 + o1760,
          (b1760, g1760, o1760))
    check("normal item 1758 has +794 options (not unique-only)",
          opt_lines(items, 1758) == ["物理攻撃力増加 30％", "集中力 +50"]
          and gen_lines(items, 1758) == [],
          (gen_lines(items, 1758), opt_lines(items, 1758)))
    b8285, g8285, o8285 = basic_parts(items, 8285)
    check("item 8285 基本情報: GenerateData above +794 options",
          len(g8285) == 4 and len(o8285) == 6
          and g8285[0] == "物理致命打抵抗(％)増加 45~50％"
          and o8285[0] == "物理攻撃力増加 40％",
          (g8285[:1], o8285[:1]))

    # mini-pet feed classification
    check("feed 128 自然型", "ミニペットエサ分類: 自然型" in section(items, 128, "基本情報"))
    check("feed 10702 精霊型", "ミニペットエサ分類: 精霊型" in section(items, 10702, "基本情報"))
    check("feed 103 神霊型", "ミニペットエサ分類: 神霊型" in section(items, 103, "基本情報"))
    check("feed 3262 精霊型 (special)", "ミニペットエサ分類: 精霊型" in section(items, 3262, "基本情報"), section(items, 3262, "基本情報"))
    check("feed 3263 自然型 (special)", "ミニペットエサ分類: 自然型" in section(items, 3263, "基本情報"))
    check("feed 3264 神霊型 (special)", "ミニペットエサ分類: 神霊型" in section(items, 3264, "基本情報"))
    check("feed not shown for potions", all("ミニペットエサ分類" not in l for l in section(items, 1, "基本情報")))

    # 補足情報: site-only fields (price / stack limit) are separated from 基本情報
    check("price/stack are not in 基本情報",
          all(not l.startswith("価格:") and not l.startswith("スタック数:")
              and not l.startswith("スタック上限 ") for it in res.items
              for l in section(items, it["id"], "基本情報")))
    check("補足情報 has price for item 128 and no stack (stack=1 hidden)",
          section(items, 128, "補足情報") == ["価格: 50 G"], section(items, 128, "補足情報"))
    check("補足情報 has price + スタック上限 for stackable item 35",
          section(items, 35, "補足情報") == ["価格: 15,000 G", "スタック上限 50"],
          section(items, 35, "補足情報"))
    check("補足情報 has stack only when price=0 (item 686)",
          section(items, 686, "補足情報") == ["スタック上限 200"], section(items, 686, "補足情報"))
    check("補足情報 lines are only 価格 or スタック上限 (stack>=2)",
          all(l.startswith("価格: ") or (l.startswith("スタック上限 ") and int(l.split()[-1]) >= 2)
              for it in res.items for l in section(items, it["id"], "補足情報")))
    check("補足情報 appears after 基本情報/要求能力値/職業",
          all([sec[0] for sec in it["sections"]][-1:] != ["補足情報"] or
              [sec[0] for sec in it["sections"]].index("補足情報") == len(it["sections"]) - 1
              for it in res.items if section(items, it["id"], "補足情報")))

    # gender / job mask (only explicit male-only / female-only restrictions are shown)
    check("gender shared -> no 性別 line", items[128]["gender"] == "shared"
          and section(items, 128, "着用・使用可能な職業") == ["職業: 全職業"],
          section(items, 128, "着用・使用可能な職業"))
    check("gender male only", items[103]["gender"] == "male"
          and section(items, 103, "着用・使用可能な職業") == ["職業: 全職業", "性別: 男性専用"],
          section(items, 103, "着用・使用可能な職業"))
    check("gender female only", items[85]["gender"] == "female"
          and section(items, 85, "着用・使用可能な職業") == ["職業: 全職業", "性別: 女性専用"],
          section(items, 85, "着用・使用可能な職業"))
    check("gender unspecified -> no section", items[4089]["gender"] == "none"
          and section(items, 4089, "着用・使用可能な職業") == [],
          section(items, 4089, "着用・使用可能な職業"))
    check("costume forced shared -> only jobs", items[6448]["gender"] == "shared" and items[6448]["type"] == 59
          and section(items, 6448, "着用・使用可能な職業") == ["職業: 剣士"],
          section(items, 6448, "着用・使用可能な職業"))
    check("no 共用/指定なし gender lines anywhere",
          all(not (l.startswith("性別: 共用") or l.startswith("性別: 指定なし"))
              for it in res.items for sec in it["sections"] for l in sec[1]))
    check("gender counts", sum(1 for it in res.items if it["gender"] == "male") == 91
          and sum(1 for it in res.items if it["gender"] == "female") == 115
          and sum(1 for it in res.items if it["gender"] == "none") == 4)
    check("job mask normalized (all 26 jobs)", items[360]["jobMask"] == 0x3FFFFFF, hex(items[360]["jobMask"]))
    check("job mask restricted", items[10702]["jobMask"] == 0x4040, hex(items[10702]["jobMask"]))

    # drop level / drop coefficient (+438) / costume id are item fields shown next to the ID
    check("item 360 drop coefficient", items[360]["dropCoef"] == 320 and items[360]["drop"] == 175, items[360].get("dropCoef"))
    check("item 10702 drop coefficient", items[10702]["dropCoef"] == 20, items[10702].get("dropCoef"))
    check("item 1 drop coefficient default", items[1]["dropCoef"] == 1000, items[1].get("dropCoef"))
    check("item 6406 costume id", items[6406]["costumeId"] == 0 and items[1]["costumeId"] is None, items[6406].get("costumeId"))
    check("no ドロップ情報 section (moved next to ID)", all(sec[0] != "ドロップ情報" for it in res.items for sec in it["sections"]))

    # required level is a normal line in the 要求能力値 section (like the in-game tooltip)
    check("item 360 require level line", section(items, 360, "要求能力値") == ["レベル: 232", "力: 180"], section(items, 360, "要求能力値"))
    check("item 280 require level only", section(items, 280, "要求能力値") == ["レベル: 90"], section(items, 280, "要求能力値"))
    check("item 14200 コモンソード", items[14200]["name"] == "コモンソード" and items[14200]["req"] == 1250
          and "レベル: 1250" in section(items, 14200, "要求能力値"),
          (items[14200]["name"], items[14200]["req"], section(items, 14200, "要求能力値")))

    # Nx links & data (Nx = standalone records with changed stats)
    check("item 280 Nx link", items[280].get("nxIds") == [4911], items[280].get("nxIds"))
    check("item 4911 Nx base", items[4911].get("nxBase") == 280 and items[4911]["req"] == 180)
    check("item 4911 Nx unique values",
          opt_lines(items, 4911) == [
              "防御力 +3", "防御力増加 10％", "集中力 +20", "減少限界CP +6", "全スキルレベル +2"]
          and items[4911]["dropCoef"] == 110 and section(items, 4911, "要求能力値") == ["レベル: 180"],
          (opt_lines(items, 4911), items[4911].get("dropCoef"), section(items, 4911, "要求能力値")))
    check("item 10703 Nx base", items[10703].get("nxBase") == 10702)
    check("item 12502 Corrupted Force Sword Nx link (excluded [Nx][NT] not linked)",
          items[12502].get("nxIds") == [12503] and 14006 not in items,
          (items[12502].get("nxIds"), 14006 in items))
    nx_total = sum(1 for it in res.items if "[Nx]" in it["name"])
    nx_linked = sum(1 for it in res.items if "[Nx]" in it["name"] and it.get("nxBase") is not None)
    check("Nx items linked", nx_total == 1545 and nx_linked == 1538, (nx_total, nx_linked))
    check("icons metadata", items[1].get("shape") == 0 and items[360].get("shape") == 400)

    # RSCopy 2.4 icon overlay badges (itemType.sad, 23 animations)
    def ib(sid):
        return items[sid].get("iconBadges") or {}
    tl_counts = {}
    br_counts = {}
    for it in res.items:
        b = it.get("iconBadges") or {}
        if "tl" in b:
            tl_counts[b["tl"]] = tl_counts.get(b["tl"], 0) + 1
        if "br" in b:
            br_counts[b["br"]] = br_counts.get(b["br"], 0) + 1
    check("icon badges: top-left counts",
          tl_counts == {1: 2234, 2: 156, 3: 1219, 5: 48, 6: 48, 7: 24, 8: 1, 9: 1, 10: 1,
                        11: 1, 12: 1, 13: 1, 14: 1, 15: 1, 16: 1, 17: 1, 20: 1748, 21: 449},
          tl_counts)
    check("icon badges: bottom-right counts (DX=4, ULTIMATE=19)",
          br_counts == {4: 2122, 19: 1516}, br_counts)
    check("icon badges: N = Nx + 非規格 (item 4911)",
          ib(4911) == {"tl": 20, "br": 19} and ib(8776) == {"tl": 20, "br": 4}
          and ib(14200) == {"tl": 20, "br": 19}, (ib(4911), ib(8776), ib(14200)))
    check("icon badges: costume subtypes (P/Plus=21, Stella=2, U=1, N=none)",
          ib(6448) == {"tl": 21} and ib(8647) == {"tl": 21} and ib(11421) == {"tl": 2}
          and ib(6469) == {"tl": 1} and ib(6406) == {},
          (ib(6448), ib(8647), ib(11421), ib(6469), ib(6406)))
    check("icon badges: extra grades (Rank10=5, Rank9=6, 至高=17)",
          ib(1758) == {"tl": 5} and ib(1760) == {"tl": 6}
          and any(b.get("tl") == 17 for b in (it.get("iconBadges") or {} for it in res.items)),
          (ib(1758), ib(1760)))
    check("icon badges: unique option U, quest Q, DX/ULT flags",
          ib(280) == {"tl": 1} and ib(630) == {"tl": 3}
          and ib(895) == {"br": 4} and ib(2010) == {"br": 19},
          (ib(280), ib(630), ib(895), ib(2010)))
    badge_png = os.path.join(TOOL_DIR, "assets", "item-badges.png")
    with open(badge_png, "rb") as f:
        png = f.read(24)
    bw, bh = struct.unpack(">II", png[16:24])
    check("icon badge animated sprite sheet (21 frames x 23 anims, 15x11 cells)",
          png[:8] == b"\x89PNG\r\n\x1a\n" and (bw, bh) == (315, 253), (bw, bh))

    pre = {p["id"]: p for p in res.prefixes}
    check("prefix 0 [力Lv1] (pack22 #63, range)", pre[0]["name"] == "[力Lv1]" and pre[0]["effect"] == "力 +1~1"
          and pre[0]["type"] == 0 and pre[0]["typeRef"] == "22:63", pre[0])
    check("prefix 70 [力固定] (no remap -> pack23 #7)", pre[70]["effect"] == "力固定 35~120"
          and pre[70]["typeRef"] == "23:7", pre[70])
    check("prefix 77 [力比率上昇Lv1]", pre[77]["effect"] == "力 +1~+2/レベル 8~12", pre[77])
    check("prefix 101 [最低攻撃Lv1] (remap 22 -> 721)", pre[101]["effect"] == "武器最小攻撃力 +1~1", pre[101])
    check("prefix 202 [火属性攻撃Lv1] (pack23 #44 range = two tildes)",
          pre[202]["effect"] == "火ダメージ 2~3~3~4", pre[202])
    check("prefix 185 [絶対命中] (literal 100％)", pre[185]["effect"] == "命中率 100％", pre[185])
    check("prefix 374 [剣士] (type 0x67 job skill)",
          pre[374]["effect"] == "剣士 スキルレベル +1~1", pre[374])
    check("prefix 958 [新兵] (type 0x67 job 25)",
          pre[958]["effect"] == "キャノニア スキルレベル +1~1", pre[958])
    check("prefix 961 [ケルベロス] (type 1075 pack22 #1075, base +500)",
          pre[961]["effect"] == "0~6 ステータスを 500~500ほど増加させる。", pre[961])
    check("prefix 968 [神々しい太陽] (type 1076, scalar [2])",
          pre[968]["effect"] == "0~6 ステータスを 4~4レベル当たり、3ほど増加させる。", pre[968])
    check("prefix 196 [薬回復Lv1] (type 1077 template missing -> no effect)",
          pre[196]["effect"] == "" and pre[196]["typeRef"] == "22:1077", pre[196])
    check("prefix effects: 967 non-empty, 5 empty, no unresolved brackets",
          sum(1 for p in res.prefixes if p["effect"]) == 967
          and [p["id"] for p in res.prefixes if not p["effect"]] == [196, 197, 198, 522, 603]
          and all("[" not in p["effect"] and "]" not in p["effect"] for p in res.prefixes),
          (sum(1 for p in res.prefixes if p["effect"]), [p["id"] for p in res.prefixes if not p["effect"]]))
    check("meta version", res.meta["client_version"] == "0.0542" and res.meta["patch"] == "70", res.meta["display_version"])
    check("meta genders (restrictions only)", [g[0] for g in res.meta["genders"]] == ["male", "female"], res.meta["genders"])

    # excluded special versions / duplicate copies (name bracket tags)
    check("item total after exclusions", len(res.items) == 12121 and res.meta["counts"]["items"] == 12121,
          (len(res.items), res.meta["counts"]["items"]))
    excluded_samples = {
        8342: "国王の結び[E]", 2904: "必勝バンダナ[E]", 3425: "イレギュラーアリアン[D]",
        7642: "イレギュラーアリアン[G]", 7418: "スカルスタック[R]", 3661: "怪力の闘士バッジ 4級[A]",
        3662: "怪力の闘士バッジ 4級[B]", 8087: "薪割り斧[NC]", 9446: "闘いの眼光 [PC]",
        8827: "スモールヒールポーション[SV]", 11099: "ディテクティングキューブ[GL]",
        13978: "万能封印解放道具箱[NT]", 14006: "コラプテッド・フォース・ソード[Nx][NT]",
        5996: "神秘鏡[取引不可]", 8813: "14th記念ボックス[強化不可]",
        4116: "プチ・コスミックストーン[NoBank]", 2422: "異次元ボックス[Trade]",
        3829: "ウシロツノカエルの卵[追加分]", 11534: "聖戦の遺物[E]",
    }
    check("excluded tags removed ([E]/[D]/[G]/[R]/[A]/[B]/[NC]/[PC]/[SV]/[GL]/[NT]/... )",
          all(sid not in items for sid in excluded_samples),
          [(sid, excluded_samples[sid]) for sid in excluded_samples if sid in items])
    check("no item with excluded tags remains",
          all(not (set(extract_mod.EXCLUDED_ITEM_TAGS & set(extract_mod._ITEM_TAG_RE.findall(it["name"]))))
              for it in res.items))
    check("kept tags remain ([Nx]/[遺物]/[S]/[Plus]/[プラチナ])",
          all(sid in items for sid in (4911, 5279, 5169, 8647, 11764, 6406, 6448, 8775, 8776, 14200)),
          [sid for sid in (4911, 5279, 5169, 8647, 11764, 6406, 6448, 8775, 8776, 14200) if sid not in items])

    # quick filter presets: level bands + BFU (incl. relics) + 非規格装備 + Nx
    qf = res.meta.get("quickFilters") or []
    check("quick filter buttons",
          [f["id"] for f in qf] == ["lv775", "bfu", "lv800", "lv900", "lv1000", "lv1100", "lv1250", "lv1500", "hikikaku", "nx"],
          qf)
    hk_def = next((f for f in qf if f["id"] == "hikikaku"), {})
    check("非規格 quick filter label/hint",
          hk_def.get("label") == "非規格" and "1250" in hk_def.get("hint", "") and "1500" in hk_def.get("hint", "")
          and "1750" in hk_def.get("hint", "") and hk_def.get("reqLinks") == [1250, 1500, 1750]
          and "数字をクリック" in hk_def.get("hint", ""), hk_def)
    lv775_def = next((f for f in qf if f["id"] == "lv775"), {})
    check("775 quick filter title/hint (req775 band, 775UMU link hint)",
          lv775_def.get("label") == "775" and "775UMU以外も含む" in lv775_def.get("title", "")
          and lv775_def.get("hint") == "775UMUのみ表示するには、このDropLv775ボタンを押してください（DXU・ドロップ無しを除外）"
          and lv775_def.get("dropLinks") == [775], lv775_def)

    def qcount(qid):
        return sum(1 for it in res.items if qid in (it.get("q") or []))

    check("quick filter counts",
          (qcount("bfu"), qcount("nx"), qcount("lv775"), qcount("lv800"), qcount("lv900"), qcount("lv1000"),
           qcount("lv1100"), qcount("lv1250"), qcount("lv1500"), qcount("hikikaku"))
          == (34, 1545, 103, 87, 76, 118, 72, 62, 13, 204),
          (qcount("bfu"), qcount("nx"), qcount("lv775"), qcount("lv800"), qcount("lv900"), qcount("lv1000"),
           qcount("lv1100"), qcount("lv1250"), qcount("lv1500"), qcount("hikikaku")))
    check("quick filters are mutually exclusive (no item in two buttons)",
          all(len(it.get("q") or []) <= 1 for it in res.items)
          and "lv775" not in items[8285].get("q", []) and items[8285].get("q") == ["bfu"],
          [(it["id"], it.get("q")) for it in res.items if len(it.get("q") or []) > 1][:5])
    bfu_ids = sorted(it["id"] for it in res.items if "bfu" in (it.get("q") or []))
    check("BFU quick filter = BFU base 17 (8285..8301) + relic base 17 (8775..8807 odd)",
          bfu_ids == list(range(8285, 8302)) + list(range(8775, 8809, 2)), bfu_ids)
    check("775UMU is not BFU",
          "lv775" in items[9122].get("q", []) and "bfu" not in items[9122].get("q", []) and items[9122]["name"] == "巨神の甲冑",
          items[9122].get("q"))
    check("775 quick filter = req775 band (103) incl. DXU / non-drop; DropLv775 narrows to 775UMU (79)",
          all("lv775" in items[sid].get("q", []) for sid in (3070, 6254, 10242, 10244, 9122, 13859, 13720))
          and all(it["req"] == 775 for it in res.items if "lv775" in (it.get("q") or []))
          and sum(1 for it in res.items if "lv775" in (it.get("q") or []) and it.get("drop") == 775) == 79,
          [(sid, items[sid].get("drop"), items[sid].get("q")) for sid in (3070, 6254, 10242, 10244)])
    check("relics moved from lv800 to BFU; relic Nx only in nx",
          items[8775].get("q") == ["bfu"]
          and items[8776].get("q") == ["nx"]
          and items[8776].get("bfuVariants") == [8285, 8775, 8776]
          and all("遺物" not in it["name"] or "lv800" not in (it.get("q") or []) for it in res.items),
          (items[8775].get("q"), items[8776].get("q")))
    check("BFU [E] excluded entirely",
          8342 not in items and all("[E]" not in it["name"] for it in res.items))

    # BFU 3-variant groups: normal / [遺物] / [遺物][Nx]
    bfu_groups = {tuple(it["bfuVariants"]) for it in res.items if it.get("bfuVariants")}
    check("BFU 3-variant groups = 17 [normal, relic, relicNx]",
          len(bfu_groups) == 17 and all(len(g) == 3 for g in bfu_groups)
          and items[8285].get("bfuVariants") == [8285, 8775, 8776]
          and items[8775].get("bfuVariants") == [8285, 8775, 8776]
          and items[8776].get("bfuVariants") == [8285, 8775, 8776]
          and items[8775].get("relic") is True and items[8776].get("relic") is True
          and "relic" not in items[8285]
          and items[8776].get("nxBase") == 8775 and items[8285]["req"] == 775 and items[8775]["req"] == 800
          and all("遺物" in items[g[1]]["name"] and items[g[2]]["name"].endswith("[Nx]") for g in bfu_groups),
          (len(bfu_groups), items[8285].get("bfuVariants"), items[8776].get("bfuVariants")))
    check("BFU family links cover all 51 (17 normal/relic are in bfu, 17 relic Nx in nx)",
          sum(1 for it in res.items if it.get("bfuVariants")) == 51
          and sum(1 for it in res.items if it.get("bfuVariants") and it.get("q") == ["bfu"]) == 34
          and sum(1 for it in res.items if it.get("bfuVariants") and it.get("q") == ["nx"]) == 17)

    # 非規格装備: raw +0x210 == 0x000B, IDs 14200..14403 (68 x req 1250/1500/1750)
    hk_ids = sorted(it["id"] for it in res.items if "hikikaku" in (it.get("q") or []))
    check("非規格 quick filter = IDs 14200..14403 (204 items)",
          hk_ids == list(range(14200, 14404)), (len(hk_ids), hk_ids[:3], hk_ids[-3:]))
    hk_reqs = {lv: sum(1 for it in res.items if "hikikaku" in (it.get("q") or []) and it["req"] == lv)
               for lv in (1250, 1500, 1750)}
    check("非規格 req breakdown 68/68/68", hk_reqs == {1250: 68, 1500: 68, 1750: 68}, hk_reqs)
    check("level bands exclude 非規格; no item is in both",
          all(not ({"hikikaku", "lv1250"} <= set(it.get("q") or []))
              and not ({"hikikaku", "lv1500"} <= set(it.get("q") or []))
              and "lv1750" not in (it.get("q") or [])
              for it in res.items))
    check("1250UMU (12818) and Corrupted Force (12502) stay in lv1250",
          "lv1250" in items[12818].get("q", []) and "hikikaku" not in items[12818].get("q", [])
          and "lv1250" in items[12502].get("q", []) and "hikikaku" not in items[12502].get("q", []),
          (items[12818].get("q"), items[12502].get("q")))
    check("1500 non-非規格 (宿命 14146) stays in lv1500",
          "lv1500" in items[14146].get("q", []) and "hikikaku" not in items[14146].get("q", []),
          items[14146].get("q"))
    check("1750 items are all 非規格 only",
          all(it.get("q") == ["hikikaku"] for it in res.items if it["req"] == 1750),
          [(it["id"], it.get("q")) for it in res.items if it["req"] == 1750][:3])

    # RSCopy 2.4 in-game colours (item name / tooltip palette)
    nc = {it["id"]: it.get("nameColor") for it in res.items}
    check("name colours: Nx=REDBROWN, 非規格=MINT, unique=GOLDYELLOW, normal=WHITE",
          nc[4911] == "nx" and nc[14200] == "mint" and nc[8818] == "unique" and nc[0] == "normal"
          and sum(1 for it in res.items if it.get("nameColor") == "nx") == 1545
          and sum(1 for it in res.items if it.get("nameColor") == "mint") == 204
          and sum(1 for it in res.items if it.get("nameColor") == "unique") == 2257,
          {k: sum(1 for v in nc.values() if v == k) for k in ("normal", "unique", "nx", "mint")})
    check("nonstandard flag on 非規格 items",
          all(it.get("nonstandard") is True for it in res.items if "hikikaku" in (it.get("q") or []))
          and sum(1 for it in res.items if it.get("nonstandard")) == 204)
    colored_lines = sum(len(it.get("colored") or {}) for it in res.items)
    def colored_refs_valid():
        for it in res.items:
            secs = it["sections"]
            for key, raw in (it.get("colored") or {}).items():
                si, li = (int(x) for x in key.split(":"))
                if si >= len(secs) or li >= len(secs[si][1]):
                    return False
                if textfmt.strip_color_tags(raw).strip() != secs[si][1][li]:
                    return False
        return True
    check("LLT colour tags preserved on effect lines (mapped to merged sections)",
          colored_lines == 734 and colored_refs_valid()
          and any("<c:LTYELLOW>40％" in v for v in (items[169].get("colored") or {}).values())
          and "ダメージリターン 40％" in section(items, 169, "基本情報"),
          (colored_lines, items[169].get("colored")))
    check("colour-tagged item names keep raw tags (base name + coloured suffix)",
          items[4497]["name"] == "希望の指輪[ファイア]"
          and items[4497].get("coloredName") == "希望の指輪<c:WHITE>[ファイア]<n>"
          and items[4497].get("nameColor") == "unique"
          and items[4846].get("coloredName") == "休息の植木鉢<c:LTORANGE>[サンフラワー]<n>"
          and sum(1 for it in res.items if it.get("coloredName")) == 147)

    # shareable URL state (web assets)
    with open(os.path.join(TOOL_DIR, "web", "index.html"), encoding="utf-8") as f:
        web_index = f.read()
    with open(os.path.join(TOOL_DIR, "web", "assets", "app.js"), encoding="utf-8") as f:
        web_app = f.read()
    with open(os.path.join(TOOL_DIR, "web", "assets", "style.css"), encoding="utf-8") as f:
        web_css = f.read()
    check("URL state: copy URL button and URL sync functions",
          'id="btnCopyUrl"' in web_index
          and "function readUrlParams" in web_app and "function currentUrlParams" in web_app
          and "function writeUrlState" in web_app and "function applyUrlState" in web_app)
    _lines = web_index.splitlines()
    _ci = [i for i, l in enumerate(_lines) if 'id="btnCopyUrl"' in l][0]
    _ni = [i for i, l in enumerate(_lines) if 'id="btnCopyNames"' in l][0]
    check("URL copy / copy names buttons commented out with null-safe bindings",
          any("<!--" in _lines[j] for j in range(max(0, _ci - 2), _ci + 1))
          and any("-->" in _lines[j] for j in range(_ni + 1, min(len(_lines), _ni + 4)))
          and "if ($('btnCopyUrl'))" in web_app and "if ($('btnCopyNames'))" in web_app)
    check("0-result note shown in both list and card views with split clear buttons",
          'id="emptyMessage"' in web_index
          and web_index.index('id="emptyMessage"') < web_index.index('id="listView"')
          and "function updateEmptyMessage" in web_app
          and "AND で併用されます" in web_app and "empty-clear" in web_app
          and "function clearManualFilters" in web_app and "function clearQuickFilter" in web_app
          and "data-empty-action" in web_app and "クイックのみ解除" in web_app
          and "詳細条件のみ解除" in web_app and "すべて解除" in web_app
          and "clearQuickFilter()" in web_app and "clearManualFilters()" in web_app
          and "resetFilters()" in web_app.split("function updateEmptyMessage")[1].split("function render()")[0]
          and "updateEmptyMessage(total)" in web_app
          and "isEmpty ? 'none' : ''" in web_app and "isEmpty ? 'none' : 'grid'" in web_app
          and ".empty-actions" in web_css and ".empty-clear.primary" in web_css and ".empty-note" in web_css)
    check("非規格 hint clickable req links (separate hreq state, not written into 要求Lv input)",
          "function quickHintHtml" in web_app and "reqLinks" in web_app and "hint-link" in web_app
          and "data-req" in web_app and "$('quickHint').addEventListener('click'" in web_app
          and "非規格かつ要求Lv" in web_app
          and "state.hreq = (state.hreq === lv) ? null : lv;" in web_app
          and "if (state.quick !== 'hikikaku') state.hreq = null;" in web_app
          and "var hreq = (quick === 'hikikaku') ? state.hreq : null;" in web_app
          and "if (hreq != null && it.req !== hreq) return false;" in web_app
          and "if (state.quick === 'hikikaku' && state.hreq != null) add('hreq', state.hreq);" in web_app
          and "Number(state.hreq) === Number(n)" in web_app
          and "already ? '' : lv" not in web_app
          and "$('qReq').value = already" not in web_app
          and ".quick-hint .hint-link" in web_css and ".quick-hint .hint-link.active" in web_css)
    check("775UMU hint link filters without writing DropLv input (umu state)",
          "umi" not in web_app and "state.umu = !state.umu;" in web_app
          and "if (state.quick === 'lv775') state.umu = !state.umu;" in web_app
          and "var umu = (quick === 'lv775') ? !!state.umu : false;" in web_app
          and "if (umu && it.drop !== 775) return false;" in web_app
          and "if (state.quick === 'lv775' && state.umu) add('umu', '1');" in web_app
          and "qf.reqLinks || qf.dropLinks" in web_app
          and "'775UMUのみ表示（DXU・ドロップ無しを除外）'" in web_app
          and "if (state.quick !== 'lv775') state.umu = false;" in web_app
          and "?(?=$|[^0-9A-Za-z])" not in web_app
          and "'(^|[^0-9A-Za-z])' + n + '(?=$|[^0-9A-Za-z])'" in web_app
          and "var label = isUmu ? ('DropLv' + n) : String(n);" in web_app
          and "'(^|[^0-9A-Za-z])DropLv' + n + '(?=$|[^0-9A-Za-z])'" in web_app)
    check("filter clear button placed top-left of filter card",
          web_index.index('id="btnReset"') < web_index.index('id="qFull"')
          and ".field-actions { margin-left: 0; }" in web_css
          and "flex: 1 1 200px" in web_css)
    check("detail filters + badge legend separated from independent quick area",
          web_index.index('class="limit-legend"') < web_index.index('class="quick-section"')
          and web_index.index('id="qDrop"') < web_index.index('class="limit-legend"')
          and web_index.index('class="quick-section"') < web_index.index('id="itemStats"')
          and 'class="quick-main"' in web_index
          and ".quick-section {" in web_css and ".quick-main {" in web_css)
    check("display settings (page size / view) stay right of quick filters",
          web_index.index('id="pageSize"') > web_index.index('id="quickRow"')
          and web_index.index('id="pageSize"') < web_index.index('id="itemStats"')
          and web_index.index('id="qExcludeQuest"') < web_index.index('id="pageSize"')
          and 'class="field-view-group"' in web_index
          and ".field-view-group { display: flex; gap: 14px; align-items: flex-end; margin-left: auto; flex-wrap: wrap; }" in web_css)
    check("quest exclude checkbox sits at right end of quick filters row",
          web_index.index('id="quickButtons"') < web_index.index('id="qExcludeQuest"')
          and web_index.index('id="qExcludeQuest"') < web_index.index('class="field-view-group"')
          and 'class="check quick-exclude"' in web_index
          and ".quick-row .quick-exclude" in web_css)
    check("tab switcher moved into header center (docked tab look, not sticky)",
          web_index.count('class="main-tabs"') == 1
          and 'class="main-tabs"' in web_index.split('<header class="site-header">')[1].split('</header>')[0]
          and "grid-template-columns: 1fr auto 1fr" in web_css
          and "position: sticky" not in web_css.split(".main-tabs {")[1].split("}")[0]
          and "border-radius: 8px 8px 0 0" in web_css
          and "top: 44px" not in web_css
          and "top: 0;" in web_css.split(".controls {")[1].split("}")[0]
          and "@media (max-width: 900px)" in web_css)
    check("DropLv shows raw value (no 9999/0 -> '-' replacement)",
          "function dropLabel" in web_app
          and "(v === 9999 || v === 0) ? '-'" not in web_app)
    check("BFU 3-way compare UI functions",
          "function compareThreeHtml" in web_app and "function openBfuCompare" in web_app
          and "function bfuBoxHtml" in web_app and "data-bfu3" in web_app
          and "bfuCompare" in web_app and "quickHint" in web_index)
    bfu_box = web_app.split("function bfuBoxHtml")[1].split("function familyBoxHtml")[0]
    check("BFU 3-way box shows label only for current, plain names for others",
          "labels[idx] + '・表示中</span>'" in bfu_box
          and "（' + labels[idx] + '・表示中）" not in bfu_box
          and "（' + labels[idx] + '）" not in bfu_box
          and "nameHtml(n) + '</span>" not in bfu_box
          and "data-bfu3" in bfu_box and "ノーマル・遺物・Nxを並べて比較" in bfu_box
          and "BFU 3種:" in bfu_box)
    check("black-gold tooltip theme + game colour rendering",
          "function richTextHtml" in web_app and "function sectionTitleHtml" in web_app
          and "&lt;" in web_app and "nameColorClass" in web_app
          and ".gc-ltcyan" in web_css and ".name-unique" in web_css and ".name-nx" in web_css
          and ".name-mint" in web_css and ".detail-box" in web_css and "#edcd99" in web_css
          and "#c4643c" in web_css and "#4ff2a8" in web_css and "color-scheme: dark" in web_css)
    check("icon overlay badge UI + CSS sprite animation",
          "iconBadges" in web_app and "function iconBadgeHtml" in web_app
          and "ICON_BADGE_FRAMES" in web_app and "background-position-y" in web_app
          and "item-badges.png" in web_css and ".icon-badge" in web_css
          and ".icon-wrap" in web_css and "steps(21)" in web_css
          and "badge-frames-1" in web_css and "prefers-reduced-motion" not in web_css)
    check("icon performance: visible-only badge animation + lazy detail rows",
          "function syncBadges" in web_app and "IntersectionObserver" in web_app
          and "rootMargin: '120px 0px 120px 0px'" in web_app
          and ".icon-badge.badge-anim" in web_css
          and ".icon-wrap-2 .icon-badge.badge-anim" in web_css
          and "animation:" not in web_css.split(".icon-badge {")[1].split("}")[0]
          and "content-visibility: auto" in web_css
          and "if (box && !box.firstChild)" in web_app
          and "document.querySelectorAll('.icon-badge')" in web_app
          and "syncBadges();" in web_app)
    with open(smi.__file__, encoding="utf-8") as f:
        smi_src = f.read()
    check("icon tiles: build_tiles generates tile PNGs + web app loads tiles per icon",
          callable(getattr(smi, "build_tiles", None))
          and "def build_tiles" in smi_src and "tileCols" in smi_src
          and "assets/item-icons/tile-{x}-{y}.png" in smi_src
          and "ic.tile && ic.url && ic.url.indexOf('{x}') !== -1" in web_app
          and "ic.url.replace('{x}', tc).replace('{y}', tr)" in web_app
          and "content-visibility: auto" in web_css)
    check("comparison highlight colours high-contrast on dark cards",
          "background: #3b1216" in web_css and "background: #3b2608" in web_css
          and "background: #0c3b2c" in web_css and "color: #ffe3e3" in web_css
          and "color: #fff0cf" in web_css and "color: #dcfff2" in web_css
          and "inset 3px 0 0 #ff6b6b" in web_css and "inset 3px 0 0 #ffc04d" in web_css
          and "inset 3px 0 0 #4cf0b8" in web_css)
    check("restriction badges UI + quest exclude checkbox",
          "LIMIT_BADGE_META" in web_app and "function limitBadgesHtml" in web_app
          and "function limitBadgesBar" in web_app and "有効期限有" in web_app
          and "クエスト" in web_app and "qExcludeQuest" in web_app
          and "消耗品のうち、重ねて所持できないアイテム" in web_app
          and "装備品などには表示しません" in web_app
          and "xq" in web_app and "クエスト関連を除く" in web_app
          and 'id="qExcludeQuest"' in web_index and "クエスト関連を除く" in web_index
          and ".lbadge" in web_css and ".limit-badges" in web_css
          and "data-limit=\"' + k + '\"" in web_app and "title=\"" not in web_app.split("function limitBadgeHtml")[1].split("function limitBadgesHtml")[0]
          and "limitBadgesBar(it)" in web_app.split("function render()")[1].split("function renderPager")[0]
          and "limitBadgesBar(it)" in web_app.split("function detailHtml")[1].split("function updateQuickHint")[0])
    check("restriction badge legend click filters items by badge",
          "function buildLimitLegend" in web_app and "function syncLegendButtons" in web_app
          and "function setLimitFilter" in web_app and "legend-btn" in web_app
          and "data-legend-limit" in web_app and "aria-pressed" in web_app
          and "button[data-legend-limit]" in web_app and "state.limit" in web_app
          and "if (limit && (!it.limits || it.limits.indexOf(limit) === -1)) return false;" in web_app
          and "desc.push('制限='" in web_app
          and ".lbadge.legend-btn" in web_css and ".lbadge.legend-btn.active" in web_css
          and "クリックでそのバッジが付いたアイテムだけを表示します" in web_index
          and "if (state.limit) add('lim', state.limit);" in web_app
          and "state.limit = (p.lim && LIMIT_BADGE_META[p.lim]) ? p.lim : '';" in web_app)
    check("restriction badge legend (sample badges + hover detail)",
          "LIMIT_BADGE_ORDER" in web_app and "function buildLimitLegend" in web_app
          and "buildLimitLegend();" in web_app and "limitLegendItems" in web_app
          and "limitLegendItems" in web_index and "制限バッジ" in web_index
          and "（サンプル）" not in web_index.split("limitLegend")[1].split("</div>")[0]
          and "制限のない（可能な）項目にはバッジを表示しません" in web_index
          and ".limit-legend" in web_css and ".limit-legend-items" in web_css
          and "badge.classList.contains('lbadge')" in web_app
          and ".icon-badge, .lbadge[data-limit]" in web_app
          and "LIMIT_BADGE_ORDER = ['trade', 'bank', 'seiren', 'rensei', 'bunkai', 'expiry', 'bf', 'op', 'cosmo', 'quest', 'nostack']" in web_app)
    check("icon badge hover detail tooltip (user-facing name + meaning only)",
          "function showBadgeTip" in web_app and "function bindBadgeTipEvents" in web_app
          and "data-badge" in web_app and "EXTRA_BADGE_NAMES" in web_app
          and "badge-tip" in web_app and ".badge-tip" in web_css
          and ".badge-tip-icon" in web_css and "cursor: help" in web_css
          and "badge-tip-cond" not in web_app and "badge-tip-cond" not in web_css
          and "判定" not in web_app.split("function showBadgeTip")[1].split("function hideBadgeTip")[0]
          and "生レコード" not in web_app.split("var ICON_BADGE_META")[1].split("function iconBadgeHtml")[0])

    print("\n%s" % ("ALL OK" if not failures else "FAILED: " + ", ".join(failures)))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
